import copy
from confy import ConfigError, load, merge, overlay, parse, resolve


def v(text): return parse("x = " + text)["x"]


def err(fn, *args):
    try: fn(*args)
    except ConfigError as e: return str(e) or "error"
    return ""


def same(a, b): return a == b and repr(a) == repr(b)


def test_hash_in_quotes(): assert parse('a = "x#y" # note\nb = 1 # "q"\n') == {"a": "x#y", "b": 1}
def test_equals_in_value(): assert v("a=b=c") == "a=b=c" and v('"k=v"') == "k=v"
def test_escapes(): assert v(r'"a\nb\tc\"d\\e"') == 'a\nb\tc"d\\e'
def test_escaped_backslash(): assert v(r'"C:\\new\\table"') == "C:\\new\\table"
def test_escaped_quote_at_end(): assert v(r'"say \"hi\""') == 'say "hi"'
def test_escaped_quote_then_hash(): assert v(r'"a\"#b"') == 'a"#b'
def test_empty_string(): assert v('""') == "" and v("") == ""
def test_quoted_not_typed(): assert same(v('"5"'), "5") and same(v('"true"'), "true")
def test_int_syntax(): assert same(v("-12"), -12) and v("1_000") == "1_000" and v("2.5") == "2.5" and v("+5") == "+5" and v("٣") == "٣"
def test_null(): assert v("null") is None
def test_list(): assert same(v('[1, true, a b, "x, y", "[z]"]'), [1, True, "a b", "x, y", "[z]"])
def test_empty_list(): assert v("[]") == [] and v("[ ]") == []
def test_unended_string(): assert err(parse, 'a = 1\nx = "abc') and err(parse, r'x = "abc\"')
def test_text_after_string(): assert err(parse, 'x = "abc" def')


def test_section_repeated(): assert parse("[a]\nx = 1\n[b]\ny = 2\n[a]\nz = 3") == {"a": {"x": 1, "z": 3}, "b": {"y": 2}}
def test_section_parent_later(): assert parse("[a.b]\nx = 1\n[a]\ny = 2") == {"a": {"b": {"x": 1}, "y": 2}}
def test_dotted_names(): assert parse("[s]\nt.c = 1\nt . d = 2") == {"s": {"t": {"c": 1, "d": 2}}}
def test_section_comment(): assert parse("[ a . b ] # x\nc = 1") == {"a": {"b": {"c": 1}}}
def test_set_twice(): assert "line 3" in err(parse, "x = 1\n\nx = 2") and "line 4" in err(parse, "[a]\nx = 1\n[a]\nx = 1")
def test_setting_and_section(): assert "line 2" in err(parse, "a = 1\n[a]") and "line 3" in err(parse, "[a.b]\n[a]\nb = 1") and "line 2" in err(parse, "a = 1\na.b = 2")
def test_bad_line(): assert "line 2" in err(parse, "x = 1\nhello")
def test_bad_value_line(): assert "line 2" in err(parse, 'x = 1\ny = "z')


def test_merge_inputs():
    a, b = {"d": {"l": [1]}, "m": [1]}, {"d": {"k": 2}, "m+": [2], "n": {"o": [3]}}
    a0, b0 = copy.deepcopy(a), copy.deepcopy(b); r = merge(a, b); assert (a, b) == (a0, b0)
    r["d"]["l"].append(9); r["m"].append(9); r["n"]["o"].append(9); assert (a, b) == (a0, b0)
def test_merge_remove(): assert merge({"a": 1, "b": {"c": 1, "d": 2}}, {"a": None, "b": {"c": None}}) == {"b": {"d": 2}}
def test_merge_remove_missing(): assert merge({"x": 1}, {"a": None, "b": {"c": None, "d": 1}}) == {"x": 1, "b": {"d": 1}}
def test_merge_remove_then_set(): assert merge({"a": {"x": 1}}, {"a": None}, {"a": {"y": 2}}) == {"a": {"y": 2}}
def test_merge_append(): assert merge({"a": {"l": [1]}}, {"a": {"l+": [2]}}, {"a": {"l+": [3]}}) == {"a": {"l": [1, 2, 3]}}
def test_merge_append_new(): assert merge({}, {"a": {"l+": [2]}}) == {"a": {"l": [2]}}
def test_merge_append_bad(): assert err(merge, {"a": 1}, {"a+": [2]}) and err(merge, {"a": [1]}, {"a+": "xy"})
def test_merge_dict_over_value(): assert merge({"a": 1}, {"a": {"b": 2}}) == {"a": {"b": 2}} and merge({"a": {"b": 2}}, {"a": 1}) == {"a": 1}


