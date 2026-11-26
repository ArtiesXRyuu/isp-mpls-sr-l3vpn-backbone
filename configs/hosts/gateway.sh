#!/bin/sh
# The peer address and interface come from the customer LAN link.
set -eu
ip -4 route replace default via "$1" dev "$2"
