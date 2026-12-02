import re


def hex_string_to_pairs(hex_string):
    """Convert hex string to pairs array
    Args:
        hex_string (str): kind of 'D51FFA421C4C'

    Returns:
        list: kind of [D5, 1F, FA, 42, 1C, 4C]
    """
    buf = hex_string
    buf_len = len(buf)

    if buf_len % 2 != 0:
        raise RuntimeError(f"wrong hex string={hex_string}")

    pairs_count = int(buf_len / 2)

    pairs = []
    for i in range(pairs_count):
        start = i * 2
        end = start + 2
        pairs.append(buf[start:end])

    return pairs


def is_mac_reg_key(value):
    """Check is value is valid MAC reg key
    Args:
        value (str): kind of 'd51ffa421c4c' or '"d51ffa421c4c"' or 'MasterIRK' or '"MasterIRK"'

    Returns:
        str: kind of 'D5:1F:FA:42:1C:4C'
    """

    return re.match("^[a-f0-9]{12}$", _unquote(value)) is not None


def mac_from_reg_key(mac_key):
    """Convert device MAC from Windows registry key format to regular
    Args:
        mac_key (str): kind of 'd51ffa421c4c' or '"d51ffa421c4c"'

    Returns:
        str: kind of 'D5:1F:FA:42:1C:4C'
    """

    return ":".join(hex_string_to_pairs(_unquote(mac_key).upper()))


def mac_to_reg_key(mac):
    """Convert device MAC to Windows registry key format
    Args:
        mac (str): kind of 'D5:1F:FA:42:1C:4C'

    Returns:
        str: kind of 'd51ffa421c4c'
    """

    return "".join(mac.split(":")).lower()


def hex_string_from_reg(hex_string_reg):
    """Convert hex string from Windows registry format
    Args:
        hex_string_reg (str): kind of 'hex:a6,1b,7f,1b,d9,a3,5f,3c,f7,e6,75,ef,21,61,a8,36'

    Returns:
        str: kind of 'A61B7F1BD9A35F3CF7E675EF2161A836'
    """

    if ":" not in hex_string_reg:
        raise ValueError(f"invalid registry hex value: {hex_string_reg}")
    kind, value = hex_string_reg.split(":", 1)
    if kind.lower() not in ("hex", "hex(b)"):
        raise ValueError(f"expected registry hex value, got {kind}")
    value = value.replace(",", "").replace(" ", "")
    if len(value) % 2 or re.fullmatch(r"[0-9a-fA-F]*", value) is None:
        raise ValueError(f"invalid registry hex value: {hex_string_reg}")
    return value.upper()


def registry_hex_key(value, length=16):
    """Convert a REG_BINARY value to a validated, uppercase key."""
    result = hex_string_from_reg(value)
    if len(result) != length * 2:
        raise ValueError(f"expected {length} bytes, got {len(result) // 2}")
    return result


def registry_integer(value, bits):
    """Decode registry integers; REG_BINARY byte arrays use little-endian order."""
    if ":" not in value:
        raise ValueError(f"invalid registry integer: {value}")
    kind, raw = value.split(":", 1)
    expected_kind = "dword" if bits == 32 else "qword"
    if kind.lower() == expected_kind:
        if re.fullmatch(r"[0-9a-fA-F]{%d}" % (bits // 4), raw) is None:
            raise ValueError(f"expected {expected_kind} with {bits // 4} hex digits")
        return int(raw, 16)
    elif kind.lower() == "hex(b)":
        if re.fullmatch(r"[0-9a-fA-F]{2}(?:,[0-9a-fA-F]{2}){%d}" % (bits // 8 - 1), raw) is None:
            raise ValueError(f"expected hex(b) with {bits // 8} bytes")
        raw_bytes = bytes.fromhex(raw.replace(",", ""))
    else:
        raise ValueError(f"expected {expected_kind} or hex(b) with {bits // 8} bytes")
    return int.from_bytes(raw_bytes, byteorder="little")


def registry_address(value):
    """Decode Windows' REG_QWORD Bluetooth Address to a colon-separated MAC."""
    if ":" not in value:
        raise ValueError(f"invalid registry address: {value}")
    kind, raw = value.split(":", 1)
    if kind.lower() == "qword" and re.fullmatch(r"[0-9a-fA-F]{16}", raw):
        octets = int(raw, 16).to_bytes(8, byteorder="little")
    elif kind.lower() in ("hex", "hex(b)"):
        raw = raw.replace(",", "").replace(" ", "")
        if re.fullmatch(r"[0-9a-fA-F]{12,16}", raw) is None or len(raw) % 2:
            raise ValueError(f"invalid registry address: {value}")
        octets = bytes.fromhex(raw)
    else:
        raise ValueError(f"invalid registry address: {value}")
    return ":".join("%02X" % byte for byte in reversed(octets[:6]))


def hex_string_to_reg_value(hex_string):
    """Convert hex string to Windows registry value
    Args:
        hex_string_reg (str): kind of 'A61B7F1BD9A35F3CF7E675EF2161A836'

    Returns:
        str: kind of 'hex:a6,1b,7f,1b,d9,a3,5f,3c,f7,e6,75,ef,21,61,a8,36'
    """

    value = ",".join(hex_string_to_pairs(hex_string.lower()))
    return f"hex:{value}"


def _unquote(value):
    """unquote value is quoted
    Args:
        value (str): kind of 'd51ffa421c4c' or '"d51ffa421c4c"'

    Returns:
        str: kind of 'd51ffa421c4c'
    """
    if value[0] == '"' and value[-1] == '"':
        return value[1:-1]

    return value
