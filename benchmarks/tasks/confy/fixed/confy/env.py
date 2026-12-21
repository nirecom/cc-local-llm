from .parse import parse_value


def overlay(env, prefix):
    result = {}
    start = prefix + "__"
    for variable, value in env.items():
        if not variable.startswith(start):
            continue
        *path, last = variable[len(start) :].lower().split("__")
        node = result
        for name in path:
            node = node.setdefault(name, {})
        node[last] = parse_value(value)
    return result
