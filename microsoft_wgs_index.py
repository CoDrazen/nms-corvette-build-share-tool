"""Strict WGS index inspection for Microsoft-save staging."""

import struct
import uuid


class IndexFormatError(ValueError):
    pass


def parse_index(data):
    pos = 0

    def take(size):
        nonlocal pos
        if size < 0 or pos + size > len(data):
            raise IndexFormatError("Truncated WGS index")
        part = data[pos:pos + size]
        pos += size
        return part

    def number(fmt):
        return struct.unpack(fmt, take(struct.calcsize(fmt)))[0]

    def wide():
        count = number("<I")
        if count > 65536:
            raise IndexFormatError("Invalid WGS string length")
        try:
            return take(count * 2).decode("utf-16le")
        except UnicodeDecodeError as exc:
            raise IndexFormatError("Invalid WGS string") from exc

    version = number("<I")
    count = number("<I")
    if version != 14 or count > 1024:
        raise IndexFormatError("Unsupported WGS index")
    reserved = number("<I")
    app = wide()
    timestamp = number("<q")
    flags = number("<I")
    root = wide()
    footer = take(8)
    entries = {}
    for _ in range(count):
        start = pos
        name = wide()
        name2 = wide()
        etag = wide()
        number_id = number("<B")
        state = number("<I")
        directory = uuid.UUID(bytes_le=take(16)).hex.upper()
        modified = number("<q")
        entry_reserved = number("<q")
        size = number("<q")
        if not name or name in entries or size < 0:
            raise IndexFormatError("Invalid or duplicate WGS entry")
        entries[name] = {"span": (start, pos), "name2": name2, "etag": etag,
                         "number": number_id, "state": state, "directory": directory,
                         "modified": modified, "reserved": entry_reserved, "size": size}
    if pos != len(data):
        raise IndexFormatError("Unexpected trailing WGS index data")
    return {"version": version, "reserved": reserved, "app": app, "timestamp": timestamp,
            "flags": flags, "root": root, "footer": footer, "entries": entries}


def preserve_unedited_entries(before, after, edited):
    """Keep libNOM's generated changes for edited entries only."""
    old, new = parse_index(before), parse_index(after)
    if any(old[k] != new[k] for k in ("version", "reserved", "app", "root", "footer")):
        raise IndexFormatError("WGS index identity changed")
    if set(old["entries"]) != set(new["entries"]) or not set(edited) <= set(old["entries"]):
        raise IndexFormatError("WGS index entries changed unexpectedly")
    if new["timestamp"] < old["timestamp"]:
        raise IndexFormatError("WGS index timestamp moved backwards")
    result = bytearray(after)
    for name in old["entries"]:
        previous, current = old["entries"][name], new["entries"][name]
        if name in edited:
            if any(previous[k] != current[k] for k in ("name2", "etag", "directory", "reserved")):
                raise IndexFormatError("Edited WGS container identity changed")
            if not previous["etag"] or previous["state"] != 1 or current["state"] != 2:
                raise IndexFormatError("Expected synced entries marked modified")
        else:
            old_start, old_end = previous["span"]
            new_start, new_end = current["span"]
            if old_end - old_start != new_end - new_start:
                raise IndexFormatError("Unedited WGS entry length changed")
            result[new_start:new_end] = before[old_start:old_end]
    if old["flags"] != 3 or new["flags"] != 2:
        raise IndexFormatError("Expected a synced index marked locally modified")
    return bytes(result)
