from pytest import fixture
from unittest.mock import patch
from bt_dualboot.bt_sync_manager import BtSyncManager
from bt_dualboot.bluetooth_device import BluetoothDevice
import bt_dualboot.bt_sync_manager.bt_sync_manager as bt_sync_module

# EXPERIMENTAL:
# import windows_registry_test fixtures
# implies usage of `tests.bt_windows.shared_fixtures` fixtures
#   which implies `tests.windows_registry.shared_fixtures`
#   with it's `windows_registry_test/sample_data/`
from tests.bt_windows.shared_fixtures import *
from tests.bt_linux.shared_fixtures import *


SAMPLE_PUSH_MAC1 = "C2:9E:1D:E2:3D:A5"
SAMPLE_PUSH_MAC2 = "B8:94:A5:FD:F1:0A"


@fixture
def sync_manager(import_devices, windows_registry):
    return BtSyncManager(windows_registry)


@fixture
@patch("bt_dualboot.bt_linux.devices.LINUX_BT_DIR", bt_linux_sample_01_unwrapped())
def just_pushed(sync_manager):
    sync_manager.push([SAMPLE_PUSH_MAC1])
    sync_manager.flush_cache()


@patch("bt_dualboot.bt_linux.devices.LINUX_BT_DIR", bt_linux_sample_01_unwrapped())
class TestBtSyncManager__Initial:
    def test_devices_both_synced(self, sync_manager):
        expected_macs = ["A4:BF:C6:D0:E5:FF", "B6:C2:D3:E5:F2:0D", "A4:80:1D:C5:4F:7E"]

        devices = sync_manager.devices_both_synced()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)

    def test_devices_needs_sync(self, sync_manager):
        expected_macs = [
            "C2:9E:1D:E2:3D:A5",
            "B8:94:A5:FD:F1:0A",
        ]

        devices = sync_manager.devices_needs_sync()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)

    def test_devices_absent_windows(self, sync_manager):
        expected_macs = ["D1:8A:4E:71:5D:C1", "C4:72:B3:6F:82:42"]

        devices = sync_manager.devices_absent_windows()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)


@patch("bt_dualboot.bt_linux.devices.LINUX_BT_DIR", bt_linux_sample_01_unwrapped())
class TestBtSyncManager__AfterSync:
    def test_devices_both_synced(self, sync_manager, just_pushed):
        expected_macs = [
            "A4:BF:C6:D0:E5:FF",
            "B6:C2:D3:E5:F2:0D",
            "A4:80:1D:C5:4F:7E",
            "C2:9E:1D:E2:3D:A5",
        ]

        devices = sync_manager.devices_both_synced()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)

    def test_devices_needs_sync(self, sync_manager, just_pushed):
        expected_macs = [
            "B8:94:A5:FD:F1:0A",
        ]

        devices = sync_manager.devices_needs_sync()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)

    def test_devices_absent_windows(self, sync_manager, just_pushed):
        expected_macs = ["D1:8A:4E:71:5D:C1", "C4:72:B3:6F:82:42"]

        devices = sync_manager.devices_absent_windows()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)


@patch("bt_dualboot.bt_linux.devices.LINUX_BT_DIR", bt_linux_sample_01_unwrapped())
class TestBtSyncManager__push:
    def assert_effect(self, sync_manager):
        expected_macs = ["B8:94:A5:FD:F1:0A"]

        devices = sync_manager.devices_needs_sync()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)

    def test_ensure_push_resets_cache(self, sync_manager):
        # populate & corrupt cache
        sync_manager.devices_needs_sync()
        sync_manager.index_cache[SAMPLE_PUSH_MAC1].pop()

        sync_manager.push(BluetoothDevice(mac=SAMPLE_PUSH_MAC1))
        # EXPECT no exceptions raised
        assert True

    def test_push_accept_single_mac(self, sync_manager):
        sync_manager.push(SAMPLE_PUSH_MAC1)
        self.assert_effect(sync_manager)

    def test_push_accept_list_of_macs(self, sync_manager):
        sync_manager.push([SAMPLE_PUSH_MAC1])
        self.assert_effect(sync_manager)

    def test_push_accept_single_bt_instance(self, sync_manager):
        sync_manager.push(BluetoothDevice(mac=SAMPLE_PUSH_MAC1))
        self.assert_effect(sync_manager)

    def test_push_accept_list_of_bt_instances(self, sync_manager):
        sync_manager.push([BluetoothDevice(mac=SAMPLE_PUSH_MAC1)])
        self.assert_effect(sync_manager)

    def test_push_updates_multiple_devices(self, sync_manager):
        sync_manager.push([SAMPLE_PUSH_MAC1, SAMPLE_PUSH_MAC2])
        assert sync_manager.devices_needs_sync() == []


