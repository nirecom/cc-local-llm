"""Settings from environment variables."""


def overlay(env: dict, prefix: str) -> dict:
    """Turn environment variables into a configuration.

    With the prefix APP, the variable APP__DB__MAX_SIZE sets db.max_size: two underscores separate the names, which
    become lower case, and a single underscore is part of a name. Variables that do not start with the prefix and two
    underscores are ignored. Values have the same types as in a file, but # has no special meaning. An empty value is
    the empty string.
    """
    result = {}
    for variable, value in env.items():
        if not variable.startswith(prefix):
            continue
        names = [name for name in variable[len(prefix) :].lower().split("_") if name]
        node = result
        for name in names[:-1]:
            node = node.setdefault(name, {})
        node[names[-1]] = value
    return result
