import re

from .errors import ConfigError

TOKEN = re.compile(r"\$\$\{|\$\{([^}]*)\}")


def resolve(config):
    return _value(config, config, ())


def _value(value, config, active):
    if isinstance(value, dict):
        return {name: _value(item, config, active) for name, item in value.items()}
    if isinstance(value, list):
        return [_value(item, config, active) for item in value]
    if not isinstance(value, str):
        return value
    whole = TOKEN.fullmatch(value)
    if whole and whole[1] is not None:
        return _lookup(whole[1], config, active)

    def insert(match):
        if match[1] is None:
            return "${"
        found = _lookup(match[1], config, active)
        if isinstance(found, (dict, list)):
            raise ConfigError(f"{match[1]} is not a simple value")
        return {True: "true", False: "false", None: "null"}[found] if found is None or isinstance(found, bool) else str(found)

    return TOKEN.sub(insert, value)


def _lookup(reference, config, active):
    path, marker, default = reference.partition(":-")
    if path in active:
        raise ConfigError(f"circular reference {path}")
    node = config
    for name in path.split("."):
        if not isinstance(node, dict) or name not in node:
            if marker:
                return default
            raise ConfigError(f"unknown setting {path}")
        node = node[name]
    return _value(node, config, (*active, path))
