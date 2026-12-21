import os
import tempfile

from kvlog import KV


def test_reopen():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "db")
        kv = KV(path)
        kv.set("a", "1")
        kv.set("b", "2")
        kv.delete("a")
        kv.close()
        kv = KV(path)
        assert kv.get("a") is None and kv.get("b") == "2"
        kv.compact()
        assert kv.keys() == ["b"]
        kv.close()


if __name__ == "__main__":
    test_reopen()
    print("ok")
