import copy, random
from jsonpatch import apply_patch as ap, diff, PatchError

def bad(doc, *ops):
    try: ap(doc, list(ops))
    except PatchError: return True
    return False
def o(op, path, **k): return {"op": op, "path": path, **k}
def jeq(a, b):
    if isinstance(a, bool) or isinstance(b, bool): return type(a) is type(b) and a == b
    if isinstance(a, dict) and isinstance(b, dict): return a.keys() == b.keys() and all(jeq(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list): return len(a) == len(b) and all(map(jeq, a, b))
    return type(a) in (int, float) and type(b) in (int, float) and a == b or type(a) is type(b) and a == b

def test_add(): assert ap({"a": 1}, [o("add", "/b", value=2)]) == {"a": 1, "b": 2}
def test_insert(): assert ap([1, 3], [o("add", "/1", value=2)]) == [1, 2, 3]
def test_dash(): assert ap([1], [o("add", "/-", value=2)]) == [1, 2]
def test_insert_at_end(): assert ap([1], [o("add", "/1", value=2)]) == [1, 2]
def test_insert_past_end(): assert bad([1], o("add", "/2", value=2))
def test_dash_remove(): assert bad([1], o("remove", "/-"))
def test_root(): assert ap({"a": 1}, [o("replace", "", value=[1])]) == [1] and ap(1, [o("add", "", value=None)]) is None
def test_escape(): assert ap({"a/b": 1, "m~n": 2, "~1": 3}, [o("remove", "/a~1b"), o("remove", "/m~0n"), o("remove", "/~01")]) == {}
def test_bad_escape(): assert bad({"a~2": 1}, o("remove", "/a~2")) and bad({"a~": 1}, o("remove", "/a~"))
def test_empty_key(): assert ap({"": 1}, [o("replace", "/", value=2)]) == {"": 2}
def test_bad_pointer(): assert bad({"a": 1}, o("remove", "a"))
def test_index_syntax(): assert bad([1, 2], o("remove", "/01")) and bad([1, 2], o("remove", "/-1")) and bad([1, 2], o("remove", "/+1")) and bad([1, 2], o("remove", "/ 1"))
def test_unicode_digit(): assert bad([1, 2], o("remove", "/\u0661"))
def test_numeric_object_key(): assert ap({"0": 1}, [o("remove", "/0")]) == {}
def test_missing(): assert bad({}, o("remove", "/a")) and bad({}, o("replace", "/a", value=1)) and bad({}, o("add", "/aa/b", value=1))
def test_scalar_parent(): assert bad({"aa": "xyz"}, o("add", "/aa/0", value=1))
def test_missing_value(): assert bad({"a": 1}, o("add", "/b")) and bad({"a": None}, o("test", "/a"))
def test_missing_from(): assert bad({"a": 1}, o("move", "/b"))
def test_unknown_op(): assert bad({}, o("frob", "/a")) and bad({}, {"path": "/a"})
def test_not_dict_op(): assert bad({}, 5)
def test_extra_members(): assert ap({}, [o("add", "/a", value=1, xyz=9)]) == {"a": 1}
def test_move(): assert ap({"aa": {"b": 1}, "cc": {}}, [{"op": "move", "from": "/aa/b", "path": "/cc/d"}]) == {"aa": {}, "cc": {"d": 1}}
def test_move_array(): assert ap([1, 2, 3], [{"op": "move", "from": "/0", "path": "/2"}]) == [2, 3, 1]
def test_move_child(): assert bad({"aa": {"b": 1}}, {"op": "move", "from": "/aa", "path": "/aa/b"})
def test_move_prefix_name(): assert ap({"a": 1}, [{"op": "move", "from": "/a", "path": "/ab"}]) == {"ab": 1}
def test_move_self(): assert ap({"a": 1}, [{"op": "move", "from": "/a", "path": "/a"}]) == {"a": 1}
def test_copy_independent():
    r = ap({"a": [1]}, [{"op": "copy", "from": "/a", "path": "/bb"}, o("add", "/bb/-", value=2)]); assert r == {"a": [1], "bb": [1, 2]}
def test_test_bool(): assert bad({"a": 1}, o("test", "/a", value=True)) and bad({"a": [0]}, o("test", "/a", value=[False]))
def test_test_float(): assert ap({"a": [1]}, [o("test", "/a", value=[1.0])]) == {"a": [1]}
def test_test_null_missing(): assert bad({}, o("test", "/a", value=None))
def test_atomic_inputs():
    d, p = {"aa": [1]}, [o("add", "/bb", value={"x": []}), o("add", "/bb/x/-", value=1), o("remove", "/aa/0")]
    d0, p0 = copy.deepcopy(d), copy.deepcopy(p); r = ap(d, p); r["bb"]["x"].append(2); r["aa"].append(3)
    assert d == d0 and p == p0
def test_diff_equal(): assert diff({"a": [1]}, {"a": [1]}) == []
def test_diff_bool(): p = diff({"a": 1}, {"a": True}); assert p and ap({"a": 1}, p)["a"] is True
def test_diff_append(): assert len(diff(list(range(100)), list(range(101)))) == 1
def test_diff_remove_first(): assert len(diff(list(range(100)), list(range(1, 100)))) == 1
def test_diff_keys(): a, b = {"a/b": 1, "~": 2}, {"a/b": 2, "x~y/z": 3}; assert ap(a, diff(a, b)) == b
def test_diff_random():
    r = random.Random(7)
    def gen(d):
        k = r.randrange(7 if d else 5)
        if k == 0: return r.randrange(3)
        if k == 1: return r.choice([True, False])
        if k == 2: return None
        if k == 3: return r.choice(["a", "b", ""])
        if k == 4: return float(r.randrange(3))
        if k == 5: return [gen(d - 1) for _ in range(r.randrange(5))]
        return {r.choice(["a", "b/", "~c", "", "0"]): gen(d - 1) for _ in range(r.randrange(5))}
    for _ in range(1500):
        a, b = gen(3), gen(3); assert jeq(ap(a, diff(a, b)), b), (a, b)
