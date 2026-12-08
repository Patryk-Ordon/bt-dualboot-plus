import sys
from contextlib import contextmanager

# fmt: off
from bt_dualboot.bt_linux.devices   import get_devices as get_linux_devices
from bt_dualboot.bt_windows.devices import get_devices as get_windows_devices
from bt_dualboot.bt_windows.convert import mac_to_reg_key, hex_string_to_reg_value
from bt_dualboot.bluetooth_device   import BluetoothDevice
from bt_dualboot.bt_linux.ble import synchronize_bluez_device
# fmt: on


class DeviceNotFoundError(Exception):
    pass


class BtSyncManager:
    """Provides service for syncing of bluetooth pairing keys between Linux and Windows

    Terms:
        push: synchronize classic keys from Linux to Windows and BLE keys from Windows to BlueZ
    """

    def __init__(self, windows_registry):
        self.windows_registry = windows_registry
        self.index_cache = None
        self.ble_matches_cache = None
        self.unmatched_ble_linux = []
        self.unmatched_ble_windows = []
        self.ble_overrides = {}

    def flush_cache(self):
        self.index_cache = None
        self.ble_matches_cache = None
        self.unmatched_ble_linux = []
        self.unmatched_ble_windows = []

    @contextmanager
    def no_cache(self):
        """
        Usage:
            with sync_manager.no_cache():
                pass
        """
        self.flush_cache()
        yield
        self.flush_cache()

    def _index_devices(self):
        """
        Indexes and chache BluetoothDevice lists both from Linux and Windows

        !cached

        NOTE: this index used to match Windows and Linux devices prior copy&update data

        Returns:
            dict<MAC:list<BluetoothDevice>>:
                key: device MAC
                value: (linux_device, windows_device) pair of BluetoothDevice instances
        """
        if self.index_cache is not None:
            return self.index_cache

        index = {}

        # fmt: off
        linux_devices   = get_linux_devices()
        windows_devices = get_windows_devices(self.windows_registry)
        # fmt: on

        for device in linux_devices:
            if device.pairing_key is None:
                continue
            if device.mac not in index:
                index[device.mac] = []
            index[device.mac].append(device)

        problem_devices_macs = [mac for mac, devices in index.items() if len(devices) > 1]

        if len(problem_devices_macs) > 0:
            # fmt: off
            print(
                f"WARNING: Following devices paired on Linux for multiple BT-adapters: {', '.join(problem_devices_macs)}",
                file=sys.stderr
            )
            # fmt: on

        for device in windows_devices:
            if device.pairing_key is None:
                continue
            if device.mac not in index:
                index[device.mac] = []
            index[device.mac].append(device)

        problem_devices_macs = [mac for mac, devices in index.items() if len(devices) > 2]

        if len(problem_devices_macs) > 0:
            # fmt: off
            print(
                f"WARNING: Following devices paired on Windows for multiple BT-adapters: {', '.join(problem_devices_macs)}",
                file=sys.stderr
            )
            # fmt: on

        self.index_cache = index
        return self.index_cache

    def _ble_matches(self):
        """Match BLE peers by their current/registry address, using a unique fallback only."""
        if self.ble_matches_cache is not None:
            return self.ble_matches_cache

        linux_devices = [device for device in get_linux_devices() if device.is_ble()]
        windows_ble_devices = [
            device for device in get_windows_devices(self.windows_registry) if device.is_ble()
        ]
        windows_devices = []
        for device in windows_ble_devices:
            if not all(key in device.ble_keys for key in ("ltk", "ediv", "erand")):
                print(
                    "WARNING: Windows BLE keys for {} are incomplete; skipping this device.".format(
                        device.mac
                    ),
                    file=sys.stderr,
                )
                continue
            windows_devices.append(device)
        if len(windows_devices) > 1:
            print(
                "WARNING: Multiple BLE devices found in the Windows registry; match by address where possible.",
                file=sys.stderr,
            )
        matches = []
        used_windows = set()
        override_targets = {}
        for linux_device in linux_devices:
            target = self.ble_overrides.get((linux_device.adapter_mac, linux_device.mac))
            if target is not None:
                override_targets[id(linux_device)] = target
                used_windows.update(
                    index
                    for index, windows_device in enumerate(windows_devices)
                    if (windows_device.adapter_mac, windows_device.registry_mac) == target
                )

        for linux_device in linux_devices:
            if id(linux_device) in override_targets:
                continue
            candidates = [
                (index, windows_device)
                for index, windows_device in enumerate(windows_devices)
                if index not in used_windows
                and self._same_ble_peer(linux_device, windows_device)
            ]
            if len(candidates) == 1:
                index, windows_device = candidates[0]
                other_linux_matches = [
                    candidate
                    for candidate in linux_devices
                    if candidate is not linux_device
                    and self._same_ble_peer(candidate, windows_device)
                ]
                if other_linux_matches:
                    continue
                matches.append((linux_device, windows_device))
                used_windows.add(index)

        for linux_device in linux_devices:
            target = override_targets.get(id(linux_device))
            if target is None:
                continue
            selected = next(
                (
                    (index, windows_device)
                    for index, windows_device in enumerate(windows_devices)
                    if (windows_device.adapter_mac, windows_device.registry_mac) == target
                ),
                None,
            )
            if selected is not None:
                index, windows_device = selected
                matches.append((linux_device, windows_device))
                used_windows.add(index)

        matched_linux = {id(linux_device) for linux_device, _ in matches}
        remaining_linux = [device for device in linux_devices if id(device) not in matched_linux]
        remaining_windows = [
            (index, device) for index, device in enumerate(windows_devices) if index not in used_windows
        ]
        self.unmatched_ble_linux = list(remaining_linux)
        self.unmatched_ble_windows = [device for _, device in remaining_windows]
        if remaining_linux and remaining_windows:
            print(
                "WARNING: Unmatched BLE records remain; device mapping is ambiguous.",
                file=sys.stderr,
            )
            for device in remaining_linux:
                print(
                    "  BlueZ: {} ({})".format(device.mac, device.name or "name unavailable"),
                    file=sys.stderr,
                )
            for device in self.unmatched_ble_windows:
                print(
                    "  Windows: {} ({}, registry {}, keys: {})".format(
                        device.mac,
                        device.name or "Windows name unavailable in Bluetooth registry",
                        device.registry_mac,
                        ", ".join(sorted(device.ble_keys.keys())) or "none",
                    ),
                    file=sys.stderr,
                )
            print(
                "  Use --sync-all in an interactive terminal to choose mappings; 0 skips a device.",
                file=sys.stderr,
            )
        self.ble_matches_cache = matches
        return self.ble_matches_cache

    def resolve_unmatched_ble(self, target_macs=None):
        """Interactively associate ambiguous BlueZ devices with Windows BLE records."""
        self._ble_matches()
        targets = set(target_macs) if target_macs is not None else None
        remaining_windows = list(self.unmatched_ble_windows)
        selected = []

        for linux_device in self.unmatched_ble_linux:
            if targets is not None and linux_device.mac not in targets:
                continue
            if not remaining_windows:
                break

            print(
                "\nChoose the matching Windows BLE record for {} ({})".format(
                    linux_device.mac, linux_device.name or "name unavailable"
                )
            )
            for index, windows_device in enumerate(remaining_windows, 1):
                print(
                    "  {}. Address {} ({}, registry {}, keys: {})".format(
                        index,
                        windows_device.mac,
                        windows_device.name or "Windows name unavailable in Bluetooth registry",
                        windows_device.registry_mac,
                        ", ".join(sorted(windows_device.ble_keys.keys())),
                    )
                )
            print("  0. Skip this device")

            while True:
                choice = input("Windows record number: ").strip()
                if choice.isdigit() and int(choice) <= len(remaining_windows):
                    break
                print("Enter 0 or a listed record number.")

            choice = int(choice)
            if choice == 0:
                continue
            windows_device = remaining_windows.pop(choice - 1)
            selected.append((linux_device, windows_device))
            self.ble_overrides[(linux_device.adapter_mac, linux_device.mac)] = (
                windows_device.adapter_mac,
                windows_device.registry_mac,
            )

        self.ble_matches_cache.extend(selected)
        selected_linux = {(linux.adapter_mac, linux.mac) for linux, _ in selected}
        selected_windows = {id(windows) for _, windows in selected}
        self.unmatched_ble_linux = [
            device
            for device in self.unmatched_ble_linux
            if (device.adapter_mac, device.mac) not in selected_linux
        ]
        self.unmatched_ble_windows = [
            device for device in self.unmatched_ble_windows if id(device) not in selected_windows
        ]
        return selected

    @staticmethod
    def _same_ble_peer(linux_device, windows_device):
        linux_irk = linux_device.ble_keys.get("irk")
        windows_irk = windows_device.ble_keys.get("irk")
        if linux_irk and windows_irk:
            if linux_irk != windows_irk:
                return False
            return True

        if linux_device.mac in (windows_device.mac, windows_device.registry_mac):
            return True

        key_fields = ("ltk", "ediv", "erand")
        return all(
            field in linux_device.ble_keys
            and field in windows_device.ble_keys
            and linux_device.ble_keys[field] == windows_device.ble_keys[field]
            for field in key_fields
        )

    def _get_reg_adapter_section_key(self, device):
        return (
            r"ControlSet001\Services\BTHPORT\Parameters\Keys" + "\\" + mac_to_reg_key(device.adapter_mac)
        )

    def devices_both_synced(self):
        """
        !uses cached

        Returns:
            list<BluetoothDevice>: which have the same pairing_key for Linux and Windows
        """

        index = self._index_devices()

        common_devices_macs = [mac for mac, devices in index.items() if len(devices) == 2]
        synced_devices = [
            index[mac][0]
            for mac in common_devices_macs
            if index[mac][0].pairing_key == index[mac][1].pairing_key
        ]

        synced_devices.extend(
            linux_device
            for linux_device, windows_device in self._ble_matches()
            if self._ble_keys_synced(linux_device, windows_device)
        )
        return synced_devices

    @staticmethod
    def _ble_keys_synced(linux_device, windows_device):
        """Check the key material required to resume an encrypted BLE bond."""
        required_fields = ("ltk", "ediv", "erand")
        return all(
            field in linux_device.ble_keys
            and field in windows_device.ble_keys
            and linux_device.ble_keys[field] == windows_device.ble_keys[field]
            for field in required_fields
        )

    @staticmethod
    def _ble_mismatch_fields(linux_device, windows_device):
        fields = ("ltk", "ediv", "erand")
        return [
            field.upper()
            for field in fields
            if field not in linux_device.ble_keys
            or field not in windows_device.ble_keys
            or linux_device.ble_keys[field] != windows_device.ble_keys[field]
        ]

    def devices_needs_sync(self):
        """
        !uses cached

        Returns:
            list<BluetoothDevice>: which exist both in Linux and Windows, but have different pairing keys
        """
        index = self._index_devices()

        common_devices_macs = [mac for mac, devices in index.items() if len(devices) == 2]
        needs_sync_by_device = {}

        def add_sync_reason(device, reason):
            key = (device.adapter_mac, device.mac)
            if key in needs_sync_by_device:
                existing_device = needs_sync_by_device[key]
                existing_device.sync_reason = "{}; {}".format(existing_device.sync_reason, reason)
            else:
                device.sync_reason = reason
                needs_sync_by_device[key] = device

        for mac in common_devices_macs:
            linux_device, windows_device = index[mac]
            if linux_device.pairing_key != windows_device.pairing_key:
                add_sync_reason(linux_device, "LinkKey differs")

        for linux_device, windows_device in self._ble_matches():
            mismatch_fields = self._ble_mismatch_fields(linux_device, windows_device)
            if mismatch_fields:
                add_sync_reason(
                    linux_device,
                    "BLE fields differ: {}".format(", ".join(mismatch_fields)),
                )
        return list(needs_sync_by_device.values())

    def devices_absent_windows(self):
        """
        !uses cached

        Returns:
            list<BluetoothDevice>: which exist both in Linux and Windows, but have different pairing keys
        """

        index = self._index_devices()
        single_linux_devices = [
            devices[0]
            for mac, devices in index.items()
            if len(devices) == 1 and devices[0].is_source_linux()
        ]
        matched_ble_linux = {
            (linux_device.adapter_mac, linux_device.mac)
            for linux_device, _ in self._ble_matches()
        }
        unresolved_ble_linux = {
            (device.adapter_mac, device.mac)
            for device in self.unmatched_ble_linux
        } if self.unmatched_ble_windows else set()
        single_linux_devices = [
            device
            for device in single_linux_devices
            if (device.adapter_mac, device.mac) not in matched_ble_linux
            and (device.adapter_mac, device.mac) not in unresolved_ble_linux
        ]
        single_linux_devices.extend(
            device
            for device in get_linux_devices()
            if device.is_ble()
            and device.pairing_key is None
            and (device.adapter_mac, device.mac) not in matched_ble_linux
            and (device.adapter_mac, device.mac) not in unresolved_ble_linux
        )
        return single_linux_devices

    def devices_ble_mapping_ambiguous(self):
        """Return BlueZ BLE devices with Windows records awaiting user mapping."""
        self._ble_matches()
        return list(self.unmatched_ble_linux) if self.unmatched_ble_windows else []

    def _param_get_macs_list(self, device_or_mac_or_list):
        """Align plural argument to list of devices MACs

        Args:
            device_or_mac_or_list (str|BluetoothDevice|list<str>|list<BluetoothDevice>)

        Returns:
            list<str>: list of devices MACs like ["B6:C2:D3:E5:F2:0D", ...]
        """
        # handling: type|list<type> pluralism
        target_items_dirty = device_or_mac_or_list
        if not isinstance(target_items_dirty, list):
            target_items_dirty = [target_items_dirty]

        # handling: list<str>|list<BluetoothDevice> pluralism
        target_items_macs = []
        for item in target_items_dirty:
            if isinstance(item, BluetoothDevice):
                target_items_macs.append(item.mac)
            else:
                target_items_macs.append(item)

        return target_items_macs

    def _update_windows_registry(self, devices):
        """Performs Windows registry import for given devices

        !updates Windows Hive file

        Args:
            devices (list<BluetoothDevice>): list of BluetoothDevice for import
        """
        for_import = {}
        for device in devices:
            section_key = self._get_reg_adapter_section_key(device)
            device_key = f'"{mac_to_reg_key(device.mac)}"'
            pairing_key = hex_string_to_reg_value(device.pairing_key)
            for_import[section_key] = {device_key: pairing_key}

        self.windows_registry.import_dict(for_import)

    def push(self, device_or_mac_or_list, dry_run=False):
        """Synchronize classic pairing keys to Windows and BLE keys to BlueZ.

        !updates Windows Hive file

        Args:
            device_or_mac_or_list (str|BluetoothDevice|list<str>|list<BluetoothDevice>)

        Raises:
            DeviceNotFoundError
        """
        target_items_macs = self._param_get_macs_list(device_or_mac_or_list)

        with self.no_cache():
            index = self._index_devices()
            ble_matches = self._ble_matches()
            ble_by_linux_mac = {}
            for linux_device, windows_device in ble_matches:
                ble_by_linux_mac.setdefault(linux_device.mac, []).append(
                    (linux_device, windows_device)
                )

            needs_sync_macs = [device.mac for device in self.devices_needs_sync()]
            absent_in_needs_sync = set(target_items_macs) - set(needs_sync_macs)
            if len(absent_in_needs_sync) > 0:
                macs_msg = ", ".join(list(absent_in_needs_sync))
                raise DeviceNotFoundError(f"Can't push {macs_msg}! Not found or already in sync!")

            devices_for_update = []
            for device_mac in target_items_macs:
                for linux_device, windows_device in ble_by_linux_mac.get(device_mac, []):
                    if not self._ble_mismatch_fields(linux_device, windows_device):
                        continue
                    if windows_device.mac != linux_device.mac:
                        print(
                            "WARNING: BlueZ address {} differs from Windows address {}.".format(
                                linux_device.mac, windows_device.mac
                            ),
                            file=sys.stderr,
                        )
                    synchronize_bluez_device(
                        linux_device.adapter_mac,
                        linux_device.mac,
                        windows_device.mac,
                        windows_device.ble_keys,
                        dry_run=dry_run,
                    )

                device_pair = index.get(device_mac)
                if device_pair is None:
                    if ble_by_linux_mac.get(device_mac):
                        continue
                    raise DeviceNotFoundError(f"Can't push {device_mac}! Not found!")

                if len(device_pair) != 2:
                    if ble_by_linux_mac.get(device_mac):
                        continue
                    raise DeviceNotFoundError(f"Can't push {device_mac}! Not found!")

                device_linux, device_windows = device_pair

                if not device_linux.is_source_linux():
                    raise DeviceNotFoundError(f"Can't push {device_mac}! Not found on Linux!")

                if device_windows is None:
                    raise DeviceNotFoundError(f"Can't push {device_mac}! Not found on Windows!")

                if device_linux.pairing_key != device_windows.pairing_key:
                    device_windows.pairing_key = device_linux.pairing_key
                    devices_for_update.append(device_windows)

            if dry_run is not True and devices_for_update:
                self._update_windows_registry(devices_for_update)
            elif dry_run is True and devices_for_update:
                print(
                    f"> DRY RUN: push devices {', '.join([device.mac for device in devices_for_update])}"
                )
