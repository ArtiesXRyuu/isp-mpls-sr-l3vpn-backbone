"""Capture and correlate sourced ICMP traffic across the lab's MPLS hops."""

from contextlib import contextmanager
import ctypes
from ipaddress import IPv4Address
import os
from pathlib import Path
import select
import signal
import struct
import subprocess
import sys
import time

from validate_topology import require


class CaptureUnavailable(Exception):
    """The host cannot capture traffic in the owned lab namespace."""


def namespace_command(node, *command):
    namespace = node["NetworkSettings"]["SandboxKey"]
    require(Path(namespace).is_absolute(), "A lab container network namespace is required for capture")
    return ["nsenter", f"--net={namespace}", "--", *command]


def supervise(parent):
    """Arm Linux parent-death notification before entering a long-running command."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(1, signal.SIGTERM, 0, 0, 0) != 0:  # PR_SET_PDEATHSIG
        raise OSError(ctypes.get_errno(), "Could not monitor the lab runner")
    require(os.getppid() == parent, "The lab runner exited during process startup")


@contextmanager
def capture(node, port, path, *, direction="out", supervised=False):
    command = ["tcpdump", "-n", "-p", "-i", port, "-Q", direction, "-U", "-s", "160",
               "-w", "-", "ether proto 0x8847 or icmp"]
    if supervised:
        command[:0] = [sys.executable, str(Path(__file__).resolve()), str(os.getpid())]
    with path.open("wb") as output, subprocess.Popen(
        namespace_command(node, *command), stdout=output, stderr=subprocess.PIPE, bufsize=0,
        env={**os.environ, "LC_ALL": "C"}, start_new_session=supervised,
    ) as process:
        diagnostics = []
        try:
            deadline = time.monotonic() + 5
            while True:
                readable, _, _ = select.select([process.stderr], [], [], max(0, deadline - time.monotonic()))
                if not readable:
                    raise ValueError(f"{path.name}: capture startup timed out")
                line = process.stderr.readline().decode(errors="replace")
                if not line:
                    details = "".join(diagnostics).strip()
                    if any(reason in details.lower() for reason in ("permission denied", "not permitted")):
                        raise CaptureUnavailable(details)
                    raise ValueError(f"{path.name}: capture exited during startup. {details}")
                if line.startswith("tcpdump: listening on "):
                    break
                diagnostics.append(line)
            yield
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
            try:
                _, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired as exc:
                process.kill()
                process.communicate()
                raise ValueError(f"{path.name}: tcpdump did not stop cleanly") from exc
            diagnostics.append(stderr.decode(errors="replace"))
        require(process.returncode == 0 or process.returncode == -signal.SIGINT,
                f"{path.name}: tcpdump failed. {''.join(diagnostics).strip()}")


def echo_requests(path, source, target, *, df_size=None, payload_prefix=None):
    """Yield ICMP identifiers, sequences, and label stacks from Ethernet pcap."""
    with path.open("rb") as capture_file:
        header = capture_file.read(24)
        endian = {
            bytes.fromhex("d4c3b2a1"): "<", bytes.fromhex("a1b2c3d4"): ">",
            bytes.fromhex("4d3cb2a1"): "<", bytes.fromhex("a1b23c4d"): ">",
        }.get(header[:4])
        require(len(header) == 24 and endian is not None, f"{path.name}: invalid pcap header")
        major, minor = struct.unpack_from(endian + "HH", header, 4)
        snaplen, = struct.unpack_from(endian + "I", header, 16)
        require((major, minor) == (2, 4) and 14 <= snaplen <= 262144, f"{path.name}: invalid pcap limits")
        require((struct.unpack_from(endian + "I", header, 20)[0] & 0xffff) == 1,
                f"{path.name}: expected Ethernet capture records")
        nanosecond = header[:4] in (bytes.fromhex("4d3cb2a1"), bytes.fromhex("a1b23c4d"))
        resolution = 1_000_000_000 if nanosecond else 1_000_000
        while record := capture_file.read(16):
            require(len(record) == 16, f"{path.name}: truncated pcap record")
            _, fraction, length, original = struct.unpack(endian + "IIII", record)
            require(fraction < resolution and 14 <= length <= min(original, snaplen), f"{path.name}: invalid pcap record")
            frame = capture_file.read(length)
            require(len(frame) == length, f"{path.name}: truncated Ethernet frame")

            ethertype = int.from_bytes(frame[12:14], "big")
            offset = 14
            stack = []
            if ethertype == 0x8847:
                while offset + 4 <= len(frame):
                    entry = int.from_bytes(frame[offset:offset + 4], "big")
                    stack.append(entry >> 12)
                    offset += 4
                    if entry & 0x100:
                        break
                else:
                    continue
            elif ethertype != 0x0800:
                continue

            packet = frame[offset:]
            if len(packet) < 28 or packet[0] >> 4 != 4 or packet[9] != 1:
                continue
            if (str(IPv4Address(packet[12:16])), str(IPv4Address(packet[16:20]))) != (source, target):
                continue
            ip_header = (packet[0] & 0xf) * 4
            if ip_header < 20 or len(packet) < ip_header + 8 or packet[ip_header] != 8:
                continue
            if payload_prefix is not None and not packet[ip_header + 8:].startswith(payload_prefix):
                continue
            if df_size is not None:
                size = int.from_bytes(packet[2:4], "big")
                fragment = int.from_bytes(packet[6:8], "big")
                require(size == df_size and fragment == 0x4000,
                        f"{path.name}: expected a {df_size}-byte DF IPv4 packet")
            ident, sequence = struct.unpack_from("!HH", packet, ip_header + 4)
            yield ident, sequence, tuple(stack)


def correlate_captures(paths, source, target, *, df_size=None, payload_prefix=None):
    common = None
    for path, expected in paths:
        observed = list(echo_requests(path, source, target, df_size=df_size, payload_prefix=payload_prefix))
        require(observed and all(stack == expected for _, _, stack in observed),
                f"{path.name}: expected {source} to {target} echo requests with stack {expected}, saw {observed}")
        identifiers = {(ident, sequence) for ident, sequence, _ in observed}
        common = identifiers if common is None else common & identifiers
    require(common, f"No matching {source} to {target} ICMP echo request traversed every hop")
    return sorted(common)


if __name__ == "__main__":
    supervise(int(sys.argv[1]))
    os.execvp(sys.argv[2], sys.argv[2:])
