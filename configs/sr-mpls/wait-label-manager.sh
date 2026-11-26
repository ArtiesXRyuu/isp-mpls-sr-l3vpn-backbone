#!/bin/sh
# Configure the Zebra pool before allowing isisd or bgpd to request labels.
set -eu
mode=$1
shift
policy=$(cat /etc/frr/sr-label-manager.conf)
if [ "$mode" = zebra ]; then
    "$@"
fi

remaining=30
while [ "$remaining" -gt 0 ]; do
    if vtysh -d zebra -c 'show running-config' 2>/dev/null | grep -Fqx "$policy"; then
        if [ "$mode" = client ]; then
            exec "$@"
        fi
        exit 0
    fi
    if [ "$mode" = zebra ]; then
        vtysh -d zebra -c 'configure terminal' -c "$policy" >/dev/null 2>&1 || :
    fi
    remaining=$((remaining - 1))
    sleep 1
done
printf '%s\n' 'Zebra did not configure the SR profile label pool' >&2
exit 1
