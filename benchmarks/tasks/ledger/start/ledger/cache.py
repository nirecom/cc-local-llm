"""A per-instance cache for methods."""

import functools


class memoize:
    def __init__(self, fn):
        self.fn = fn
        self.values = {}
        functools.update_wrapper(self, fn)

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        return _Bound(self, obj)


class _Bound:
    def __init__(self, memo, obj):
        self.memo, self.obj = memo, obj

    def __call__(self, *args):
        key = (id(self.obj), args)
        if key not in self.memo.values:
            self.memo.values[key] = self.memo.fn(self.obj, *args)
        return self.memo.values[key]

    def invalidate(self, obj, *args):
        self.memo.values.pop((id(obj), args), None)
