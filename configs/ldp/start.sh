#!/bin/sh
# Wait inside the container for Linux addressing, VRFs and MPLS sysctls.
set -eu

until [ -f /run/isp-mpls-ready ]; do
    sleep 1
done
exec /usr/lib/frr/docker-start
