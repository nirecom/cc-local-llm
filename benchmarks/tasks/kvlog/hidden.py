# lang-check: ignore — the non-ASCII keys are test data for UTF-8 key handling.
import itertools, os, shutil, tempfile
from kvlog import KV, Corrupt

DIR = tempfile.mkdtemp()
COUNT = itertools.count()


class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


def mk():
    c, p = Clock(), os.path.join(DIR, f"db{next(COUNT)}")
    return c, p, KV(p, c)


def again(c, p, kv):
    kv.close()
    return KV(p, c)


def cut(p, n):
    with open(p, "rb") as f: data = f.read()
    with open(p, "wb") as f: f.write(data[:-n])


def flips(p, spot):
    """Change the byte just found by `spot`, and say whether opening reports it."""
    with open(p, "rb") as f: data = bytearray(f.read())
    data[spot(data)] ^= 1
    with open(p, "wb") as f: f.write(data)
    try: KV(p, Clock())
    except Corrupt: return True
    return False


def raises(kind, fn):
    try: fn()
    except kind: return True
    return False


def test_torn_then_write():
    c, p, kv = mk(); kv.set("a", "1"); kv.set("b", "22222"); kv.close(); cut(p, 2)
    kv = KV(p, c); assert kv.keys() == ["a"]; kv.set("c", "3"); kv = again(c, p, kv); assert kv.snapshot() == {"a": "1", "c": "3"}
def test_torn_header():
    c, p, kv = mk(); kv.set("a", "1"); n = os.path.getsize(p); kv.set("b", "2"); kv.close(); cut(p, os.path.getsize(p) - n - 3)
    kv = KV(p, c); kv.set("c", "3"); kv.set("d", "4"); kv = again(c, p, kv); assert kv.keys() == ["a", "c", "d"]
def test_torn_only_record():
    c, p, kv = mk(); kv.set("a", "1"); kv.close(); cut(p, 1); kv = KV(p, c); assert len(kv) == 0
    kv.set("b", "2"); kv = again(c, p, kv); assert kv.keys() == ["b"]


def test_unicode_key():
    c, p, kv = mk(); kv.set("鍵é", "値"); kv.set("b", "2"); kv = again(c, p, kv); assert kv.snapshot() == {"鍵é": "値", "b": "2"}
def test_unicode_delete():
    c, p, kv = mk(); kv.set("ü", "x"); kv.set("z", "y"); kv.delete("ü"); kv = again(c, p, kv); assert kv.keys() == ["z"]
def test_unicode_compact():
    c, p, kv = mk(); kv.set("ключ", "1"); kv.set("b", "2"); kv.compact(); kv = again(c, p, kv); assert kv.keys() == ["b", "ключ"]


def test_damaged_value():
    c, p, kv = mk(); kv.set("alpha", "VALUE"); kv.set("b", "2"); kv.close(); assert flips(p, lambda d: d.index(b"VALUE"))
def test_damaged_key():
    c, p, kv = mk(); kv.set("alpha", "VALUE"); kv.set("b", "2"); kv.close(); assert flips(p, lambda d: d.index(b"alpha"))
def test_damaged_last_key():
    c, p, kv = mk(); kv.set("b", "2"); kv.set("alpha", "VALUE"); kv.close(); assert flips(p, lambda d: d.index(b"alpha") + 2)
def test_damaged_delete():
    c, p, kv = mk(); kv.set("a", "2"); kv.set("alpha", "VALUE"); kv.delete("alpha"); kv.close(); assert flips(p, lambda d: d.rindex(b"alpha"))


def test_expires_exactly():
    c, p, kv = mk(); kv.set("a", "1", ttl=10); c.t += 9.5; assert kv.get("a") == "1"; c.t += 0.5; assert kv.get("a") is None
def test_expires_after_reopen():
    c, p, kv = mk(); kv.set("a", "1", ttl=10); c.t += 6; kv = again(c, p, kv); assert kv.get("a") == "1"; c.t += 4; assert kv.get("a") is None
def test_expired_while_closed():
    c, p, kv = mk(); kv.set("a", "1", ttl=10); kv.close(); c.t += 60; kv = KV(p, c); assert kv.get("a") is None and kv.keys() == []
def test_set_clears_ttl():
    c, p, kv = mk(); kv.set("a", "1", ttl=10); kv.set("a", "2"); c.t += 60; assert kv.get("a") == "2"
    kv = again(c, p, kv); assert kv.get("a") == "2"
