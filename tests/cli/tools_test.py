import re
from types import SimpleNamespace
from bt_dualboot import __version__
from bt_dualboot.bluetooth_device import BluetoothDevice
from bt_dualboot.cli.app import Application
from bt_dualboot.cli.tools import print_devices_list


def _print_with_common_args(*args, **kwrd):
    print_devices_list(
        "cap",
        "Caption",
        *args,
        annotation="The Annotation",
        message_not_found="not found",
        **kwrd
    )  # fmt: skip


def test_version():
    with open("pyproject.toml") as f:
        for line in f:
            res = re.match(r"^version = ['\"](\d+\.\d+\.\d+)['\"]\s*", line)

            if res is not None:
                pyproject_toml_version = res.groups()[0]
                assert __version__ == pyproject_toml_version, \
                    "version mismatch between pyproject.toml and bt_dualboot.__version__; invoke dev/pre-release/update-version to fix"
                return

    assert False, "no version= found in pyproject.toml"


class Test__print_devices_list:
    def test_bot_two_devices(self, capsys):
        _print_with_common_args(
            [
                BluetoothDevice(mac="AA:BB:CC:11", name="Device Name #1"),
                BluetoothDevice(mac="AA:BB:CC:22", name="Device Name #2"),
            ],
            bot=True,
        )
        stdout, stderr = capsys.readouterr()
        assert stdout == "cap AA:BB:CC:11 Device Name #1\ncap AA:BB:CC:22 Device Name #2\n"

    def test_bot_none(self, capsys):
        _print_with_common_args([], bot=True)
        stdout, stderr = capsys.readouterr()
        assert stdout == "cap NONE\n"

    def test_two_devices(self, capsys, snapshot):
        _print_with_common_args(
            [
                BluetoothDevice(mac="AA:BB:CC:11", name="Device Name #1"),
                BluetoothDevice(mac="AA:BB:CC:22", name="Device Name #2"),
            ],
        )
        stdout, stderr = capsys.readouterr()
        snapshot.assert_match(stdout, "stdout")

    def test_none(self, capsys, snapshot):
        _print_with_common_args([])
        stdout, stderr = capsys.readouterr()
        snapshot.assert_match(stdout, "stdout")


def test_list_devices_shows_ambiguous_ble_devices_in_own_section(monkeypatch, capsys):
    ambiguous_device = BluetoothDevice(mac="D1:08:77:3F:94:7A", name="Bonobo V2 RGB")

    class SyncManagerStub:
        def devices_both_synced(self):
            return []

        def devices_needs_sync(self):
            return []

        def devices_absent_windows(self):
            return []

        def devices_ble_mapping_ambiguous(self):
            return [ambiguous_device]

    app = Application(SimpleNamespace(bot=False))
    monkeypatch.setattr(app, "_sync_manager", lambda: SyncManagerStub())

    app.list_devices()

    stdout, _ = capsys.readouterr()
    assert "BLE devices needing mapping" in stdout
    assert "[D1:08:77:3F:94:7A] Bonobo V2 RGB" in stdout
    assert "matching is ambiguous" in stdout
