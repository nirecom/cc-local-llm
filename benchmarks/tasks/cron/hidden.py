from datetime import datetime as D
from time import time
from cron import next_run as n

def bad(e):
    try: n(e, D(2025, 1, 1))
    except ValueError: return True
    return False

def test_strict(): assert n("0 0 * * *", D(2025, 1, 1)) == D(2025, 1, 2)
def test_seconds(): assert n("* * * * *", D(2025, 1, 1, 0, 0, 30, 5)) == D(2025, 1, 1, 0, 1)
def test_step(): assert n("*/15 * * * *", D(2025, 1, 1, 0, 46)) == D(2025, 1, 1, 1, 0)
def test_n_step(): assert n("5/20 * * * *", D(2025, 1, 1, 0, 26)) == D(2025, 1, 1, 0, 45)
def test_range_step(): assert n("0 9-17/4 * * *", D(2025, 1, 1, 13, 0)) == D(2025, 1, 1, 17, 0)
def test_list(): assert n("10,5 0 * * *", D(2025, 1, 1)) == D(2025, 1, 1, 0, 5)
def test_names(): assert n("0 0 * feb-MAR Mon", D(2025, 1, 1)) == D(2025, 2, 3)
def test_sunday_7(): assert n("0 0 * * 7", D(2025, 1, 1)) == D(2025, 1, 5)
def test_sunday_0(): assert n("0 0 * * 0", D(2025, 1, 1)) == D(2025, 1, 5)
def test_range_to_7(): assert [n("0 0 * * 5-7", D(2025, 1, d)).day for d in (1, 3, 4, 5)] == [3, 4, 5, 10]
def test_or_rule(): assert n("0 0 13 * FRI", D(2025, 1, 1)) == D(2025, 1, 3) and n("0 0 13 * FRI", D(2025, 1, 10)) == D(2025, 1, 13)
def test_dom_only(): assert n("0 0 13 * *", D(2025, 1, 1)) == D(2025, 1, 13)
def test_star_step_is_and(): assert n("0 0 */2 * MON", D(2025, 1, 1)) == D(2025, 1, 13)
def test_dow_star_step_and(): assert n("0 0 6 * */2", D(2025, 1, 1)) == D(2025, 2, 6)
def test_day_31(): assert n("0 0 31 * *", D(2025, 1, 31)) == D(2025, 3, 31)
def test_leap(): assert n("0 0 29 2 *", D(2025, 1, 1)) == D(2028, 2, 29)
def test_leap_century(): assert n("0 0 29 2 *", D(2096, 3, 1)) == D(2104, 2, 29)
def test_never():
    t = time(); assert n("0 0 30 2 *", D(2025, 1, 1)) is None and time() - t < 1
def test_never_31(): assert n("0 0 31 4,6 *", D(2025, 1, 1)) is None
def test_never_dom_but_dow(): assert n("0 0 30 2 MON", D(2025, 1, 1)) == D(2025, 2, 3)
def test_rare_leap_weekday(): assert n("0 0 29 2 */7", D(2025, 1, 1)) == D(2032, 2, 29)
def test_year_end(): assert n("59 23 31 12 *", D(2025, 12, 31, 23, 59)) == D(2026, 12, 31, 23, 59)
def test_macros(): assert n("@weekly", D(2025, 1, 1)) == D(2025, 1, 5) and n("@yearly", D(2025, 1, 1)) == D(2026, 1, 1)
def test_bad_count(): assert bad("* * * *") and bad("* * * * * *") and bad("")
def test_bad_range(): assert bad("60 * * * *") and bad("* 24 * * *") and bad("* * 0 * *") and bad("* * * 13 *") and bad("* * * * 8")
def test_bad_reversed(): assert bad("5-1 * * * *")
def test_bad_step(): assert bad("*/0 * * * *") and bad("*/x * * * *")
def test_bad_list(): assert bad("1,,2 * * * *") and bad(", * * * *")
def test_bad_name(): assert bad("* * * foo *") and bad("jan * * * *") and bad("@never")
def test_bad_negative(): assert bad("-1 * * * *")
