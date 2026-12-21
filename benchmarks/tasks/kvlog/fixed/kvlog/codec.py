import struct
import zlib
from typing import NamedTuple

CRC = struct.Struct(">I")
HEADER = struct.Struct(">BdII")
SET, DELETE = 1, 2


class Corrupt(Exception):
    pass


class Truncated(Exception):
    pass


class Record(NamedTuple):
    kind: int
    key: str
    value: str
    expires: float


def encode(record):
    key, value = record.key.encode(), record.value.encode()
    body = HEADER.pack(record.kind, record.expires, len(key), len(value)) + key + value
    return CRC.pack(zlib.crc32(body)) + body


def decode(data, offset):
    body = offset + CRC.size
    start = body + HEADER.size
    if start > len(data):
        raise Truncated
    kind, expires, key_len, value_len = HEADER.unpack_from(data, body)
    end = start + key_len + value_len
    if end > len(data):
        raise Truncated
    if zlib.crc32(data[body:end]) != CRC.unpack_from(data, offset)[0]:
        raise Corrupt(offset)
    return Record(kind, data[start : start + key_len].decode(), data[start + key_len : end].decode(), expires), end