def test_ref_type(): assert same(resolve({"a": 5, "b": "${a}", "c": "${d}", "d": [1, False]}), {"a": 5, "b": 5, "c": [1, False], "d": [1, False]})
def test_ref_section(): assert resolve({"a": {"x": "${n}"}, "b": "${a}", "n": 1}) == {"a": {"x": 1}, "b": {"x": 1}, "n": 1}
def test_ref_text(): assert resolve({"t": True, "f": False, "n": -3, "x": "${t}/${f}/${n}"})["x"] == "true/false/-3"
def test_ref_in_list(): assert same(resolve({"a": 1, "l": ["${a}", "n${a}"]})["l"], [1, "n1"])
def test_ref_chain(): assert same(resolve({"a": "${b}", "b": "${c}", "c": 0})["a"], 0)
def test_ref_falsy(): assert same(resolve({"z": 0, "f": False, "e": "", "x": "${z:-9}", "y": "${f:-9}", "w": "${e:-9}", "v": "<${e}>"}), {"z": 0, "f": False, "e": "", "x": 0, "y": False, "w": "", "v": "<>"})
def test_ref_default(): assert resolve({"x": "${no.such:-a:-b}", "y": "v${no:-}"}) == {"x": "a:-b", "y": "v"}
def test_ref_default_through_value(): assert resolve({"a": 1, "x": "${a.b:-d}"})["x"] == "d"
def test_ref_escape(): assert resolve({"a": 1, "x": "$${a} ${a}", "y": "${x}"}) == {"a": 1, "x": "${a} 1", "y": "${a} 1"}
def test_ref_unknown(): assert err(resolve, {"x": "${no}"}) and err(resolve, {"x": "a${no.b}"})
def test_ref_circle(): assert err(resolve, {"a": "${b}", "b": "x${a}"}) and err(resolve, {"a": "${a}"}) and err(resolve, {"s": {"k": "${s}"}})
def test_ref_twice_is_fine(): assert resolve({"a": "1", "b": "${a}${a}", "c": "${b}${a}"})["c"] == "111"
def test_ref_list_in_text(): assert err(resolve, {"l": [1], "x": "a${l}"}) and err(resolve, {"s": {"k": 1}, "x": "${s}b"})
def test_ref_input():
    c = {"a": {"l": ["${n}"]}, "n": 1, "b": "${a}"}; c0 = copy.deepcopy(c); r = resolve(c); assert r["a"] == {"l": [1]}; r["b"]["l"].append(2); assert c == c0


def test_env_names(): assert overlay({"APP__DB__MAX_SIZE": "5", "APP__NAME": "x"}, "APP") == {"db": {"max_size": 5}, "name": "x"}
def test_env_ignored(): assert overlay({"APPLE": "1", "APP_X": "2", "APP": "3", "MYAPP__X": "4", "APPS__X": "5"}, "APP") == {}
def test_env_types(): assert same(overlay({"A__X": "true", "A__Y": '["p,q", 2]', "A__Z": "", "A__W": '"7"', "A__V": "a#b"}, "A"), {"x": True, "y": ["p,q", 2], "z": "", "w": "7", "v": "a#b"})


def test_load_later_layer(): assert load(["h = a\nu = x-${h}", "h = b"]) == {"h": "b", "u": "x-b"}
def test_load_env(): assert same(load(["[db]\nport = 1\n[app]\np = ${db.port}"], {"APP__DB__PORT": "9"}), {"db": {"port": 9}, "app": {"p": 9}})
def test_load_only_later(): assert load(["u = ${h}", "h = b"]) == {"u": "b", "h": "b"}
def test_load_remove(): assert load(["a = 1\nl = [1]", "a = null\nl+ = [2]"]) == {"l": [1, 2]}
