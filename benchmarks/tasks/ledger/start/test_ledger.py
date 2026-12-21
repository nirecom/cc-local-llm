from datetime import datetime, timezone

from ledger import Store, monthly_totals, split

T = datetime(2025, 3, 10, tzinfo=timezone.utc)


def test_split():
    assert split(100, [1, 1]) == [50, 50]


def test_balance_and_report():
    s = Store()
    s.open_account("a")
    s.add("a", 500, T)
    s.add("a", -200, T)
    assert s.balance("a") == 300
    assert monthly_totals(s, "a") == {"2025-03": 300}


if __name__ == "__main__":
    test_split()
    test_balance_and_report()
    print("ok")
