import uuid

SERIAL_PATH = "/sys/firmware/devicetree/base/serial-number"
CPUINFO_PATH = "/proc/cpuinfo"
# The server rejects a longer ID.
MAX_ID_LENGTH = 128


def get_strip_id(channel: int, override: str | None = None) -> str:
    if override not in (None, ""):
        if not isinstance(override, str) or len(override) > MAX_ID_LENGTH:
            raise ValueError(f"websocket.strip_id must be a string of at most {MAX_ID_LENGTH} characters")
        # The server addresses a strip by its ID as one URL path segment.
        if "/" in override or override in (".", ".."):
            raise ValueError('websocket.strip_id must not contain "/" or be "." or ".."')
        return override
    serial = _devicetree_serial() or _cpuinfo_serial() or format(uuid.getnode(), "x")
    return f"{serial}-{channel}".lower()


def _devicetree_serial() -> str:
    return _read(SERIAL_PATH).strip("\x00 \n")


def _cpuinfo_serial() -> str:
    for line in _read(CPUINFO_PATH).splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "Serial":
            return value.strip()
    return ""


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="ignore") as file:
            return file.read()
    except OSError:
        return ""
