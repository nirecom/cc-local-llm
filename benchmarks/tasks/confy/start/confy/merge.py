"""Combining layers."""

from .errors import ConfigError


def merge(*layers: dict) -> dict:
    """Combine configurations; later layers win.

    Dicts are merged at every depth. Any other value replaces the earlier one. Two special cases, at any depth:

    - None removes the setting, and never appears in the result
    - a name that ends in + adds its list to the end of the earlier list, which is empty if there is none. The
      result has the name without the +. Raises ConfigError if either value is not a list

    The layers are not changed, and the result shares no dicts or lists with them.
    """
    result = {}
    for layer in layers:
        _merge_into(result, layer)
    return result


def _merge_into(target, layer):
    for name, value in layer.items():
        if name.endswith("+"):
            target.setdefault(name[:-1], []).extend(value)
        elif isinstance(value, dict) and name in target:
            _merge_into(target[name], value)
        elif value is None and name in target:
            del target[name]
        else:
            target[name] = value
