import configparser

from bt_dualboot.bt_linux import ble
from bt_dualboot.bt_linux.ble import bluez_info_sections, update_info_text


def test_bluez_info_sections_include_ble_role_compatibility_and_optional_csrk():
    keys = {
        "ltk": "A1" * 16,
        "ediv": 4660,
        "erand": 1311768467463790320,
        "irk": "B2" * 16,
        "csrk": "C3" * 16,
        "csrk_inbound": "D4" * 16,
    }

    sections = bluez_info_sections(keys)
    expected_ltk = {
        "Key": "A1" * 16,
        "Authenticated": "0",
        "EncSize": "16",
        "EDiv": "4660",
        "Rand": "1311768467463790320",
    }
    assert sections["IdentityResolvingKey"] == {"Key": "B2" * 16}
    for section in ("LongTermKey", "PeripheralLongTermKey", "SlaveLongTermKey"):
        assert sections[section] == expected_ltk
    assert sections["RemoteSignatureKey"]["Key"] == "C3" * 16
    assert sections["LocalSignatureKey"]["Key"] == "D4" * 16


def test_update_info_text_preserves_address_type_and_unrelated_sections():
    original = """[General]
Name=Test device
AddressType=public

[LinkKey]
Key=11223344556677889900AABBCCDDEEFF
"""
    updated = update_info_text(original, {"irk": "A1" * 16})
    parser = configparser.ConfigParser()
    parser.optionxform = str
    parser.read_string(updated)

    assert parser.get("General", "Name") == "Test device"
    assert parser.get("General", "AddressType") == "public"
    assert parser.get("LinkKey", "Key") == "11223344556677889900AABBCCDDEEFF"
    assert parser.get("IdentityResolvingKey", "Key") == "A1" * 16


def test_synchronize_bluez_device_backups_updates_and_renames(tmp_path, monkeypatch):
    adapter = tmp_path / "adapter"
    old_directory = adapter / "EE:27:7D:83:AD:F6"
    old_directory.mkdir(parents=True)
    old_info = old_directory / "info"
    old_info.write_text("[General]\nName=BLE device\nAddressType=public\n")
    backup_dir = tmp_path / "backups"
    monkeypatch.setattr("bt_dualboot.bt_linux.devices.LINUX_BT_DIR", str(tmp_path))
    monkeypatch.setattr(ble, "BACKUP_DIR", str(backup_dir))

    calls = []
    monkeypatch.setattr(ble, "_stop_bluetooth", lambda: calls.append("stop"))
    monkeypatch.setattr(ble, "_start_bluetooth", lambda: calls.append("start"))

    ble.synchronize_bluez_device(
        "adapter",
        "EE:27:7D:83:AD:F6",
        "C0:C7:F4:62:42:F2",
        {"irk": "A1" * 16},
    )

    target_info = adapter / "C0:C7:F4:62:42:F2" / "info"
    assert target_info.exists()
    assert "Key = " + "A1" * 16 in target_info.read_text()
    assert not old_directory.exists()
    backups = list(backup_dir.rglob("info"))
    assert len(backups) == 1
    assert "AddressType=public" in backups[0].read_text()
    assert calls == ["stop", "start"]


def test_synchronize_bluez_device_dry_run_does_not_touch_filesystem_or_service(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr("bt_dualboot.bt_linux.devices.LINUX_BT_DIR", str(tmp_path))
    old_info = tmp_path / "adapter" / "old" / "info"
    old_info.parent.mkdir(parents=True)
    old_info.write_text("[General]\nName=BLE device\n")
    monkeypatch.setattr(
        ble,
        "_stop_bluetooth",
        lambda: (_ for _ in ()).throw(AssertionError("service should stay running")),
    )

    ble.synchronize_bluez_device("adapter", "old", "new", {"irk": "A1" * 16}, dry_run=True)

    assert "DRY RUN" in capsys.readouterr().out
    assert old_info.read_text() == "[General]\nName=BLE device\n"
    assert not (tmp_path / "adapter" / "new").exists()