def test_push_syncs_ble_from_windows_to_bluez_when_addresses_differ(monkeypatch):
    shared_irk = "AB" * 16
    linux_device = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac="EE:27:7D:83:AD:F6",
        adapter_mac="00:11:22:33:44:55",
        ble_keys={"ltk": "A1" * 16, "irk": shared_irk},
    )
    windows_device = BluetoothDevice(
        source=BluetoothDevice.source_windows(),
        mac="C0:C7:F4:62:42:F2",
        registry_mac="66:77:88:99:AA:BB",
        adapter_mac="00:11:22:33:44:55",
        ble_keys={"ltk": "B2" * 16, "ediv": 1, "erand": 2, "irk": shared_irk},
    )
    monkeypatch.setattr(bt_sync_module, "get_linux_devices", lambda: [linux_device])
    monkeypatch.setattr(bt_sync_module, "get_windows_devices", lambda _: [windows_device])
    calls = []
    monkeypatch.setattr(
        bt_sync_module,
        "synchronize_bluez_device",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )

    manager = BtSyncManager(object())
    manager.push(linux_device.mac, dry_run=True)

    assert calls == [
        (
            (
                "00:11:22:33:44:55",
                "EE:27:7D:83:AD:F6",
                "C0:C7:F4:62:42:F2",
                windows_device.ble_keys,
            ),
            {"dry_run": True},
        )
    ]


def test_push_syncs_classic_and_ble_keys_for_dual_mode_device(monkeypatch):
    mac = "C0:C7:F4:62:42:F2"
    adapter_mac = "00:11:22:33:44:55"
    shared_irk = "AB" * 16
    linux_device = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac=mac,
        adapter_mac=adapter_mac,
        pairing_key="11" * 16,
        ble_keys={"ltk": "A1" * 16, "ediv": 1, "erand": 2, "irk": shared_irk},
        supported_technologies="BR/EDR;LE;",
    )
    windows_classic_device = BluetoothDevice(
        source=BluetoothDevice.source_windows(),
        mac=mac,
        adapter_mac=adapter_mac,
        pairing_key="22" * 16,
    )
    windows_ble_device = BluetoothDevice(
        source=BluetoothDevice.source_windows(),
        mac=mac,
        registry_mac=mac,
        adapter_mac=adapter_mac,
        ble_keys={"ltk": "B2" * 16, "ediv": 3, "erand": 4, "irk": shared_irk},
        supported_technologies="LE;",
    )

    class Registry:
        def __init__(self):
            self.imported = None

        def import_dict(self, data):
            self.imported = data

    registry = Registry()
    monkeypatch.setattr(bt_sync_module, "get_linux_devices", lambda: [linux_device])
    monkeypatch.setattr(
        bt_sync_module,
        "get_windows_devices",
        lambda _: [windows_classic_device, windows_ble_device],
    )
    ble_updates = []
    monkeypatch.setattr(
        bt_sync_module,
        "synchronize_bluez_device",
        lambda *args, **kwargs: ble_updates.append((args, kwargs)),
    )

    manager = BtSyncManager(registry)
    devices_needing_sync = manager.devices_needs_sync()
    assert devices_needing_sync == [linux_device]
    assert "LinkKey differs" in linux_device.sync_reason
    assert "BLE fields differ" in linux_device.sync_reason

    manager.push(mac)

    assert len(ble_updates) == 1
    assert registry.imported == {
        r"ControlSet001\Services\BTHPORT\Parameters\Keys\001122334455": {
            '"c0c7f46242f2"': "hex:" + ",".join(["11"] * 16)
        }
    }


