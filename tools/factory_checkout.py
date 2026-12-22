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
"""

import argparse
import csv
import sys
import threading
import time

import serial
from serial.tools import list_ports


VID = 0x303A
PID = 0x1001
OK_REPLY = "OK CHECKOUT"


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
    parser.add_argument("--csv", help="save time, port, MAC and result to this file")
    args = parser.parse_args()

    only_ports = {port.upper() for port in args.ports} if args.ports else None
    monitors = find_monitors(only_ports)
    if not monitors:
        print("ERROR: no ESP32-C3 monitors (303A:1001) found", file=sys.stderr)
        return 1

    if not args.yes:
        print(f"{len(monitors)} monitor(s) found. Add --yes to send CHECKOUT (irreversible):")
        for monitor in monitors:
            print(f"  {monitor['port']:<8} {monitor['mac']}")
        return 0

    threads = [
        threading.Thread(target=checkout, args=(monitor, args.timeout)) for monitor in monitors
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    failed = 0
    for monitor in monitors:
        print(f"{monitor['port']:<8} {monitor['mac']:<18} {monitor['result']}")
        if monitor["result"] != OK_REPLY:
            failed += 1
    print(f"{len(monitors) - failed} OK, {failed} not OK")

    if args.csv:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(args.csv, "w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["time", "port", "mac", "result"])
            for monitor in monitors:
                writer.writerow([stamp, monitor["port"], monitor["mac"], monitor["result"]])

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
