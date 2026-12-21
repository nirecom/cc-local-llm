from confy import load, merge, parse


def test_parse():
    assert parse('name = "x"\n[db]\nport = 5432\n') == {"name": "x", "db": {"port": 5432}}


def test_merge():
    assert merge({"a": 1, "b": {"c": 2}}, {"b": {"d": 3}}) == {"a": 1, "b": {"c": 2, "d": 3}}


def test_load():
    assert load(["host = web\nurl = http://${host}/"]) == {"host": "web", "url": "http://web/"}


if __name__ == "__main__":
    test_parse()
    test_merge()
    test_load()
    print("ok")
