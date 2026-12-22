#!/usr/bin/env python3

"""Send '#AG CHECKOUT' to every connected ESP32-C3 monitor at the same time.

Run it after the factory test passes. CHECKOUT write-protects eFuse BLK3 and
erases the saved WiFi, so the monitor no longer joins the factory network. The
eFuse write is irreversible, so the command is sent only with --yes. Without
--yes the script lists the monitors it would send to.

Monitors are found by USB VID:PID 303A:1001 and named by their USB serial
number, which is the monitor MAC. The hardware identity must be programmed
first (program_hardware_identity.py), otherwise the monitor replies
ERROR IDENTITY_NOT_SET. The exit code is 1 if any monitor does not reply
OK CHECKOUT.

The monitor reads serial commands about 11 s after power-on, and never in
offline mode or during the LED test. A command sent earlier waits in the USB
buffer, so the default timeout of 30 s covers a monitor that was just
plugged in.

Dependency:
    python3 -m pip install pyserial

Usage:
    python3 factory_checkout.py                      # list monitors, send nothing
    python3 factory_checkout.py --yes                # CHECKOUT on every monitor
    python3 factory_checkout.py --ports COM5 COM9 --yes
    python3 factory_checkout.py --yes --csv checkout.csv
    python3 factory_checkout.py --interactive        # factory station loop

--interactive lists the monitors and locks them when Enter is pressed (s scans
again, q quits). Keys pressed before a prompt are ignored. Results are shown in
colour and appended to checkout-<date>.csv. Monitors locked earlier in the run
are skipped, so the next batch can be plugged in without restarting.
"""

import argparse
import csv
import os
import sys
import threading
import time

import serial
from serial.tools import list_ports


VID = 0x303A
PID = 0x1001
OK_REPLY = "OK CHECKOUT"
VERSION = "1.1.0"

GREEN = "\033[92m"
RED = "\033[91m"
RESET = "\033[0m"


def find_monitors(only_ports):
    monitors = []
    for port in list_ports.comports():
        if port.vid != VID or port.pid != PID:
            continue
        if only_ports and port.device.upper() not in only_ports:
            continue
        monitors.append({"port": port.device, "mac": port.serial_number or "?"})
    return sorted(monitors, key=lambda monitor: monitor["port"])


def checkout(monitor, timeout):
    connection = serial.Serial()
    connection.port = monitor["port"]
    connection.baudrate = 115200
    connection.timeout = 0.2
    connection.dtr = False
    connection.rts = False
    try:
        connection.open()
    except serial.SerialException as error:
        monitor["result"] = f"ERROR PORT {error}"
        return

    try:
        time.sleep(1)
        connection.reset_input_buffer()
        connection.write(b"#AG CHECKOUT\n")
        received = b""
        deadline = time.time() + timeout
        while time.time() < deadline:
            received += connection.read(4096)
            text = received.decode("utf-8", "replace").replace("\r", "")
            for line in text.split("\n"):
                if line.startswith(("#AG OK", "#AG ERROR")):
                    monitor["result"] = line[4:]
                    return
        monitor["result"] = "NO REPLY (still booting, offline mode or LED test?)"
    except serial.SerialException as error:
        monitor["result"] = f"ERROR PORT {error}"
    finally:
        connection.close()


def checkout_all(monitors, timeout):
    threads = [threading.Thread(target=checkout, args=(monitor, timeout)) for monitor in monitors]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return sum(1 for monitor in monitors if monitor["result"] != OK_REPLY)


def print_monitors(monitors, colour):
    for monitor in monitors:
        line = f"  {monitor['port']:<8} {monitor['mac']:<18}"
        if "result" not in monitor:
            print(line)
        elif not colour:
            print(f"{line} {monitor['result']}")
        else:
            code = GREEN if monitor["result"] == OK_REPLY else RED
            print(f"{code}{line} {monitor['result']}{RESET}")


