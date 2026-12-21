"""Binary records of the log file. Keys and values are stored as UTF-8."""

import struct
import zlib
from typing import NamedTuple

HEADER = struct.Struct(">IBdII")  # checksum, kind, expiry, key length, value length
SET, DELETE = 1, 2


class Corrupt(Exception):
    """A complete record does not match its checksum."""


class Truncated(Exception):
    """The data ends in the middle of a record."""


class Record(NamedTuple):
    kind: int
    key: str
    value: str
    expires: float  # 0 means never


def encode(record: Record) -> bytes:
    """Return the record as bytes. The checksum covers the whole record."""
    value = record.value.encode()
    head = HEADER.pack(zlib.crc32(value), record.kind, record.expires, len(record.key), len(value))
    return head + record.key.encode() + value


def decode(data: bytes, offset: int) -> tuple[Record, int]:
    """Return the record at `offset` and the offset of the next one. Raises Corrupt or Truncated."""
    if len(data) - offset < HEADER.size:
        raise Truncated
    crc, kind, expires, key_len, value_len = HEADER.unpack_from(data, offset)
    start = offset + HEADER.size
    end = start + key_len + value_len
    if end > len(data):
        raise Truncated
    key, value = data[start : start + key_len], data[start + key_len : end]
    if zlib.crc32(value) != crc:
        raise Corrupt(f"bad checksum at offset {offset}")
    return Record(kind, key.decode(), value.decode(), expires), end
