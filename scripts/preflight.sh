#!/usr/bin/env bash
# Qualify the local host without installing modules or changing its network.
set -uo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." || exit

result=0
pass() { printf 'PASS %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*" >&2; result=1; }
blocked() { printf 'BLOCKED %s\n' "$*" >&2; result=1; }

if [[ $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
    fail 'a Linux amd64 host is required for the pinned image'
    exit 1
fi
pass "Linux amd64, kernel $(uname -r)"

python=${LAB_PYTHON:-python3}
local_clab="$PWD/artifacts/setup/containerlab/containerlab"
clab=${CLAB_BIN:-containerlab}
if [[ -z ${CLAB_BIN:-} && -x $local_clab ]]; then
    clab=$local_clab
fi
if ! clab_pin=$("$python" scripts/network_automation.py containerlab-version); then
    fail 'could not read the Containerlab version from inventory'
elif ! command -v "$clab" >/dev/null; then
    blocked "Containerlab $clab_pin is missing (set CLAB_BIN to its executable)"
elif version=$("$clab" version 2>&1) &&
     [[ $(awk '$1 == "version:" {print $2}' <<< "$version") == "$clab_pin" ]]; then
    pass "Containerlab $clab_pin"
else
    fail "Containerlab $clab_pin is required"
fi

if ! docker_status=$("$python" scripts/lab.py check-docker 2>&1); then
    blocked "Docker qualification failed: $docker_status"
    printf '%s\n' 'NOT RUN management subnet conflict checks'
else
    printf '%s\n' "$docker_status"
    "$python" scripts/lab.py check-management || result=1
fi

disk_kib=$(df -Pk . | awk 'NR == 2 {print $4}')
mem_kib=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
if [[ $disk_kib =~ ^[0-9]+$ && $mem_kib =~ ^[0-9]+$ ]] &&
   (( disk_kib >= 2097152 && mem_kib >= 2097152 )); then
    pass "available disk ${disk_kib} KiB on the checkout filesystem, available memory ${mem_kib} KiB"
else
    fail "need 2 GiB each of available disk and memory (disk=${disk_kib:-unknown} KiB, memory=${mem_kib:-unknown} KiB)"
fi

kernel_config=
if [[ -r /proc/config.gz ]]; then
    kernel_config=$(gzip -dc /proc/config.gz)
elif [[ -r /boot/config-$(uname -r) ]]; then
    kernel_config=$(cat "/boot/config-$(uname -r)")
fi
mpls_probe=1
if [[ -n $kernel_config ]]; then
    for option in CONFIG_MPLS CONFIG_MPLS_ROUTING CONFIG_MPLS_IPTUNNEL; do
        if value=$(grep -Ex "${option}=[ym]" <<< "$kernel_config"); then
            pass "$value in running kernel configuration"
        elif grep -Fxq "# $option is not set" <<< "$kernel_config"; then
            fail "$option is disabled in running kernel configuration"
            mpls_probe=0
        else
            fail "$option is absent from running kernel configuration"
            mpls_probe=0
        fi
    done
else
    printf '%s\n' 'NOT RUN kernel MPLS build-option inspection (running kernel config unavailable)'
fi

builtin="/lib/modules/$(uname -r)/modules.builtin"
kernel_feature_available() {
    local option=$1 module=$2
    grep -qx "${option}=y" <<< "$kernel_config" ||
        [[ -d /sys/module/$module ]] ||
        { [[ -r $builtin ]] && grep -q "/${module}\.ko$" "$builtin"; }
}

veth_probe=1
vrf_probe=1
if ! kernel_feature_available CONFIG_VETH veth; then
    blocked 'veth is unavailable or not proven built-in or loaded. Check the running kernel and the explicit module setup.'
    veth_probe=0
fi
if ! kernel_feature_available CONFIG_NET_VRF vrf; then
    blocked 'VRF is unavailable or not proven built-in or loaded. Check the running kernel and the explicit module setup.'
    vrf_probe=0
fi

if (( mpls_probe )); then
    if [[ ! -r /proc/sys/net/mpls/platform_labels ]]; then
        blocked 'MPLS routing sysctls unavailable. Check mpls_router and explicitly load the module if needed.'
        mpls_probe=0
    fi
    if ! kernel_feature_available CONFIG_MPLS_IPTUNNEL mpls_iptunnel; then
        blocked 'mpls_iptunnel could not be confirmed built-in or loaded. Check module availability before probing.'
        mpls_probe=0
    fi
fi

if ! command -v ip >/dev/null || ! command -v unshare >/dev/null || ! command -v sysctl >/dev/null; then
    blocked 'iproute2, util-linux (unshare), and sysctl are required'
elif ! unshare --mount --net --propagation private true; then
    blocked 'mount/network namespace creation is unavailable'
    printf '%s\n' 'NOT RUN veth, VRF, MPLS, and IPv4 forwarding mutation probes'
elif ! unshare --mount --net --propagation private bash -s -- "$mpls_probe" "$veth_probe" "$vrf_probe" <<'PROBES'
set -uo pipefail
rc=0
probe() {
    local description=$1
    shift
    if "$@"; then
        printf 'PASS %s\n' "$description"
    else
        printf 'FAIL %s\n' "$description" >&2
        rc=1
    fi
}
if (( $2 )); then
    probe 'veth pair creation' ip link add preflight-a type veth peer name preflight-b
fi
if (( $3 )); then
    probe 'VRF device creation' ip link add preflight-vrf type vrf table 1000
fi
probe 'IPv4 forwarding sysctl' sysctl -qw net.ipv4.ip_forward=1

check_mpls() {
    # A disposable LFIB and a loopback IP route exercise both kernel features.
    # The private namespace, all links and routes disappear when this shell exits.
    ip link set dev lo up &&
        sysctl -qw net.mpls.platform_labels=65536 net.mpls.conf.lo.input=1 \
            net.mpls.ip_ttl_propagate=1 &&
        [[ $(sysctl -n net.mpls.platform_labels) == 65536 ]] &&
        ip -f mpls route add 100 dev lo &&
        ip -4 route add 192.0.2.1/32 encap mpls 100 dev lo
}
if (( $1 )); then
    probe 'mpls_router and mpls_iptunnel support, 65536 label entries, and namespace MPLS sysctls' check_mpls
else
    printf '%s\n' 'NOT RUN MPLS namespace mutation probes'
fi
exit "$rc"
PROBES
then
    result=1
fi

for mode in icmp packet; do
    if "$python" - "$mode" <<'RAW'
import socket
import sys

mode = sys.argv[1]
family, protocol = (socket.AF_INET, socket.IPPROTO_ICMP) if mode == "icmp" else (socket.AF_PACKET, socket.htons(3))
try:
    with socket.socket(family, socket.SOCK_RAW, protocol):
        pass
except OSError as error:
    sys.exit(str(error))
RAW
    then
        pass "raw $mode socket access"
    else
        blocked "raw $mode socket access is unavailable"
    fi
done

exit "$result"
