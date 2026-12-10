# LockLeak

A proof-of-concept covert channel that transmits a text message between two
completely independent programs using nothing but the **timing of a shared smart
card reader's exclusive lock** — no sockets, no files, no shared memory, no direct
communication of any kind between the two processes.

## Why

PC/SC (the standard Linux/Windows middleware for smart card readers) lets any client
process grab an exclusive transaction lock on a reader with `SCardBeginTransaction` /
`SCardEndTransaction`. While one process holds that lock, every other process trying
to talk to the same reader is transparently queued and delayed by the system's own
`pcscd` daemon.

That shared, contended resource is enough to build a one-way communication channel:
one process encodes a message by locking and releasing the reader in a precise
pattern, and a second, completely separate process — with no pipe, no socket, no
file in common — decodes the message purely by measuring how long the reader stays
free or locked. This is a classic illustration of a **side-channel / covert channel**:
two processes that are not supposed to communicate, communicating anyway through a
resource they both happen to share.

## Requirements

- Linux with `pcscd` running.
- Python 3 with the `pyscard` module.
- A smart card reader with a card inserted (any ISO 7816 card works — its content is
  irrelevant, only its presence matters), **or** a simulated reader via
  [vsmartcard/vicc](https://frankmorgner.github.io/vsmartcard/) if you don't have
  physical hardware.

Debian/Ubuntu, real reader:

```bash
sudo apt-get install pcscd pcsc-tools python3-pyscard
```

Debian/Ubuntu, simulated reader (no hardware needed):

```bash
sudo apt-get install pcscd pcsc-tools python3-pyscard vsmartcard-vpicc
sudo systemctl restart pcscd
vicc --type iso7816 &
```

## Usage — single machine

Open two terminals on the same machine.

**Terminal 1 — listener** (decodes the incoming message):

```bash
sudo python3 lockleak.py -t 1
```

**Terminal 2 — emitter** (sends a word):

```bash
sudo python3 lockleak.py -t 0 "Hello"
```

The listener prints a live view of the reader's state — green for free, red for
locked — and reconstructs the message character by character as it comes in:

```
Reader: Gemalto PC Twin Reader (040E1B43) 00 00
Connected.
Legend: ■=free  ■=locked

■■■■■■■■■■■■■  free 1.97s → bit=0
  Frame marker → reset
  lock 1063ms
...
  01001000 → 'H'   message: 'H'
...
  01101001 → 'i'   message: 'Hi'
```

The emitter and listener never touch each other directly — the only thing they share
is the reader, through `pcscd`.

## Usage — across two VMs

LockLeak can also demonstrate the same channel between two virtual machines that are
not allowed to communicate with each other at all, as long as both can reach a host
that holds the real reader. The host keeps the physical reader at all times (no USB
passthrough), and each VM is bridged independently to the host's `pcscd` — the VMs
only ever talk to the host, never to each other.

**On the host** (the machine with the reader physically attached):

```bash
./setup_host.sh
```

This installs the required packages, starts `pcscd`, confirms the reader is visible,
and exposes `pcscd`'s socket over TCP (port 9999) via `socat` so VMs can reach it.

**On each VM** (no reader attached, no USB passthrough):

```bash
./setup_vm.sh <HOST_IP>
```

This disables the VM's own local `pcscd` (so it doesn't shadow the bridge) and
bridges the VM's local PC/SC socket to the host over TCP.

Then run the listener on one VM and the emitter on the other, exactly as in the
single-machine case:

```bash
# VM A
sudo python3 lockleak.py -t 1

# VM B
sudo python3 lockleak.py -t 0 "Hello"
```

## How the encoding works

The emitter converts the word to 8-bit ASCII binary. Each bit is transmitted as a
**free phase** of the reader, whose duration encodes the bit:

| Signal                          | Meaning                     |
|----------------------------------|------------------------------|
| short free phase (`0.5s`)        | bit `1`                      |
| long free phase (`1.5s`)         | bit `0`                      |
| short lock (`0.3s`)              | separator between bits       |
| longer lock (`1.0s`)             | start-of-frame marker         |

The listener continuously probes the reader (a harmless `transmit()` call) and
classifies every free phase as a short or long duration, every lock as a separator
or a frame marker, and reassembles the bitstream into ASCII characters as they
complete.

## Calibrating for your hardware

The listener's `LATENCY_MS` constant decides the cutoff between "free" and "locked".
A simulated reader (`vicc`) has near-zero baseline latency, so a low value works
fine. A real reader has real electrical/USB/driver latency on every command, so this
threshold must sit comfortably above your reader's normal unlocked response time —
otherwise the listener will see the reader as permanently locked. Measure your
reader's baseline latency first (see the companion
[SmartGuards](https://github.com/) tool, which reports exactly this), then set
`LATENCY_MS` with a safe margin above it.

## Limitations

- This is a demonstration / research project, not a production exploit — the bit
  rate is extremely low (on the order of 1-2 bits per second) by design, since the
  whole point is a timing signal a human can watch.
- It requires both ends to have some access to the same `pcscd` instance; it does
  not work across machines with independent, unbridged `pcscd` daemons.
- Only one physical reader can be attached to a VM via USB passthrough at a time;
  the host-centric bridge architecture exists specifically to let multiple VMs
  share one reader without ever being passed through to each other or talking
  directly.

## License

MIT (or adapt to your project's license before publishing).
