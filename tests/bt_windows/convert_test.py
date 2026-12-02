import pytest
from bt_dualboot.bt_windows.convert import *


def test_hex_string_to_pairs__raise_odd():
    """
    Odd count of chars can't split to pairs
    """

    with pytest.raises(RuntimeError) as err:
        hex_string_to_pairs("ABC")
    assert "wrong hex string" in str(err.value)


def test_hex_string_to_pairs__blank():
    assert hex_string_to_pairs("") == []


def test_hex_string_to_pairs__single():
    assert hex_string_to_pairs("AB") == ["AB"]


def test_hex_string_to_pairs__multiple():
    assert hex_string_to_pairs("ABCDEF") == ["AB", "CD", "EF"]


def test_mac_from_reg_key__raise_odd():
    """
    Odd count of chars is wrong MAC
    """
    with pytest.raises(RuntimeError) as err:
        mac_from_reg_key("d51ffa421c4c0")
    assert "wrong hex string" in str(err.value)


def test_mac_from_reg_key__success_unquoted():
    assert mac_from_reg_key("d51ffa421c4c") == "D5:1F:FA:42:1C:4C"


def test_mac_from_reg_key__success_quoted():
    assert mac_from_reg_key('"d51ffa421c4c"') == "D5:1F:FA:42:1C:4C"


def test_mac_to_reg_key():
    assert mac_to_reg_key("D5:1F:FA:42:1C:4C") == "d51ffa421c4c"


def test_hex_string_from_reg():
    hex_string_reg = "hex:a6,1b,7f,1b,d9,a3,5f,3c,f7,e6,75,ef,21,61,a8,36"
    expected = "A61B7F1BD9A35F3CF7E675EF2161A836"
    assert hex_string_from_reg(hex_string_reg) == expected


def test_hex_string_to_reg_value():
    hex_string = "A61B7F1BD9A35F3CF7E675EF2161A836"
    expected = "hex:a6,1b,7f,1b,d9,a3,5f,3c,f7,e6,75,ef,21,61,a8,36"
    assert hex_string_to_reg_value(hex_string) == expected


def test_registry_hex_key_validates_length_and_whitespace():
    assert registry_hex_key("hex:01,02,03,04,05,06,07,08,09,0a,0b,0c,0d,0e,0f,10") == (
        "0102030405060708090A0B0C0D0E0F10"
    )
    with pytest.raises(ValueError):
        registry_hex_key("hex:01, 02")


def test_registry_integer_decodes_dword_and_qword_as_numeric_hex():
    assert registry_integer("dword:00001234", 32) == 0x1234
    assert registry_integer("dword:00004669", 32) == 18025
    assert registry_integer("qword:0102030405060708", 64) == 0x0102030405060708


def test_registry_integer_decodes_binary_values_as_little_endian_without_truncating():
    expected = int.from_bytes(bytes.fromhex("0102030405060708"), byteorder="little")
    assert registry_integer("hex(b):01,02,03,04,05,06,07,08", 64) == expected


def test_registry_address_decodes_little_endian_address():
    assert registry_address("qword:0000C0C7F46242F2") == "C0:C7:F4:62:42:F2"
