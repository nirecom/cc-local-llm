from taskq import CycleError, Queue, StaleLease, percentile, topo_order


class Clock:
    def __init__(self): self.t = 0
    def __call__(self): return self.t


def mk(**k):
    c = Clock()
    return c, Queue(c, **k)


def stale(fn, lease):
    try: fn(lease)
    except StaleLease: return True
    return False


def dup(q, name):
    try: q.push(name)
    except ValueError: return True
    return False


def cycle(deps):
    try: topo_order(deps)
    except CycleError as err: return err.cycle
    raise AssertionError("no CycleError")


def drain(q):
    out = []
    while (lease := q.pop()) is not None:
        out.append(lease.name); q.ack(lease)
    return out


def test_topo_smallest_first(): assert topo_order({"z": [], "b": [], "a": ["b"], "c": []}) == ["b", "a", "c", "z"]
def test_topo_only_dependency(): assert topo_order({"a": ["x"]}) == ["x", "a"]
def test_topo_listed_twice(): assert topo_order({"a": ["b", "b"], "b": []}) == ["b", "a"]
def test_topo_unchanged():
    d = {"a": ["b", "b", "x"], "b": []}; topo_order(d); assert d == {"a": ["b", "b", "x"], "b": []}
def test_cycle_exact():
    c = cycle({"a": ["b"], "b": ["c"], "c": ["d"], "d": ["b"], "e": ["d"], "f": []})
    assert len(c) == 3 and c[c.index("b"):] + c[:c.index("b")] == ["b", "c", "d"]
def test_cycle_self(): assert cycle({"a": ["a"], "b": ["a"]}) == ["a"]


def test_priority_over_ready_time():
    c, q = mk(); q.push("low"); c.t = 5; q.push("high", priority=9); assert drain(q) == ["high", "low"]
def test_same_priority_push_order():
    c, q = mk(); q.push("a", delay=5); q.push("b", delay=1); c.t = 9; assert drain(q) == ["a", "b"]
def test_not_ready_does_not_block():
    c, q = mk(); q.push("later", priority=9, delay=50); q.push("now"); assert q.pop().name == "now" and q.pop() is None
def test_retry_keeps_place():
    c, q = mk(); q.push("a", priority=1); q.push("b", priority=1); q.nack(q.pop()); c.t = 100; assert drain(q) == ["a", "b"]


def test_backoff_first():
    c, q = mk(); q.push("a"); q.nack(q.pop()); c.t = 0.9; assert q.pop() is None; c.t = 1; assert q.pop().attempt == 2
def test_backoff_second():
    c, q = mk(base_delay=10); q.push("a"); q.nack(q.pop()); c.t = 10; q.nack(q.pop())
    c.t = 29; assert q.pop() is None; c.t = 30; assert q.pop().attempt == 3
def test_backoff_cap():
    c, q = mk(base_delay=10, max_delay=15, max_attempts=9); q.push("a"); q.nack(q.pop()); c.t = 10; q.nack(q.pop())
    c.t = 24; assert q.pop() is None; c.t = 25; assert q.pop() is not None
def test_dead_after_max():
    c, q = mk(max_attempts=2); q.push("a"); q.nack(q.pop()); c.t = 50; q.nack(q.pop()); c.t = 500
    assert q.pop() is None and q.dead == ["a"] and len(q) == 0
def test_one_attempt():
    c, q = mk(max_attempts=1); q.push("a"); q.nack(q.pop()); assert q.dead == ["a"] and len(q) == 0
def test_crash_dies():
    c, q = mk(max_attempts=2, lease=10); q.push("a")
    assert q.pop(); c.t = 100; assert q.pop(); c.t = 200; assert q.pop() is None and q.dead == ["a"]
def test_crash_backoff_from_lease_end():
    c, q = mk(lease=10, base_delay=5); q.push("a"); q.pop(); c.t = 14; assert q.pop() is None; c.t = 15; assert q.pop().attempt == 2
def test_crash_noticed_late():
    c, q = mk(lease=10, base_delay=5); q.push("a"); q.pop(); c.t = 15; assert q.pop() is not None
def test_lease_exact_end():
    c, q = mk(lease=10, max_attempts=1); q.push("a"); q.pop(); c.t = 10; assert len(q) == 0 and q.dead == ["a"]
def test_push_after_dead():
    c, q = mk(max_attempts=1); q.push("a"); q.nack(q.pop()); q.push("a"); assert q.pop().attempt == 1


def test_ack_after_end():
    c, q = mk(lease=10); q.push("a"); l = q.pop(); c.t = 10; assert stale(q.ack, l) and len(q) == 1
def test_nack_after_end():
    c, q = mk(lease=10, base_delay=5); q.push("a"); l = q.pop(); c.t = 12; assert stale(q.nack, l)
    c.t = 15; assert q.pop().attempt == 2
def test_ack_twice():
    c, q = mk(); q.push("a"); l = q.pop(); q.ack(l); assert stale(q.ack, l) and stale(q.nack, l)
def test_old_lease_other_job():
    c, q = mk(); q.push("a"); l = q.pop(); q.ack(l); q.push("b"); q.pop(); assert stale(q.ack, l) and len(q) == 1
def test_old_lease_same_job():
    c, q = mk(lease=10); q.push("a"); old = q.pop(); c.t = 50; new = q.pop(); assert stale(q.ack, old); q.ack(new); assert len(q) == 0
def test_many_leases_distinct():
    c, q = mk(); [q.push(x) for x in "abc"]; a, b = q.pop(), q.pop(); q.ack(a); d = q.pop(); q.ack(b); assert len(q) == 1; q.ack(d); assert len(q) == 0


def test_dup_leased():
    c, q = mk(); q.push("a"); q.pop(); assert dup(q, "a") and len(q) == 1
def test_dup_waiting_retry():
    c, q = mk(); q.push("a"); q.nack(q.pop()); assert dup(q, "a")
def test_cancel_leased():
    c, q = mk(); q.push("a"); l = q.pop(); assert q.cancel("a") is True and len(q) == 0 and stale(q.ack, l) and q.cancel("a") is False
def test_cancel_waiting():
    c, q = mk(); q.push("a"); q.push("b"); assert q.cancel("a") is True and drain(q) == ["b"]


def test_next_waiting():
    c, q = mk(); assert q.next_ready_at() is None; q.push("a", delay=7); q.push("b", delay=3); assert q.next_ready_at() == 3
def test_next_now():
    c, q = mk(); q.push("a"); c.t = 5; assert q.next_ready_at() == 5
def test_next_leased():
    c, q = mk(lease=10, base_delay=4); q.push("a"); q.pop(); assert q.next_ready_at() == 14
def test_next_leased_before_waiting():
    c, q = mk(lease=10, base_delay=4); q.push("a"); q.push("b", delay=100); q.pop(); assert q.next_ready_at() == 14
def test_next_last_attempt():
    c, q = mk(max_attempts=1); q.push("a"); q.pop(); assert q.next_ready_at() is None


def test_percentile_values():
    v = [15, 20, 35, 40, 50]; assert [percentile(v, p) for p in (0, 5, 20, 21, 40, 50, 100)] == [15, 15, 15, 20, 20, 35, 50]
def test_percentile_exact(): assert [percentile(list(range(1, 101)), p) for p in (1, 29, 57, 99)] == [1, 29, 57, 99]
def test_percentile_unchanged():
    v = [3, 1, 2]; percentile(v, 50); assert v == [3, 1, 2]
def test_percentile_range():
    for p in (-1, 101):
        try: percentile([1], p)
        except ValueError: continue
        raise AssertionError(p)
