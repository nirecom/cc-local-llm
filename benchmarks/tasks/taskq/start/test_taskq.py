from taskq import Queue, percentile, topo_order


def test_order():
    assert topo_order({"a": [], "b": ["a"], "c": ["b"]}) == ["a", "b", "c"]


def test_queue():
    q = Queue(clock=lambda: 0)
    q.push("x")
    lease = q.pop()
    assert lease.name == "x" and q.pop() is None
    q.ack(lease)
    assert len(q) == 0


def test_percentile():
    assert percentile([1, 2, 3], 50) == 2


if __name__ == "__main__":
    test_order()
    test_queue()
    test_percentile()
    print("ok")
