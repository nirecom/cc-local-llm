import gc, random
from fractions import Fraction
from datetime import datetime, timedelta, timezone
from ledger import Store, monthly_totals, split
T = datetime(2025, 3, 10, tzinfo=timezone.utc)

def mk(*names):
    s = Store()
    for x in names or ("a",): s.open_account(x)
    return s
def fail(s, fn):
    try:
        with s.transaction():
            fn(); raise RuntimeError("x")
    except RuntimeError: pass
def walk(s, limit, acct="a"):
    out, cur = [], None
    for _ in range(1000):
        rows, cur = s.page(acct, limit, cur); out += [e["id"] for e in rows]
        if cur is None: return out
    raise AssertionError("never ends")

def test_split_sum():
    r = random.Random(1)
    for _ in range(500):
        c, w = r.randrange(-10**6, 10**6), [r.randrange(0, 9) for _ in range(r.randrange(1, 9))]
        if not sum(w): continue
        p = split(c, w); assert sum(p) == c and all(abs(x - Fraction(c * y, sum(w))) < 1 for x, y in zip(p, w))
        assert split(-c, w) == [-x for x in p]
def test_split_ties(): assert split(100, [1, 1, 1]) == [34, 33, 33] and split(1, [1, 1]) == [1, 0] and split(-1, [1, 1]) == [-1, 0]
def test_split_remainder(): assert split(10, [1, 5, 1]) == [2, 7, 1] or split(10, [1, 5, 1]) == [1, 7, 2]
def test_split_remainder_exact(): assert split(5, [3, 3, 4]) == [2, 1, 2]
def test_split_huge(): assert sum(split(10**20 + 1, [1, 2, 4])) == 10**20 + 1
def test_split_zero_weight(): assert split(101, [0, 1, 1]) == [0, 51, 50]
def test_split_negative_weight():
    try: split(10, [3, -1])
    except ValueError: return
    raise AssertionError
def test_rollback_update():
    s = mk(); i = s.add("a", 5, T); fail(s, lambda: s.update(i, cents=9)); assert s.get(i)["cents"] == 5
def test_rollback_tag():
    s = mk(); i = s.add("a", 5, T, ["x"]); fail(s, lambda: s.tag(i, "y")); assert s.get(i)["tags"] == ["x"]
def test_rollback_account():
    s = mk(); fail(s, lambda: s.close_account("a")); s.add("a", 1, T)
def test_rollback_open():
    s = mk(); fail(s, lambda: s.open_account("b"))
    try: s.account("b")
    except KeyError: return
    raise AssertionError
def test_rollback_balance():
    s = mk(); s.add("a", 5, T); s.balance("a"); fail(s, lambda: (s.add("a", 7, T), s.balance("a"))); assert s.balance("a") == 5
def test_rollback_base_exception():
    s = mk()
    try:
        with s.transaction():
            s.add("a", 1, T); raise KeyboardInterrupt
    except KeyboardInterrupt: pass
    assert s.balance("a") == 0
def test_nested_inner_fails():
    s = mk()
    with s.transaction():
        i = s.add("a", 1, T); fail(s, lambda: s.update(i, cents=50)); assert s.balance("a") == 1
    assert s.balance("a") == 1
def test_nested_outer_fails():
    s = mk(); i = s.add("a", 1, T)
    def body():
        with s.transaction(): s.tag(i, "z"); s.update(i, cents=2)
    fail(s, body); assert s.get(i)["tags"] == [] and s.balance("a") == 1
def test_page_ties():
    s = mk(); ids = [s.add("a", 1, T) for _ in range(25)]
    for n in (1, 3, 5, 25, 40): assert walk(s, n) == ids
def test_page_order():
    s = mk(); a = s.add("a", 1, T + timedelta(1)); b = s.add("a", 1, T); c = s.add("a", 1, T); assert walk(s, 2) == [b, c, a]
def test_page_exact_end():
    s = mk(); [s.add("a", 1, T) for _ in range(4)]; _, c = s.page("a", 2); _, c = s.page("a", 2, c); assert c is None
def test_page_order_after_update():
    s = mk(); a = s.add("a", 1, T); b = s.add("a", 1, T + timedelta(1)); s.update(a, at=T + timedelta(1)); assert walk(s, 1) == [a, b]
def test_report_many():
    s = mk(); [s.add("a", 1, T) for _ in range(250)]; assert monthly_totals(s, "a") == {"2025-03": 250}
def test_report_tz():
    s = Store(); s.open_account("t", "Asia/Tokyo"); s.open_account("n", "America/New_York")
    at = datetime(2025, 3, 31, 20, tzinfo=timezone.utc); s.add("t", 1, at); s.add("n", 1, at + timedelta(hours=6))
    assert monthly_totals(s, "t") == {"2025-04": 1} and monthly_totals(s, "n") == {"2025-03": 1}
def test_report_entry_offset():
    s = mk(); s.add("a", 1, datetime(2025, 4, 1, 3, tzinfo=timezone(timedelta(hours=9)))); assert monthly_totals(s, "a") == {"2025-03": 1}
def test_balance_remove():
    s = mk(); i = s.add("a", 5, T); s.balance("a"); s.remove(i); assert s.balance("a") == 0
def test_balance_move():
    s = mk("a", "b"); i = s.add("a", 5, T); s.balance("a"); s.balance("b"); s.update(i, account="b"); assert (s.balance("a"), s.balance("b")) == (0, 5)
def test_balance_new_store():
    for k in range(200):
        s = mk(); assert s.balance("a") == 0, k
        s.add("a", 1, T); assert s.balance("a") == 1; del s; gc.collect()
