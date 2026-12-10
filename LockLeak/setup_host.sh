#!/usr/bin/env bash
#
# setup_host.sh - Run this on the HOST (the machine with the physical reader)
#
# The reader stays on the host. pcscd manages it normally.
# This script exposes pcscd on TCP:9999 so both VMs can connect to it.
# The host itself keeps full access to the reader at all times.

set -e

BRIDGE_PORT=9999
PCSCD_SOCK="/run/pcscd/pcscd.comm"

echo "==> Installing packages..."
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
    pcscd pcsc-tools libpcsclite1 python3-pyscard socat

echo ""
echo "==> Starting pcscd..."
sudo systemctl enable pcscd
sudo systemctl restart pcscd
sleep 1

echo ""
echo "==> Checking reader..."
pcsc_scan -r 2>/dev/null || true

echo ""
echo "==> Exposing pcscd on TCP:$BRIDGE_PORT..."
sudo pkill -f "socat.*$BRIDGE_PORT" 2>/dev/null || true
sleep 0.5

sudo socat TCP-LISTEN:$BRIDGE_PORT,fork,reuseaddr \
    UNIX-CONNECT:$PCSCD_SOCK &

sleep 0.5
ss -tlnp | grep ":$BRIDGE_PORT" && echo "Bridge up ✅" || echo "Bridge failed ❌"

HOST_IP=$(hostname -I | awk '{print $1}')
echo ""
echo "✅ Host ready. Reader stays available on the host."
echo ""
echo "   On each VM, run:  ./setup_vm.sh $HOST_IP"
echo ""
echo "To stop bridge:  sudo pkill -f 'socat.*$BRIDGE_PORT'"
