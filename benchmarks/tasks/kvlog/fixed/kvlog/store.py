import math
import os
import time

from .codec import DELETE, SET, Record, Truncated, decode, encode


class KV:
    def __init__(self, path, clock=time.time):
        self._path = path
        self._clock = clock
        self._data = {}
        if os.path.exists(path):
            self._load()
        self._file = open(path, "ab")

    def close(self):
        self._file.close()

    def _live(self):
        now = self._clock()
        return {key: item for key, item in self._data.items() if now < item[1]}

    def get(self, key, default=None):
        value, expires = self._data.get(key, (None, -math.inf))
        return value if self._clock() < expires else default

    def set(self, key, value, ttl=None):
        if not isinstance(value, str):
            raise TypeError("value must be a str")
        if ttl is not None and ttl <= 0:
            raise ValueError("ttl must be greater than zero")
        self._write(Record(SET, key, value, math.inf if ttl is None else self._clock() + ttl))

    def batch(self, items):
        if not all(isinstance(value, str) for value in items.values()):
            raise TypeError("value must be a str")
        for key, value in items.items():
            self.set(key, value)

    def incr(self, key, by=1):
        value, expires = self._live().get(key, ("0", math.inf))
        number = int(value) + by
        self._write(Record(SET, key, str(number), expires))
        return number

    def delete(self, key):
        if key not in self._live():
            return False
        self._write(Record(DELETE, key, "", 0))
        return True

    def keys(self, prefix=""):
        return sorted(key for key in self._live() if key.startswith(prefix))

    def __len__(self):
        return len(self._live())

    def snapshot(self):
        return {key: value for key, (value, _) in self._live().items()}

    def compact(self):
        temp = f"{self._path}.tmp"
        with open(temp, "wb") as file:
            for key, (value, expires) in self._live().items():
                file.write(encode(Record(SET, key, value, expires)))
            file.flush()
            os.fsync(file.fileno())
        self._file.close()
        os.replace(temp, self._path)
        self._file = open(self._path, "ab")

    def _load(self):
        with open(self._path, "rb") as file:
            data = file.read()
        offset = 0
        while offset < len(data):
            try:
                record, offset = decode(data, offset)
            except Truncated:
                os.truncate(self._path, offset)
                break
            self._apply(record)

    def _write(self, record):
        self._file.write(encode(record))
        self._file.flush()
        self._apply(record)

    def _apply(self, record):
        if record.kind == DELETE:
            self._data.pop(record.key, None)
        else:
            self._data[record.key] = (record.value, record.expires)