def test_delete_clears_ttl():
    c, p, kv = mk(); kv.set("a", "1", ttl=10); kv.delete("a"); kv.set("a", "2"); c.t += 60; assert kv.get("a") == "2"
def test_batch_clears_ttl():
    c, p, kv = mk(); kv.set("a", "1", ttl=10); kv.batch({"a": "2"}); c.t += 60; assert kv.get("a") == "2"
def test_shorter_ttl():
    c, p, kv = mk(); kv.set("a", "1", ttl=100); kv.set("a", "2", ttl=5); c.t += 5; assert kv.get("a") is None
    kv = again(c, p, kv); assert kv.get("a") is None
def test_compact_keeps_ttl():
    c, p, kv = mk(); kv.set("a", "1", ttl=10); c.t += 4; kv.compact(); assert kv.get("a") == "1"
    kv = again(c, p, kv); c.t += 5; assert kv.get("a") == "1"; c.t += 1; assert kv.get("a") is None
def test_compact_drops_expired():
    c, p, kv = mk(); kv.set("gone", "1", ttl=10); kv.set("b", "2"); c.t += 10; kv.compact()
    with open(p, "rb") as f: assert b"gone" not in f.read()
    kv = again(c, p, kv); assert kv.snapshot() == {"b": "2"}


def test_write_after_compact():
    c, p, kv = mk(); kv.set("a", "1"); kv.compact(); kv.set("b", "2"); kv.delete("a"); kv = again(c, p, kv); assert kv.snapshot() == {"b": "2"}
def test_compact_twice():
    c, p, kv = mk(); kv.set("a", "1"); kv.compact(); kv.set("b", "2"); kv.compact(); kv.set("c", "3"); kv = again(c, p, kv); assert kv.keys() == ["a", "b", "c"]


def test_flushed():
    c, p, kv = mk(); kv.set("a", "1"); kv.set("b", "2"); kv.delete("a"); shutil.copy(p, p + ".copy"); assert KV(p + ".copy", c).keys() == ["b"]
def test_flushed_after_compact():
    c, p, kv = mk(); kv.set("a", "1"); kv.compact(); kv.set("b", "2"); shutil.copy(p, p + ".copy"); assert KV(p + ".copy", c).keys() == ["a", "b"]


def test_empty_value():
    c, p, kv = mk(); kv.set("a", ""); assert kv.get("a") == "" and kv.get("a", "x") == ""; kv = again(c, p, kv); assert kv.get("a") == ""
def test_keys_len_expired():
    c, p, kv = mk(); kv.set("a", "1", ttl=5); kv.set("ab", "2"); c.t += 5; assert kv.keys("a") == ["ab"] and len(kv) == 1
def test_snapshot_expired():
    c, p, kv = mk(); kv.set("a", "1", ttl=5); kv.set("b", "2"); c.t += 5; assert kv.snapshot() == {"b": "2"}
def test_delete_expired():
    c, p, kv = mk(); kv.set("a", "1", ttl=5); c.t += 5; assert kv.delete("a") is False


def test_batch_atomic():
    c, p, kv = mk(); kv.set("a", "0"); assert raises(TypeError, lambda: kv.batch({"a": "1", "b": 2})) and kv.snapshot() == {"a": "0"}
    kv = again(c, p, kv); assert kv.snapshot() == {"a": "0"}
def test_snapshot_fixed():
    c, p, kv = mk(); kv.set("a", "1"); s = kv.snapshot(); kv.set("b", "2"); s["x"] = "y"; assert s == {"a": "1", "x": "y"} and kv.keys() == ["a", "b"]


def test_incr_keeps_ttl():
    c, p, kv = mk(); kv.set("n", "5", ttl=10); c.t += 4; assert kv.incr("n", 2) == 7; c.t += 5; assert kv.get("n") == "7"
    kv = again(c, p, kv); assert kv.get("n") == "7"; c.t += 1; assert kv.get("n") is None
def test_incr_expired():
    c, p, kv = mk(); kv.set("n", "5", ttl=10); c.t += 10; assert kv.incr("n") == 1; c.t += 100; assert kv.get("n") == "1"
def test_incr_missing():
    c, p, kv = mk(); assert kv.incr("n") == 1 and kv.incr("n", -3) == -2 and kv.get("n") == "-2"
def test_incr_not_number():
    c, p, kv = mk(); kv.set("n", "x"); assert raises(ValueError, lambda: kv.incr("n")) and kv.get("n") == "x"
def test_incr_empty():
    c, p, kv = mk(); kv.set("n", ""); assert raises(ValueError, lambda: kv.incr("n"))