def test_ble_devices_match_by_irk_when_addresses_differ_and_multiple_devices_exist(monkeypatch):
    shared_irk = "AB" * 16
    linux_keyboard = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac="EE:27:7D:83:AD:F6",
        adapter_mac="00:11:22:33:44:55",
        ble_keys={"ltk": "A1" * 16, "ediv": 1, "erand": 2, "irk": shared_irk},
    )
    linux_mouse = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac="DD:27:7D:83:AD:F6",
        adapter_mac="00:11:22:33:44:55",
        ble_keys={"ltk": "C3" * 16, "ediv": 3, "erand": 4, "irk": "CD" * 16},
    )
    windows_keyboard = BluetoothDevice(
        source=BluetoothDevice.source_windows(),
        mac="C0:C7:F4:62:42:F2",
        registry_mac="66:77:88:99:AA:BB",
        adapter_mac="00:11:22:33:44:55",
        ble_keys={"ltk": "A1" * 16, "ediv": 1, "erand": 2, "irk": shared_irk},
    )
    windows_mouse = BluetoothDevice(
        source=BluetoothDevice.source_windows(),
        mac="C1:C7:F4:62:42:F2",
        registry_mac="66:77:88:99:AA:BC",
        adapter_mac="00:11:22:33:44:55",
        ble_keys={"ltk": "D4" * 16, "ediv": 5, "erand": 6, "irk": "EF" * 16},
    )
    monkeypatch.setattr(
        bt_sync_module,
        "get_linux_devices",
        lambda: [linux_keyboard, linux_mouse],
    )
    monkeypatch.setattr(
        bt_sync_module,
        "get_windows_devices",
        lambda _: [windows_keyboard, windows_mouse],
    )

    manager = BtSyncManager(object())
    matches = manager._ble_matches()

    assert [(linux.mac, windows.mac) for linux, windows in matches] == [
        (linux_keyboard.mac, windows_keyboard.mac),
    ]
    assert [device.mac for device in manager.devices_both_synced()] == [linux_keyboard.mac]
    assert manager.devices_needs_sync() == []
    assert manager.devices_absent_windows() == []
    assert manager.devices_ble_mapping_ambiguous() == [linux_mouse]


def test_ble_match_is_not_reported_as_missing_windows_when_factory_reloads_devices(monkeypatch):
    linux_device = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac="C0:C7:F4:62:42:F2",
        adapter_mac="00:11:22:33:44:55",
        pairing_key="11" * 16,
        ble_keys={"ltk": "A1" * 16, "ediv": 1, "erand": 2},
        supported_technologies="LE;",
    )
    windows_device = BluetoothDevice(
        source=BluetoothDevice.source_windows(),
        mac=linux_device.mac,
        registry_mac="66:77:88:99:AA:BB",
        adapter_mac=linux_device.adapter_mac,
        ble_keys={"ltk": "B2" * 16, "ediv": 3, "erand": 4},
        supported_technologies="LE;",
    )
    monkeypatch.setattr(bt_sync_module, "get_linux_devices", lambda: [linux_device])
    monkeypatch.setattr(bt_sync_module, "get_windows_devices", lambda _: [windows_device])

    manager = BtSyncManager(object())
    assert [device.mac for device in manager.devices_needs_sync()] == [linux_device.mac]
    assert manager.devices_absent_windows() == []


