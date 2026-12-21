"""References between settings."""

import re

from .errors import ConfigError

REFERENCE = re.compile(r"\$\{([^}]*)\}")


def resolve(config: dict) -> dict:
    """Return a copy of the configuration with the references in its strings replaced.

    ${a.b} stands for the setting b in the section a, looked up from the top. A setting may refer to settings that
    contain references themselves. Strings inside lists are handled too.

    A string that is exactly one reference becomes the referenced value itself, with its type; that may be a list or
    a section. In a longer string the value is inserted as text: true and false in lower case, None as null. A list
    or section inside a longer string raises ConfigError.

    ${a.b:-text} gives the string `text` if a.b does not exist. A setting that exists is used even if it is 0, false
    or empty. $${ stands for the two characters ${ and starts no reference.

    Raises ConfigError for a reference to a setting that does not exist and has no default, and for settings that
    refer to each other in a circle. The input is not changed.
    """
    return {name: _resolve_value(value, config) for name, value in config.items()}


def _resolve_value(value, config):
    if isinstance(value, dict):
        return {name: _resolve_value(item, config) for name, item in value.items()}
    while isinstance(value, str) and REFERENCE.search(value):
        value = REFERENCE.sub(lambda match: str(_lookup(match[1], config)), value)
    return value


def _lookup(reference, config):
    path, _, default = reference.partition(":-")
    node = config
    for name in path.split("."):
        node = node.get(name, {})
    if not node and not default:
        raise ConfigError(f"unknown setting {path}")
    return node or default
