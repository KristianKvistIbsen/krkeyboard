"""Finds the keyboard in write mode and copies firmware onto it.

In write mode (bootmagic) the RP2040 shows up as a small USB drive named
RPI-RP2. It restarts by itself once it has received a complete .uf2 file.
"""

import json
import os
import subprocess
import time
from pathlib import Path

LABEL = "RPI-RP2"
USB_ID = ("444d", "3435")


class FlashError(Exception):
    pass


def find_drives():
    """[(device, mount point or None)] for every RP2040 in write mode."""
    result = subprocess.run(
        ["lsblk", "--json", "--output", "PATH,LABEL,MOUNTPOINTS"],
        capture_output=True, text=True, timeout=10,
    )  # fmt: skip
    found = []

    def visit(devices):
        for device in devices:
            if device.get("label") == LABEL:
                mounts = [m for m in device.get("mountpoints") or [] if m]
                found.append((device["path"], mounts[0] if mounts else None))
            visit(device.get("children", []))

    if result.returncode == 0:
        visit(json.loads(result.stdout).get("blockdevices", []))
    return found


def keyboard_connected(root=Path("/sys/bus/usb/devices")):
    for device in root.glob("*"):
        try:
            ids = tuple((device / name).read_text().strip() for name in ("idVendor", "idProduct"))
        except OSError:
            continue
        if ids == USB_ID:
            return True
    return False


def _mounted(device):
    """The drive's mount point, mounting it if the desktop hasn't already."""
    error = ""
    for _ in range(10):
        mount = dict(find_drives()).get(device)
        if mount:
            return Path(mount)
        result = subprocess.run(
            ["udisksctl", "mount", "--block-device", device],
            capture_output=True, text=True, timeout=30,
        )  # fmt: skip
        error = result.stderr.strip()
        time.sleep(0.3)
    raise FlashError(f"Couldn't open the keyboard's drive. {error}")


def _wait(condition, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.3)
    return False


def write(uf2, device):
    """Copy the firmware over, then check that the keyboard comes back."""
    mount = _mounted(device)
    try:
        info = (mount / "INFO_UF2.TXT").read_text(errors="replace")
    except OSError as error:
        raise FlashError(f"{mount} doesn't look like the keyboard's drive.") from error
    if LABEL not in info:
        raise FlashError(f"{mount} is not an RP2040 in write mode.")

    data = uf2.read_bytes()
    copy_error = None
    try:
        with open(mount / uf2.name, "wb") as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
    except OSError as error:
        # The board restarts the moment it has everything, which can cut off
        # the last bit of file bookkeeping. Whether it restarted decides.
        copy_error = error

    if not _wait(lambda: device not in dict(find_drives()), 15):
        raise FlashError(f"The keyboard didn't accept the firmware. {copy_error or ''}".strip())
    if not _wait(keyboard_connected, 15):
        raise FlashError(
            "The firmware was copied, but the keyboard hasn't come back. "
            "Unplug it, then plug it in again."
        )