def append_csv(path, monitors):
    """Append one row per monitor; write the header when the file is new."""
    new_file = not os.path.exists(path)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(path, "a", newline="") as file:
        writer = csv.writer(file)
        if new_file:
            writer.writerow(["time", "port", "mac", "result"])
        for monitor in monitors:
            writer.writerow([stamp, monitor["port"], monitor["mac"], monitor["result"]])


def flush_input():
    """Drop keys pressed before the prompt appeared."""
    try:
        import msvcrt
    except ImportError:
        try:
            import termios

            termios.tcflush(sys.stdin, termios.TCIFLUSH)
        except Exception:
            pass
        return
    while msvcrt.kbhit():
        msvcrt.getwch()


def ask(prompt):
    """Read one answer typed after the prompt; end of input quits."""
    flush_input()
    try:
        return input(prompt).strip().lower()
    except EOFError:
        return "q"


def interactive(only_ports, timeout, csv_path) -> int:
    os.system("")  # turn on ANSI colours in the Windows console
    print(f"AirGradient factory checkout {VERSION}")
    print("Locks eFuse BLK3 on every connected monitor. This cannot be undone.")
    locked = set()  # MACs that replied OK CHECKOUT in this run
    while True:
        print()
        monitors = find_monitors(only_ports)
        pending = [monitor for monitor in monitors if monitor["mac"] not in locked]
        skipped = len(monitors) - len(pending)

        if not pending:
            if monitors:
                message = f"All {skipped} connected monitor(s) are locked. Unplug them,"
            else:
                message = "No monitors found."
            answer = ask(f"{message} Plug in the next monitors and press Enter (q = quit): ")
            if answer == "q":
                return 0
            continue

        print(f"{len(pending)} monitor(s) to lock:")
        print_monitors(pending, colour=False)
        if skipped:
            print(f"  ({skipped} already locked in this run, skipped)")
        answer = ask(f"Enter = lock {len(pending)} monitor(s), s = scan again, q = quit: ")
        if answer == "q":
            return 0
        if answer != "":
            continue

        print(f"Sending CHECKOUT, up to {timeout:.0f} s ...")
        failed = checkout_all(pending, timeout)
        print_monitors(pending, colour=True)
        append_csv(csv_path, pending)
        locked.update(
            monitor["mac"]
            for monitor in pending
            if monitor["result"] == OK_REPLY and monitor["mac"] != "?"
        )
        summary = f"{len(pending) - failed} OK, {failed} NOT OK"
        print(f"{RED if failed else GREEN}{summary}{RESET}   (saved to {csv_path})")
        if failed:
            print("Set the NOT OK monitors aside and check them.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--ports", nargs="+", help="only these ports, for example COM5 COM9")
    parser.add_argument(
        "--yes", action="store_true", help="send CHECKOUT (burns eFuse, irreversible)"
    )
    parser.add_argument(
        "--timeout", type=float, default=30.0, help="seconds to wait for each reply"
    )
    parser.add_argument("--csv", help="append time, port, MAC and result to this file")
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="ask before each batch and log to checkout-<date>.csv unless --csv is given",
    )
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args()

    only_ports = {port.upper() for port in args.ports} if args.ports else None

    if args.interactive:
        csv_path = args.csv or f"checkout-{time.strftime('%Y-%m-%d')}.csv"
        try:
            return interactive(only_ports, args.timeout, csv_path)
        except KeyboardInterrupt:
            return 0

    monitors = find_monitors(only_ports)
    if not monitors:
        print("ERROR: no ESP32-C3 monitors (303A:1001) found", file=sys.stderr)
        return 1

    if not args.yes:
        print(f"{len(monitors)} monitor(s) found. Add --yes to send CHECKOUT (irreversible):")
        print_monitors(monitors, colour=False)
        return 0

    failed = checkout_all(monitors, args.timeout)
    print_monitors(monitors, colour=False)
    print(f"{len(monitors) - failed} OK, {failed} not OK")
    if args.csv:
        append_csv(args.csv, monitors)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
