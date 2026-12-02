from bt_dualboot.bluetooth_device import BluetoothDevice
import re
from configparser import ConfigParser


def extract_macs(device_info_path):
    """Extracts adapter and device MAC from path to /info file

    Args:
        device_info_path (str): Kind of .../foo/A4:6B:6C:9D:E2:FB/B6:C2:D3:E5:F2:0D/info

    Returns:
        hash: Kind of { device_mac: <device MAC>, adapter_mac: <adapter MAC> }
    """

    match = re.search("([A-F0-9:]+)/([A-F0-9:]+)/info$", device_info_path)
    if match is None:
        return None

    adapter_mac, device_mac = match.groups()
    return {"device_mac": device_mac, "adapter_mac": adapter_mac}


def extract_info(device_info_path):
    """Extracts adapter info from Linux /path/to/info

    Args:
        device_info_path (str): Kind of .../foo/A4:6B:6C:9D:E2:FB/B6:C2:D3:E5:F2:0D/info

    Returns:
        hash: Kind of { name:, class:, pairing_key: }
    """
    config = ConfigParser()
    config.read(device_info_path)
    # fmt: off
    pairing_key = config.get("LinkKey", "Key", fallback=None)
    ble_keys = {}
    for section in ("LongTermKey", "PeripheralLongTermKey", "SlaveLongTermKey"):
        if config.has_option(section, "Key") and "ltk" not in ble_keys:
            ble_keys["ltk"] = config.get(section, "Key").replace(" ", "").upper()
    section_fields = {
        "IdentityResolvingKey": ("irk", "Key"),
        "RemoteSignatureKey": ("csrk", "Key"),
        "LocalSignatureKey": ("csrk_inbound", "Key"),
    }
    for section, (name, field) in section_fields.items():
        if config.has_option(section, field):
            ble_keys[name] = config.get(section, field).replace(" ", "").upper()

    ltk_section = next(
        (name for name in ("LongTermKey", "PeripheralLongTermKey", "SlaveLongTermKey") if config.has_section(name)),
        None,
    )
    if ltk_section:
        for field, name in (("EDiv", "ediv"), ("Rand", "erand")):
            for candidate in ("LongTermKey", "PeripheralLongTermKey", "SlaveLongTermKey"):
                if config.has_option(candidate, field):
                    ble_keys[name] = int(config.get(candidate, field), 10)
                    break

    return {
        "name": config.get("General", "Name", fallback=None),
        "class": config.get("General", "Class", fallback=None),
        "pairing_key": pairing_key,
        "ble_keys": ble_keys,
        "supported_technologies": config.get("General", "SupportedTechnologies", fallback=""),
    }
    # fmt: on


def bluetooth_device_factory(device_info_path):
    """Build BluetoothDevice instance for given /path/to/info

    Args:
        device_info_path (str): Kind of .../foo/A4:6B:6C:9D:E2:FB/B6:C2:D3:E5:F2:0D/info

    Returns:
        BluetoothDevice
    """

    macs = extract_macs(device_info_path)
    info = extract_info(device_info_path)

    return BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        device_class=info["class"],
        mac=macs["device_mac"],
        name=info["name"],
        pairing_key=info["pairing_key"],
        adapter_mac=macs["adapter_mac"],
        ble_keys=info["ble_keys"],
        supported_technologies=info["supported_technologies"],
        info_path=device_info_path,
    )
