#!/usr/bin/env python3
import sys
import threading
import time
from smartcard.System import readers
from smartcard.scard import SCardBeginTransaction, SCardEndTransaction, SCARD_LEAVE_CARD

# ── Constants ─────────────────────────────────────────────────────────────────

BIT1             = 0.5    # emitter: free phase duration for bit 1
BIT0             = 1.5    # emitter: free phase duration for bit 0
SEP              = 0.3    # emitter: separator lock between bits
MARKER           = 1.0    # emitter: frame start lock
PAUSE            = 2.0    # emitter: pause between repetitions

SELECT_MF        = [0x00, 0xA4, 0x00, 0x00, 0x02, 0x3F, 0x00]
LATENCY_MS       = 100    # listener: above this = blocked
TICK_MS          = 150    # listener: red square interval while waiting
DELAY            = 0.1    # listener: seconds between attempts
LINE_WIDTH       = 60     # listener: squares per line
BIT_THRESHOLD    = 1.0    # listener: free phase < 1s = bit 1, >= 1s = bit 0
MARKER_THRESHOLD = 0.7    # listener: lock >= 0.7s = frame marker

GREEN  = "\033[92m"
RED    = "\033[91m"
CYAN   = "\033[96m"
YELLOW = "\033[93m"
RESET  = "\033[0m"

# ── Shared helpers ─────────────────────────────────────────────────────────────

def get_connection():
    from smartcard.Exceptions import NoCardException

    r = readers()
    if not r:
        print("No reader detected. Plug in your reader and try again.")
        sys.exit(1)

    if len(r) == 1:
        reader = r[0]
        print(f"Reader: {reader}")
    else:
        print("Available readers:")
        for i, rd in enumerate(r):
            print(f"  [{i}] {rd}")
        choice = int(input("Select reader: "))
        reader = r[choice]

    connection = reader.createConnection()

    while True:
        try:
            connection.connect()
            return connection
        except NoCardException:
            print("No card in reader. Insert a card and press Enter...")
            input()
            connection = reader.createConnection()


# ── Emitter ───────────────────────────────────────────────────────────────────

def lock(connection, duration):
    SCardBeginTransaction(connection.component.hcard)
    time.sleep(duration)
    SCardEndTransaction(connection.component.hcard, SCARD_LEAVE_CARD)


def run_emitter(word):
    binary = "".join(format(ord(c), "08b") for c in word)
    print(f"Transmitting: {word!r}  ({binary})")

    connection = get_connection()
    print("Connected. Transmitting...\n")

    total = len(binary)
    try:
        while True:
            print("- Frame start")
            lock(connection, MARKER)

            for i, bit in enumerate(binary):
                duration = BIT1 if bit == "1" else BIT0
                label    = "short" if bit == "1" else "long"
                print(f"  [{i+1}/{total}] bit={bit} ({label})")
                time.sleep(duration)
                lock(connection, SEP)

            print("- Frame sent. Pausing...\n")
            time.sleep(PAUSE)

    except KeyboardInterrupt:
        print("\nStopped.")
        try:
            SCardEndTransaction(connection.component.hcard, SCARD_LEAVE_CARD)
        except Exception:
            pass


# ── Listener ──────────────────────────────────────────────────────────────────

def do_transmit(connection, result):
    t0 = time.perf_counter()
    try:
        _, sw1, sw2 = connection.transmit(SELECT_MF)
        result["ok"]          = True
        result["duration_ms"] = (time.perf_counter() - t0) * 1000
    except Exception:
        result["ok"]          = False
        result["duration_ms"] = (time.perf_counter() - t0) * 1000


def run_listener():
    connection = get_connection()
    print("Connected.")
    print(f"Legend: {GREEN}■{RESET}=free  {RED}■{RESET}=locked\n")

    phase      = "free"
    free_start = time.perf_counter()
    bits       = ""
    message    = ""
    line_pos   = 0

    try:
        while True:
            result     = {}
            call_start = time.perf_counter()
            t = threading.Thread(target=do_transmit, args=(connection, result))
            t.start()

            while t.is_alive():
                t.join(timeout=TICK_MS / 1000)
                if t.is_alive():
                    print(f"{RED}■{RESET}", end="", flush=True)
                    line_pos += 1
                    if line_pos >= LINE_WIDTH:
                        print()
                        line_pos = 0

            duration_ms = result.get("duration_ms", 0)
            blocked     = not result.get("ok") or duration_ms >= LATENCY_MS

            if not blocked:
                if phase == "locked":
                    phase      = "free"
                    free_start = time.perf_counter()
                print(f"{GREEN}■{RESET}", end="", flush=True)
                line_pos += 1
                if line_pos >= LINE_WIDTH:
                    print()
                    line_pos = 0

            else:
                if phase == "free":
                    free_duration = call_start - free_start
                    bit   = "1" if free_duration < BIT_THRESHOLD else "0"
                    bits += bit
                    print(f"  {CYAN}free {free_duration:.2f}s → bit={bit}{RESET}")

                    if len(bits) == 8:
                        char     = chr(int(bits, 2))
                        message += char
                        print(f"  {YELLOW}{bits} → {char!r}   message: {message!r}{RESET}")
                        bits = ""

                phase = "locked"

                if duration_ms / 1000 >= MARKER_THRESHOLD:
                    print(f"  {YELLOW}Frame marker → reset{RESET}")
                    bits    = ""
                    message = ""

                print(f"  lock {duration_ms:.0f}ms")
                line_pos = 0

            time.sleep(DELAY)

    except KeyboardInterrupt:
        print("\nStopped.")
        if message:
            print(f"Last decoded message: {message!r}")


# ── Entry point ───────────────────────────────────────────────────────────────

def usage():
    print("Usage:")
    print("  python3 lockleak.py -t 0 <word>   # emitter")
    print("  python3 lockleak.py -t 1           # listener")
    sys.exit(1)


if __name__ == "__main__":
    args = sys.argv[1:]

    if len(args) < 2 or args[0] not in ("-t", "--type"):
        usage()

    mode = args[1]

    if mode == "0":
        if len(args) != 3:
            print("Emitter requires a word: -t 0 <word>")
            sys.exit(1)
        run_emitter(args[2])

    elif mode == "1":
        run_listener()

    else:
        usage()
