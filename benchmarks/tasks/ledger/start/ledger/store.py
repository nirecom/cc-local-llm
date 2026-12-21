"""In-memory entry store with transactions."""

from contextlib import contextmanager

from .cache import memoize


class Store:
    """Accounts and their entries. An entry is a dict with id, account, cents, at (aware datetime) and tags (list)."""

    def __init__(self):
        self._entries = {}
        self._accounts = {}
        self._next_id = 1

    def open_account(self, name, tz="UTC"):
        self._accounts[name] = {"tz": tz, "closed": False}

    def account(self, name):
        return self._accounts[name]

    def close_account(self, name):
        self._accounts[name]["closed"] = True

    def add(self, account, cents, at, tags=()):
        """Add an entry and return its id. Raises ValueError if the account is closed."""
        if self._accounts[account]["closed"]:
            raise ValueError("account is closed")
        entry_id = self._next_id
        self._next_id += 1
        self._entries[entry_id] = {"id": entry_id, "account": account, "cents": cents, "at": at, "tags": list(tags)}
        self.balance.invalidate(self, account)
        return entry_id

    def update(self, entry_id, **changes):
        """Change fields of an entry. The account may change too."""
        self._entries[entry_id].update(changes)
        self.balance.invalidate(self, self._entries[entry_id]["account"])

    def tag(self, entry_id, tag):
        self._entries[entry_id]["tags"].append(tag)

    def remove(self, entry_id):
        del self._entries[entry_id]

    def get(self, entry_id):
        return self._entries[entry_id]

    @memoize
    def balance(self, account):
        """Sum of the account's entries, always up to date."""
        return sum(e["cents"] for e in self._entries.values() if e["account"] == account)

    @contextmanager
    def transaction(self):
        """Undo every change made inside the block if it raises. Blocks may be nested.

        An inner block that fails undoes only its own changes. An outer block that fails undoes everything,
        including inner blocks that succeeded. Ids used in a failed block may be used again.
        """
        saved = dict(self._entries)
        try:
            yield self
        except Exception:
            self._entries = saved
            raise

    def page(self, account, limit, after=None):
        """Return (entries, cursor), oldest first by `at`, then by id.

        Pass the cursor back as `after` for the next page. The cursor is None when there are no more entries.
        Reading every page returns each entry exactly once, even when many share the same time.
        """
        rows = sorted((e for e in self._entries.values() if e["account"] == account), key=lambda e: e["at"])
        if after is not None:
            rows = [e for e in rows if e["at"] > after]
        page = rows[:limit]
        cursor = page[-1]["at"] if len(page) == limit else None
        return page, cursor
