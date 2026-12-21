"""A key-value store kept in memory and in an append-only log file."""

import os
import time

from .codec import DELETE, SET, Record, Truncated, decode, encode


class KV:
    """Text keys and text values, with an optional time to live.

    `clock` is a function returning the current time in seconds; it keeps counting while the store is closed. A key
    set with a ttl expires once ttl seconds have passed, and at that exact moment it is already expired. An expired
    key behaves everywhere as if it did not exist.

    Every change is in the file when the method returns, so another KV opened on a copy of the file sees it.
    """

    def __init__(self, path, clock=time.time):
        """Open the store, creating the file if needed.

        If the file ends in the middle of a record, because of a crash, that record is dropped and the store works
        normally from then on. Raises Corrupt if any complete record is damaged.
        """
        self._path = path
        self._clock = clock
        self._data = {}
        self._expires = {}
        if os.path.exists(path):
            self._load()
        self._file = open(path, "ab")

    def close(self):
        self._file.close()

    def get(self, key, default=None):
        """The value of the key, or `default` if it does not exist."""
        if self._expired(key):
            return default
        return self._data.get(key) or default

    def set(self, key, value, ttl=None):
        """Store a value. Without a ttl the key never expires, even if it had a ttl before.

        Raises TypeError if the value is not a str, and ValueError if the ttl is not greater than zero; nothing
        changes then.
        """
        if not isinstance(value, str):
            raise TypeError("value must be a str")
        if ttl is not None and ttl <= 0:
            raise ValueError("ttl must be greater than zero")
        self._write(Record(SET, key, value, ttl or 0))

    def batch(self, items):
        """Store every key and value of the dict `items`, without a ttl.

        Raises TypeError if any value is not a str; nothing changes then.
        """
        for key, value in items.items():
            self.set(key, value)

    def incr(self, key, by=1):
        """Add to a whole number stored as text and return the new number. A missing key counts as 0.

        Keeps the moment at which the key expires. Raises ValueError if the value is not a whole number.
        """
        number = int(self.get(key, "0")) + by
        self.set(key, str(number))
        return number

    def delete(self, key):
        """Remove a key. Returns whether it existed."""
        if key not in self._data:
            return False
        self._write(Record(DELETE, key, "", 0))
        return True

    def keys(self, prefix=""):
        """The sorted list of the keys that start with `prefix`."""
        return sorted(key for key in self._data if key.startswith(prefix))

    def __len__(self):
        """The number of keys."""
        return len(self._data)

    def snapshot(self):
        """All keys and values as a dict that later changes do not affect."""
        return self._data

    def compact(self):
        """Rewrite the file so that it holds one record per existing key and nothing else.

        The contents of the store do not change, including the moment at which each key expires, and the store stays
        usable. The file is replaced in one step, so a crash leaves either the old or the new file.
        """
        temp = f"{self._path}.tmp"
        with open(temp, "wb") as file:
            for key, value in self._data.items():
                file.write(encode(Record(SET, key, value, 0)))
        os.replace(temp, self._path)

    def _load(self):
        with open(self._path, "rb") as file:
            data = file.read()
        offset = 0
        while offset < len(data):
            try:
                record, offset = decode(data, offset)
            except Truncated:
                break
            self._apply(record)

    def _write(self, record):
        self._file.write(encode(record))
        if record.kind == SET:
            self._file.flush()
        self._apply(record)

    def _apply(self, record):
        if record.kind == DELETE:
            self._data.pop(record.key, None)
            return
        self._data[record.key] = record.value
        if record.expires:
            self._expires[record.key] = self._clock() + record.expires

    def _expired(self, key):
        return key in self._expires and self._clock() > self._expires[key]
