import re
from .convert import (
    mac_from_reg_key,
    mac_to_reg_key,
    hex_string_from_reg,
    is_mac_reg_key,
    registry_address,
    registry_hex_key,
    registry_integer,
)
from bt_dualboot.bluetooth_device import BluetoothDevice

REG_KEY__BLUETOOTH_PAIRING_KEYS = r"ControlSet001\Services\BTHPORT\Parameters\Keys"


def extract_adapter_mac(from_section_key):
    """Extracts adapter MAC from section key
    Args:
        from_section_key (str): kind of 'ControlSet001\\Services\\BTHPORT\\Parameters\\Keys\\d46d6d97629b'

    Returns:
        str: adapter MAC kind of 'D4:6D:6D:97:62:9B'
    """

    res = re.search(r"Services.BTHPORT.Parameters.Keys.([a-f0-9]+)(?:\\[a-f0-9]+)?$", from_section_key, re.I)
    if res is None:
        return None

    return mac_from_reg_key(res.groups()[0])


def _normalize_registry_value_names(section):
    """reged emits .reg-style quoted value names; normalize those for lookup."""
    return {
        key.strip('"').lower(): value
        for key, value in section.items()
    }


def _mac_tokens_from_registry_path(section_key):
    return {
        token.upper()
        for token in re.findall(r"(?<![a-f0-9])[a-f0-9]{12}(?![a-f0-9])", section_key, re.I)
    }


def _windows_device_names(windows_registry):
    names = {}
    name_fields = ("friendlyname", "name", "devicedesc")
    for enum_path in (
        r"ControlSet001\Enum\BTHLE",
        r"ControlSet001\Enum\BTHENUM",
    ):
        enum_data = windows_registry.export_as_config(enum_path)
        for section_key in enum_data.keys():
            path_macs = _mac_tokens_from_registry_path(section_key)
            if not path_macs:
                continue
            values = _normalize_registry_value_names(enum_data[section_key])
            name = next(
                (
                    values[field].strip().strip('"')
                    for field in name_fields
                    if values.get(field, "").strip().strip('"')
                ),
                None,
            )
            if name:
                for mac in path_macs:
                    names.setdefault(mac, name)
    return names


def _address_lookup_keys(mac):
    address = mac_to_reg_key(mac).upper()
    reversed_address = "".join(reversed([address[index : index + 2] for index in range(0, 12, 2)]))
    return {address, reversed_address}


def get_devices(windows_registry):
    """Returns all BluetoothDevice instances from windows registry
    Args:
        windows_registry (WindowsRegistry): instance used for export data

    Returns:
        list<BluetoothDevice>
            NOTE: filled only `mac`, `adapter_mac` and `pairing_key`
    """

    reg_data = windows_registry.export_as_config(REG_KEY__BLUETOOTH_PAIRING_KEYS)

    bluetooth_devices = []
    for section_key in reg_data.keys():
        adapter_mac = extract_adapter_mac(section_key)
        if adapter_mac is None:
            continue

        section = reg_data[section_key]
        child_match = re.search(r"Keys.[a-f0-9]+\\([a-f0-9]+)$", section_key, re.I)
        if child_match is not None:
            device_reg_key = child_match.group(1)
            values = _normalize_registry_value_names(section)
            ble_keys = {}
            for field in ("ltk", "irk", "csrk", "csrkinbound"):
                if field in values:
                    ble_keys[{"csrkinbound": "csrk_inbound"}.get(field, field)] = registry_hex_key(values[field])
            if "ediv" in values:
                ble_keys["ediv"] = registry_integer(values["ediv"], 32)
            if "erand" in values:
                ble_keys["erand"] = registry_integer(values["erand"], 64)
            supported_technologies = values.get("supportedtechnologies", "")
            if not ble_keys and "LE" not in supported_technologies.upper():
                continue

            mac = mac_from_reg_key(device_reg_key)
            if "address" in values:
                mac = registry_address(values["address"])
            bluetooth_devices.append(
                BluetoothDevice(
                    source=BluetoothDevice.source_windows(),
                    mac=mac,
                    registry_mac=mac_from_reg_key(device_reg_key),
                    adapter_mac=adapter_mac,
                    ble_keys=ble_keys,
                    supported_technologies=supported_technologies,
                    name=next(
                        (
                            values[key].strip('"')
                            for key in ("name", "devicename", "friendlyname", "device name")
                            if key in values
                        ),
                        None,
                    ),
                )
            )
            continue

        for device_mac_raw, pairing_key_raw in section.items():
            if not is_mac_reg_key(device_mac_raw):
                continue

            if ":" not in pairing_key_raw or not pairing_key_raw.lower().startswith("hex"):
                continue
            bluetooth_devices.append(
                BluetoothDevice(
                    source=BluetoothDevice.source_windows(),
                    mac=mac_from_reg_key(device_mac_raw),
                    registry_mac=mac_from_reg_key(device_mac_raw),
                    adapter_mac=adapter_mac,
                    pairing_key=hex_string_from_reg(pairing_key_raw),
                )
            )

    names_by_address = _windows_device_names(windows_registry)
    for device in bluetooth_devices:
        address_keys = _address_lookup_keys(device.mac)
        address_keys.update(_address_lookup_keys(device.registry_mac))
        for address in address_keys:
            if address in names_by_address:
                device.name = names_by_address[address]
                break

    return bluetooth_devices
