"""Send and correlate fixed-interval IPv4 Echo probes from owned host namespaces."""

from argparse import ArgumentParser
from contextlib import contextmanager
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import secrets
import select
import signal
import socket
import struct
import subprocess
import sys
import time

from fault_injection import finish_cleanup, stamp
from mpls_capture import namespace_command, supervise
from validate_l3vpn import address, opposite_pe
from validate_topology import require


@dataclass(frozen=True)
class Parameters:
    interval: float
    probe_timeout: float
    warmup: float
    recovery_window: float
    poll_interval: float
    stable_probes: int
    repetitions: int

    def __post_init__(self):
        limits = {"interval": (0.02, 5), "probe_timeout": (0.1, 10), "warmup": (0.1, 60),
                  "recovery_window": (1, 300), "poll_interval": (0.1, 30),
                  "stable_probes": (2, 100), "repetitions": (1, 50)}
        for key, (low, high) in limits.items():
            value = getattr(self, key)
            require(type(value) in (float, int) and math.isfinite(value) and low <= value <= high,
                    f"Invalid {key}: expected {low}–{high}")
        require(all(type(getattr(self, key)) is int for key in ("stable_probes", "repetitions")),
                "Probe threshold and repetitions must be integers")
        require(self.warmup >= self.stable_probes * self.interval
                and self.recovery_window > self.probe_timeout + self.stable_probes * self.interval
                and self.recovery_window >= 2 * self.poll_interval,
                "Warm-up and recovery windows are too short for the selected probe and poll settings")


@dataclass(frozen=True)
class Flow:
    host: str
    remote: str
    tenant: str
    source: str
    target: str
    kind: str

    @property
    def name(self):
        return f"{self.host}-{self.kind}"


def flows_for(sites):
    for site in sites.values():
        peer = sites[opposite_pe(site.pe), site.vrf]
        yield Flow(site.host, peer.host, site.vrf, site.host_ip, peer.host_ip, "lan")
        yield Flow(site.host, peer.host, site.vrf, address(site.probe), address(peer.probe), "unique")


def checksum(data):
    padded = data if len(data) % 2 == 0 else data + b"\0"
    total = sum(struct.unpack(f"!{len(padded) // 2}H", padded))
    while total >> 16:
        total = (total & 0xffff) + (total >> 16)
    return ~total & 0xffff


def request(identifier, ordinal, nonce):
    header = struct.pack("!BBHHH", 8, 0, 0, identifier, ordinal % 65536)
    content = header + struct.pack("!16sQ", nonce, ordinal)
    return content[:2] + struct.pack("!H", checksum(content)) + content[4:]


def reply(packet, source, target, identifier, nonce):
    if len(packet) < 52 or packet[0] >> 4 != 4 or packet[9] != socket.IPPROTO_ICMP:
        return None
    size = (packet[0] & 0x0f) * 4
    if size < 20 or len(packet) < size + 32:
        return None
    if packet[12:20] != socket.inet_aton(target) + socket.inet_aton(source):
        return None
    kind, code, _, observed, sequence, token, ordinal = struct.unpack_from("!BBHHH16sQ", packet, size)
    if (kind, code, observed, token, sequence) == (0, 0, identifier, nonce, ordinal % 65536):
        return ordinal
    return None


def worker(args):
    supervise(args.parent)
    nonce = bytes.fromhex(args.nonce)
    with socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP) as sock:
        sock.bind((args.source, 0))
        sock.setblocking(False)
        print(json.dumps({"event": "ready", **stamp()}), flush=True)
        interval = int(args.interval * 1e9)
        next_send = time.monotonic_ns()
        ordinal = 0
        while True:
            now = time.monotonic_ns()
            if now >= next_send:
                ordinal += 1
                sent = stamp()
                sock.sendto(request(args.identifier, ordinal, nonce), (args.target, 0))
                print(json.dumps({"event": "sent", "ordinal": ordinal, **sent}), flush=True)
                # Skip a missed scheduling slot. Never create a catch-up burst.
                next_send += ((now - next_send) // interval + 1) * interval
            timeout = max(0, next_send - time.monotonic_ns()) / 1e9
            if select.select([sock], [], [], timeout)[0]:
                packet, _ = sock.recvfrom(65536)
                arrived = stamp()
                matched = reply(packet, args.source, args.target, args.identifier, nonce)
                if matched is not None:
                    print(json.dumps({"event": "reply", "ordinal": matched, **arrived}), flush=True)


def read_events(path):
    # A reader can observe the worker halfway through appending the final line.
    with path.open() as stream:
        return [json.loads(line) for line in stream if line.endswith("\n")]


@dataclass
class Stream:
    flow: Flow
    path: Path
    process: subprocess.Popen
    identity: dict

    def events(self):
        return read_events(self.path)


@contextmanager
def continuous(flows, nodes, evidence, interval):
    streams = {}
    try:
        for identifier, flow in enumerate(flows, 20000):
            node = nodes[flow.host]
            target = evidence / f"{flow.name}.jsonl"
            nonce = secrets.token_hex(16)
            identity = {"namespace": node["NetworkSettings"]["SandboxKey"], "container": node["Id"],
                        "identifier": identifier, "nonce": nonce,
                        "host": flow.host, "remote": flow.remote, "tenant": flow.tenant,
                        "source": flow.source, "target": flow.target, "kind": flow.kind}
            executable = Path(__file__).resolve()
            command = namespace_command(node, sys.executable, str(executable), str(os.getpid()),
                                        flow.source, flow.target, str(identifier), nonce, str(interval))
            with target.open("w") as sent, target.with_suffix(".stderr").open("w") as errors:
                process = subprocess.Popen(command, stdout=sent, stderr=errors, start_new_session=True)
                streams[flow.name] = Stream(flow, target, process, identity)
        deadline = time.monotonic() + 10
        while not all(stream.events() for stream in streams.values()):
            ensure_running(streams)
            require(time.monotonic() < deadline, "Probe namespace startup timed out")
            time.sleep(0.05)
        yield streams
    finally:
        with finish_cleanup():
            for stream in streams.values():
                if stream.process.poll() is None:
                    stream.process.terminate()
            for stream in streams.values():
                try:
                    stream.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    stream.process.kill()
                    stream.process.wait(timeout=3)


def ensure_running(streams):
    for stream in streams.values():
        if stream.process.poll() is not None:
            message = stream.path.with_suffix(".stderr").read_text().strip()
            raise ValueError(f"{stream.flow.name}: probe worker exited ({stream.process.returncode}) {message}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=int)
    parser.add_argument("source")
    parser.add_argument("target")
    parser.add_argument("identifier", type=int)
    parser.add_argument("nonce")
    parser.add_argument("interval", type=float)
    worker(parser.parse_args())
