import configparser
import os
import shutil
import subprocess
import tempfile
from datetime import datetime


BACKUP_DIR = "/var/backup/bt-dualboot/bluez"


class BlueZUpdateError(RuntimeError):
    pass


def bluez_info_sections(ble_keys):
    """Build the BlueZ key sections for a Windows BLE pairing."""
    sections = {}
    if ble_keys.get("irk"):
        sections["IdentityResolvingKey"] = {"Key": ble_keys["irk"]}

    ltk = ble_keys.get("ltk")
    if ltk:
        long_term_key = {
            "Key": ltk,
            "Authenticated": "0",
            "EncSize": "16",
            "EDiv": str(ble_keys["ediv"]),
            "Rand": str(ble_keys["erand"]),
        }
        for section in ("LongTermKey", "PeripheralLongTermKey", "SlaveLongTermKey"):
            sections[section] = dict(long_term_key)

    if ble_keys.get("csrk"):
        sections["RemoteSignatureKey"] = {
            "Key": ble_keys["csrk"],
            "Counter": "0",
            "Authenticated": "false",
        }
    if ble_keys.get("csrk_inbound"):
        sections["LocalSignatureKey"] = {
            "Key": ble_keys["csrk_inbound"],
            "Counter": "0",
            "Authenticated": "false",
        }
    return sections


def update_info_text(text, ble_keys):
    parser = configparser.ConfigParser()
    parser.optionxform = str
    parser.read_string(text)
    for section, values in bluez_info_sections(ble_keys).items():
        if not parser.has_section(section):
            parser.add_section(section)
        for key, value in values.items():
            parser.set(section, key, value)
    from io import StringIO

    output = StringIO()
    parser.write(output)
    return output.getvalue()


def _run(command):
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if result.returncode:
        raise BlueZUpdateError(
            "Command failed ({}): {}".format(" ".join(command), result.stderr.strip())
        )
    return result.stdout.strip()


def _stop_bluetooth():
    _run(["systemctl", "mask", "--runtime", "bluetooth"])
    try:
        _run(["systemctl", "stop", "bluetooth"])
        active = subprocess.run(
            ["systemctl", "is-active", "bluetooth"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )
        service_state = active.stdout.strip()
        if active.returncode not in (0, 3) or service_state not in ("inactive", "failed"):
            if service_state == "active":
                raise BlueZUpdateError("bluetooth.service is still active after stop")
            raise BlueZUpdateError(
                "Unable to verify that bluetooth.service stopped (state: {})".format(service_state or "unknown")
            )
        result = subprocess.run(
            ["pgrep", "-a", "bluetoothd"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )
        if result.returncode == 0 and result.stdout.strip():
            raise BlueZUpdateError("bluetoothd is still running: " + result.stdout.strip())
        if result.returncode not in (0, 1):
            raise BlueZUpdateError("Unable to verify that bluetoothd has stopped")
    except Exception:
        _run(["systemctl", "unmask", "--runtime", "bluetooth"])
        _run(["systemctl", "start", "bluetooth"])
        raise


def _start_bluetooth():
    _run(["systemctl", "unmask", "--runtime", "bluetooth"])
    _run(["systemctl", "start", "bluetooth"])


def synchronize_bluez_device(adapter_mac, old_device_mac, windows_device_mac, ble_keys, dry_run=False):
    """Back up and update a BlueZ info file, optionally moving it to Windows' address."""
    from bt_dualboot.bt_linux.devices import LINUX_BT_DIR

    adapter_dir = os.path.join(LINUX_BT_DIR, adapter_mac)
    old_dir = os.path.join(adapter_dir, old_device_mac)
    new_dir = os.path.join(adapter_dir, windows_device_mac)
    old_info = os.path.join(old_dir, "info")
    new_info = os.path.join(new_dir, "info")

    if not os.path.isfile(old_info):
        raise BlueZUpdateError("BlueZ info file not found: " + old_info)
    if old_dir != new_dir and os.path.exists(new_dir):
        raise BlueZUpdateError("Refusing to overwrite existing BlueZ device directory: " + new_dir)

    if dry_run:
        print("> DRY RUN: update BlueZ device {} -> {}".format(old_device_mac, windows_device_mac))
        return

    _stop_bluetooth()
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d--%H-%M-%S")
        backup_root = os.path.join(BACKUP_DIR, timestamp, adapter_mac)
        os.makedirs(backup_root, mode=0o700, exist_ok=True)
        shutil.copytree(old_dir, os.path.join(backup_root, old_device_mac))
        with open(old_info, "r") as source:
            updated = update_info_text(source.read(), ble_keys)

        fd, temporary_path = tempfile.mkstemp(prefix=".bt-dualboot-", dir=old_dir)
        try:
            with os.fdopen(fd, "w") as target:
                target.write(updated)
                target.flush()
                os.fsync(target.fileno())
            os.replace(temporary_path, old_info)
        finally:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)

        if old_dir != new_dir:
            os.rename(old_dir, new_dir)
    finally:
        _start_bluetooth()
