#!/usr/bin/env bash
#
# setup_vm.sh - Run this on BOTH VMs (emitter and listener)
#
# No USB passthrough needed. The VM connects to the host's pcscd
# via a socat bridge. The VM believes it has a local pcscd,
# but all calls are transparently forwarded to the host.
# The two VMs never communicate with each other.

set -e

HOST_IP="${1:?Usage: ./setup_vm.sh <HOST_IP>}"
BRIDGE_PORT=9999
PCSCD_SOCK="/run/pcscd/pcscd.comm"

echo "==> Installing packages..."
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
    python3-pyscard socat

echo ""
echo "==> Stopping local pcscd (using host's instead)..."
sudo systemctl stop pcscd 2>/dev/null || true
sudo systemctl disable pcscd 2>/dev/null || true

echo ""
echo "==> Checking connectivity to host ($HOST_IP:$BRIDGE_PORT)..."
if ! timeout 3 bash -c "echo > /dev/tcp/$HOST_IP/$BRIDGE_PORT" 2>/dev/null; then
    echo "Cannot reach host on port $BRIDGE_PORT."
    echo "Make sure setup_host.sh has been run first."
    exit 1
fi
echo "Host reachable ✅"

echo ""
echo "==> Connecting local pcscd socket to host..."
sudo pkill -f "socat.*pcscd" 2>/dev/null || true
sleep 0.5

sudo mkdir -p /run/pcscd
sudo rm -f "$PCSCD_SOCK"

sudo socat UNIX-LISTEN:$PCSCD_SOCK,fork,mode=777 \
    TCP:$HOST_IP:$BRIDGE_PORT &

sleep 0.5

python3 -c "
from smartcard.System import readers
r = readers()
print(f'Readers visible from host: {r}')
" && echo "Bridge working ✅" || echo "Bridge check failed ❌"

echo ""
echo "✅ VM ready. Run:"
echo "   Emitter  → sudo python3 scripts/lockleak.py -t 0 \"Hello\""
echo "   Listener → sudo python3 scripts/lockleak.py -t 1"
echo ""
echo "To stop bridge: sudo pkill -f 'socat.*pcscd'"
