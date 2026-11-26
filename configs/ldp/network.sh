#!/bin/sh
# Execute inside a provider node after the base interface setup.
set -eu

capacity=$1
shift
sysctl -qw "net.mpls.platform_labels=$capacity" net.mpls.ip_ttl_propagate=1
for input in /proc/sys/net/mpls/conf/*/input; do
    printf '0\n' > "$input"
done
for port do
    sysctl -qw "net.mpls.conf.$port.input=1"
done
