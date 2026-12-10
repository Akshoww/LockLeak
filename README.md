# LockLeak

Proof of concept of a **covert channel** over PC/SC: one process sends text to
another using only the timing of a smart card reader's exclusive lock.

The companion monitor, [SmartGuards](https://github.com/Akshoww/SmartGuards),
looks for this kind of activity.

## Threat model

- Both sides can open the same reader through the same `pcscd` instance.
- They have no intended way to exchange data with each other.
- The sender and receiver cooperate. This channel does not extract keys, PINs or
  any other secret from the card.

## How it works

The sender holds the reader with `SCardBeginTransaction` /
`SCardEndTransaction`. The receiver repeatedly sends a read-only `SELECT` command
and measures how long it is delayed.

Each character is sent as 8 bits. The length of a **free** period carries the bit:

| Signal        | Duration | Meaning          |
|---------------|----------|------------------|
| Free reader   | 0.5 s    | bit `1`          |
| Free reader   | 1.5 s    | bit `0`          |
| Locked reader | 0.3 s    | bit separator    |
| Locked reader | 1.0 s    | start of frame   |

The nominal throughput is about 0.6 to 1.25 bit/s, excluding the frame marker and
the 2 s pause between repetitions.

## Requirements

- Linux with `pcscd`
- Python 3 with `pyscard`
- A smart card reader with a test card

```bash
sudo apt-get install pcscd pcsc-tools python3-pyscard
```

## Usage on one machine

From the repository root, start the receiver:

```bash
cd LockLeak
sudo python3 scripts/lockleak.py -t 1
```

In a second terminal, start the sender:

```bash
cd LockLeak
sudo python3 scripts/lockleak.py -t 0 "Hello"
```

The sender repeats the message until you press `Ctrl+C`. The receiver shows green
squares while the reader is free, red squares while it waits, and the decoded
text.

## Usage across two VMs

The reader stays on the host. Each VM forwards its PC/SC socket to the host over
TCP, so no USB passthrough is needed.

> **Warning:** `setup_host.sh` exposes `pcscd` on TCP port 9999, on all
> interfaces, without authentication. Anyone who can reach that port can talk to
> your card. Use an isolated lab network and a test card, never a bank or ID
> card. To limit exposure, add `bind=<HOST_IP>` to the `TCP-LISTEN` options in
> the script, using the host's address on the VM network.

On the host:

```bash
cd LockLeak
bash setup_host.sh
```

On each VM (this stops and disables the VM's own `pcscd`):

```bash
cd LockLeak
bash setup_vm.sh <HOST_IP>
```

Then run the receiver on one VM and the sender on the other, with the commands
above.

Stop the bridge on the host and on each VM:

```bash
sudo pkill -f 'socat.*pcscd'
```

On each VM, restore the local service:

```bash
sudo systemctl enable --now pcscd
```

## Calibration

`LATENCY_MS` in `scripts/lockleak.py` (default: 100 ms) separates a free reader
from a locked one. It must be above your reader's normal response time, and above
the network delay when using the bridge.

## Limitations

- Very low throughput.
- No error detection or correction.
- 8-bit characters only.
- Other activity on the reader can corrupt the message.
- Both sides must reach the same `pcscd` instance.

## License

MIT
