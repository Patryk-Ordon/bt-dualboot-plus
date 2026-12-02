from .shared_fixtures import *
from bt_dualboot.bt_windows.devices import *

#
# NOTE: helper `wp()` imported from `tests.windows_registry.shared_fixtures`
#

"""
@see tests.bt_windows.shared_fixtures for test set explanation
"""


def test_extract_adapter_mac():
    key = r"ControlSet001\Services\BTHPORT\Parameters\Keys\d46d6d97629b"
    assert extract_adapter_mac(key) == "D4:6D:6D:97:62:9B"


def test_get_devices(windows_registry, import_devices, test_scheme):
    devices = get_devices(windows_registry)

    for device in devices:
        assert device.mac in list(test_scheme[device.adapter_mac].keys())
        assert device.pairing_key == test_scheme[device.adapter_mac][device.mac]


def test_get_devices__source(windows_registry, import_devices):
    devices = get_devices(windows_registry)
    for device in devices:
        assert device.is_source_windows()


def test_get_devices_parses_ble_registry_subkey():
    class Registry:
        def export_as_config(self, _):
            import configparser

            data = configparser.ConfigParser()
            data.read_string(
                """[PYTHONCHNTPWEXCHANGE\\ControlSet001\\Services\\BTHPORT\\Parameters\\Keys\\001122334455\\66778899aabb]
"LTK"=hex:01,02,03,04,05,06,07,08,09,0a,0b,0c,0d,0e,0f,10
"IRK"=hex:11,12,13,14,15,16,17,18,19,1a,1b,1c,1d,1e,1f,20
"EDIV"=dword:00001234
"ERand"=hex(b):01,02,03,04,05,06,07,08
"Address"=hex(b):f2,42,62,f4,c7,c0,00,00
"Name"="Windows BLE device"
"""
            )
            return data

    device = get_devices(Registry())[0]
    assert device.mac == "C0:C7:F4:62:42:F2"
    assert device.registry_mac == "66:77:88:99:AA:BB"
    assert device.adapter_mac == "00:11:22:33:44:55"
    assert device.name == "Windows BLE device"
    assert device.ble_keys == {
        "ltk": "0102030405060708090A0B0C0D0E0F10",
        "irk": "1112131415161718191A1B1C1D1E1F20",
        "ediv": 0x1234,
        "erand": int.from_bytes(bytes.fromhex("0102030405060708"), byteorder="little"),
    }


def test_get_devices_keeps_ble_record_without_link_key_values():
    class Registry:
        def export_as_config(self, _):
            import configparser

            data = configparser.ConfigParser()
            data.read_string(
                """[PYTHONCHNTPWEXCHANGE\\ControlSet001\\Services\\BTHPORT\\Parameters\\Keys\\001122334455\\66778899aabb]
"SupportedTechnologies"=LE;
"AddressType"=dword:00000000
"""
            )
            return data

    device = get_devices(Registry())[0]
    assert device.pairing_key is None
    assert device.is_ble()


def test_get_devices_reads_windows_name_from_bthle_enumeration():
    import configparser

    registry_key = (
        "PYTHONCHNTPWEXCHANGE\\ControlSet001\\Services\\BTHPORT\\Parameters\\Keys"
        "\\001122334455\\66778899aabb"
    )
    enum_key = "PYTHONCHNTPWEXCHANGE\\ControlSet001\\Enum\\BTHLE\\Dev_66778899aabb\\8&1234"

    class Registry:
        def export_as_config(self, path):
            data = configparser.ConfigParser()
            if path.endswith("\\Keys"):
                data.read_string(
                    '[{}]\n"LTK"=hex:{}\n"EDIV"=dword:00000000\n"ERand"=hex(b):00,00,00,00,00,00,00,00\n"Address"=hex(b):bb,aa,99,88,77,66,00,00\n'.format(
                        registry_key,
                        ",".join(["01"] * 16),
                    )
                )
            elif path.endswith("\\BTHLE"):
                data.read_string('[{}]\n"FriendlyName"="Bonobo V2 RGB"\n'.format(enum_key))
            return data

    device = get_devices(Registry())[0]
    assert device.mac == "66:77:88:99:AA:BB"
    assert device.name == "Bonobo V2 RGB"


def test_get_devices_leaves_name_missing_when_enum_record_has_no_matching_address():
    import configparser

    class Registry:
        def export_as_config(self, path):
            data = configparser.ConfigParser()
            if path.endswith("\\Keys"):
                data.read_string(
                    """[PYTHONCHNTPWEXCHANGE\\ControlSet001\\Services\\BTHPORT\\Parameters\\Keys\\001122334455\\66778899aabb]
"LTK"=hex:01,02,03,04,05,06,07,08,09,0a,0b,0c,0d,0e,0f,10
"EDIV"=dword:00001234
"ERand"=hex(b):01,02,03,04,05,06,07,08
"""
                )
            elif path.endswith("\\BTHLE"):
                data.read_string(
                    """[PYTHONCHNTPWEXCHANGE\\ControlSet001\\Enum\\BTHLE\\Dev_ffffffffffff\\8&1234]
"FriendlyName"="Unrelated device"
"""
                )
            return data

    device = get_devices(Registry())[0]
    assert device.name is None