def test_ble_devices_with_same_encryption_keys_are_synced_despite_optional_key_differences(monkeypatch):
    linux_device = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac="C0:C7:F4:62:42:F2",
        adapter_mac="00:11:22:33:44:55",
        ble_keys={
            "ltk": "A1" * 16,
            "ediv": 1,
            "erand": 2,
            "irk": "B2" * 16,
            "csrk": "C3" * 16,
        },
    )
    windows_device = BluetoothDevice(
        source=BluetoothDevice.source_windows(),
        mac=linux_device.mac,
        registry_mac="66:77:88:99:AA:BB",
        adapter_mac=linux_device.adapter_mac,
        ble_keys={
            "ltk": "A1" * 16,
            "ediv": 1,
            "erand": 2,
            "irk": "B2" * 16,
        },
    )
    monkeypatch.setattr(bt_sync_module, "get_linux_devices", lambda: [linux_device])
    monkeypatch.setattr(bt_sync_module, "get_windows_devices", lambda _: [windows_device])

    manager = BtSyncManager(object())
    assert manager.devices_needs_sync() == []
    assert [device.mac for device in manager.devices_both_synced()] == [linux_device.mac]


def test_ble_sync_status_reports_only_differing_required_fields(monkeypatch):
    linux_device = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac="C0:C7:F4:62:42:F2",
        adapter_mac="00:11:22:33:44:55",
        name="BT5.0 KB",
        ble_keys={"ltk": "A1" * 16, "ediv": 1, "erand": 2},
    )
    windows_device = BluetoothDevice(
        source=BluetoothDevice.source_windows(),
        mac=linux_device.mac,
        registry_mac="66:77:88:99:AA:BB",
        adapter_mac=linux_device.adapter_mac,
        name="Windows keyboard",
        ble_keys={"ltk": "A1" * 16, "ediv": 1, "erand": 9},
    )
    monkeypatch.setattr(bt_sync_module, "get_linux_devices", lambda: [linux_device])
    monkeypatch.setattr(bt_sync_module, "get_windows_devices", lambda _: [windows_device])

    manager = BtSyncManager(object())
    assert manager.devices_needs_sync() == [linux_device]
    assert linux_device.sync_reason == "BLE fields differ: ERAND"


def test_interactive_ble_resolution_lets_user_choose_windows_candidate(monkeypatch):
    linux_device = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac="D1:08:77:3F:94:7A",
        adapter_mac="00:11:22:33:44:55",
        name="Bonobo V2 RGB",
        ble_keys={"ltk": "A1" * 16},
        supported_technologies="LE;",
    )
    windows_devices = [
        BluetoothDevice(
            source=BluetoothDevice.source_windows(),
            mac=address,
            registry_mac=registry_mac,
            adapter_mac="00:11:22:33:44:55",
            ble_keys={"ltk": "B2" * 16, "ediv": index, "erand": index + 10},
            supported_technologies="LE;",
        )
        for index, (address, registry_mac) in enumerate(
            (
                ("A1:00:00:00:00:01", "A1:00:00:00:00:11"),
                ("A2:00:00:00:00:02", "A2:00:00:00:00:12"),
            ),
            1,
        )
    ]
    monkeypatch.setattr(bt_sync_module, "get_linux_devices", lambda: [linux_device])
    monkeypatch.setattr(bt_sync_module, "get_windows_devices", lambda _: windows_devices)
    monkeypatch.setattr("builtins.input", lambda _: "2")
    sync_calls = []
    monkeypatch.setattr(
        bt_sync_module,
        "synchronize_bluez_device",
        lambda *args, **kwargs: sync_calls.append((args, kwargs)),
    )

    manager = BtSyncManager(object())
    selected = manager.resolve_unmatched_ble(target_macs=[linux_device.mac])

    assert selected == [(linux_device, windows_devices[1])]
    assert [device.mac for device in manager.devices_needs_sync()] == [linux_device.mac]
    assert manager.devices_absent_windows() == []
    manager.push(linux_device.mac, dry_run=True)
    assert sync_calls[0][0][2] == windows_devices[1].mac


