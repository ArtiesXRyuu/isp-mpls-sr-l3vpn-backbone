#!/bin/sh
# Run inside a newly deployed node. Arguments come from the validated inventory.
set -eu

forwarding=$1
loopback=$2
management_interface=$3
management_vrf=$4
management_table=$5
management_subnet=$6
shift 6

sysctl -qw "net.ipv4.ip_forward=$forwarding"
sysctl -qw net.ipv4.conf.all.rp_filter=0 net.ipv4.conf.default.rp_filter=0
if [ -e /proc/sys/net/ipv6/conf/all/disable_ipv6 ]; then
    sysctl -qw net.ipv6.conf.all.disable_ipv6=1 net.ipv6.conf.default.disable_ipv6=1
fi

create_vrf() {
    ip link add "$1" type vrf table "$2"
    ip link set dev "$1" up
    ip -4 route replace unreachable default metric 4278198272 table "$2"
}

ip -4 route flush dev "$management_interface" scope global
create_vrf "$management_vrf" "$management_table"
ip link set dev "$management_interface" master "$management_vrf"
sysctl -qw "net.ipv4.conf.$management_interface.forwarding=0" \
    "net.ipv4.conf.$management_vrf.forwarding=0"
ip -4 route replace prohibit "$management_subnet" table main

ip link set dev lo up
if [ "$loopback" != "-" ]; then
    ip -4 address add "$loopback" dev lo
fi

# Each group describes a data interface, including its VRF when applicable.
while [ "$#" -gt 0 ]; do
    interface=$1
    address=$2
    mtu=$3
    vrf=$4
    table=$5
    shift 5
    if [ "$vrf" != "-" ]; then
        if ! ip link show dev "$vrf" >/dev/null 2>&1; then
            create_vrf "$vrf" "$table"
        fi
        ip link set dev "$interface" master "$vrf"
    fi
    sysctl -qw "net.ipv4.conf.$interface.rp_filter=0"
    ip link set dev "$interface" mtu "$mtu" up
    ip -4 address add "$address" dev "$interface"
done
