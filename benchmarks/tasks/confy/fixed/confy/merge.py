import copy

from .errors import ConfigError


def merge(*layers):
    result = {}
    for layer in layers:
        _merge_into(result, layer)
    return result


def _merge_into(target, layer):
    for name, value in layer.items():
        if name.endswith("+"):
            name = name[:-1]
            earlier = target.get(name, [])
            if not isinstance(earlier, list) or not isinstance(value, list):
                raise ConfigError(f"{name}+ needs two lists")
            target[name] = earlier + copy.deepcopy(value)
        elif value is None:
            target.pop(name, None)
        elif isinstance(value, dict):
            if not isinstance(target.get(name), dict):
                target[name] = {}
            _merge_into(target[name], value)
        else:
            target[name] = copy.deepcopy(value)
