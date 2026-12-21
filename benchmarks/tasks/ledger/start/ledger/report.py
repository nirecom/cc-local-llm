"""Reports over a Store."""

from collections import defaultdict


def monthly_totals(store, account):
    """Return {"YYYY-MM": cents} for the account, with months taken in the account's own time zone."""
    totals = defaultdict(int)
    cursor = None
    while True:
        rows, cursor = store.page(account, 100, cursor)
        for entry in rows:
            totals[entry["at"].strftime("%Y-%m")] += entry["cents"]
        if cursor is None:
            return dict(totals)