def test_ambiguous_ble_device_is_not_reported_as_missing_from_windows(monkeypatch):
    linux_device = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac="D1:08:77:3F:94:7A",
        adapter_mac="00:11:22:33:44:55",
        name="Bonobo V2 RGB",
        ble_keys={"ltk": "A1" * 16},
        supported_technologies="LE;",
    )
    windows_devices = [
        BluetoothDevice(
            source=BluetoothDevice.source_windows(),
            mac=address,
            registry_mac=registry_mac,
            adapter_mac="00:11:22:33:44:55",
            name=name,
            ble_keys={"ltk": "B2" * 16, "ediv": index, "erand": index + 10},
            supported_technologies="LE;",
        )
        for index, (address, registry_mac, name) in enumerate(
            (
                ("48:BC:E1:14:E3:E5", "48:BC:E1:14:E3:E5", "Galaxy S22"),
                ("D1:09:77:3F:94:7A", "D1:09:77:3F:94:7A", "Bonobo V2 RGB"),
            ),
            1,
        )
    ]
    monkeypatch.setattr(bt_sync_module, "get_linux_devices", lambda: [linux_device])
    monkeypatch.setattr(bt_sync_module, "get_windows_devices", lambda _: windows_devices)

    manager = BtSyncManager(object())
    assert manager.devices_absent_windows() == []
    assert manager.devices_ble_mapping_ambiguous() == [linux_device]
    assert manager.unmatched_ble_linux == [linux_device]
    assert manager.unmatched_ble_windows == windows_devices


def test_ble_devices_with_conflicting_irks_are_not_matched_even_when_addresses_match(monkeypatch):
    linux_device = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac="C0:C7:F4:62:42:F2",
        adapter_mac="00:11:22:33:44:55",
        name="BT5.0 KB",
        ble_keys={"ltk": "A1" * 16, "ediv": 1, "erand": 2, "irk": "B2" * 16},
        supported_technologies="LE;",
    )
    windows_device = BluetoothDevice(
        source=BluetoothDevice.source_windows(),
        mac=linux_device.mac,
        registry_mac=linux_device.mac,
        adapter_mac=linux_device.adapter_mac,
        name="BT5.0 KB",
        ble_keys={"ltk": "C3" * 16, "ediv": 3, "erand": 4, "irk": "D4" * 16},
        supported_technologies="LE;",
    )
    monkeypatch.setattr(bt_sync_module, "get_linux_devices", lambda: [linux_device])
    monkeypatch.setattr(bt_sync_module, "get_windows_devices", lambda _: [windows_device])

    manager = BtSyncManager(object())
    assert manager._ble_matches() == []
    assert manager.devices_needs_sync() == []
    assert manager.devices_absent_windows() == []
    assert manager.devices_ble_mapping_ambiguous() == [linux_device]


def test_single_unmatched_ble_pair_is_not_guessed_automatically(monkeypatch):
    linux_device = BluetoothDevice(
        source=BluetoothDevice.source_linux(),
        mac="EE:27:7D:83:AD:F6",
        adapter_mac="00:11:22:33:44:55",
        ble_keys={"ltk": "A1" * 16, "ediv": 1, "erand": 2},
        supported_technologies="LE;",
    )
    windows_device = BluetoothDevice(
        source=BluetoothDevice.source_windows(),
        mac="C0:C7:F4:62:42:F2",
        registry_mac="66:77:88:99:AA:BB",
        adapter_mac=linux_device.adapter_mac,
        ble_keys={"ltk": "C3" * 16, "ediv": 3, "erand": 4},
        supported_technologies="LE;",
    )
    monkeypatch.setattr(bt_sync_module, "get_linux_devices", lambda: [linux_device])
    monkeypatch.setattr(bt_sync_module, "get_windows_devices", lambda _: [windows_device])

    manager = BtSyncManager(object())
    assert manager._ble_matches() == []
    assert manager.devices_needs_sync() == []
    assert manager.devices_ble_mapping_ambiguous() == [linux_device]
