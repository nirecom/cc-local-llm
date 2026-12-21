import re

from .errors import ConfigError

ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def split_outside_quotes(text, separator):
    """Split at every separator that is not inside double quotes."""
    parts, quoted, i = [""], False, 0
    while i < len(text):
        char = text[i]
        if quoted and char == "\\":
            parts[-1] += text[i : i + 2]
            i += 2
            continue
        if char == '"':
            quoted = not quoted
        if char == separator and not quoted:
            parts.append("")
        else:
            parts[-1] += char
        i += 1
    return parts


def parse(text):
    root = {}
    section = root
    for number, line in enumerate(text.splitlines(), 1):
        line = split_outside_quotes(line, "#")[0].strip()
        if not line:
            continue
        try:
            if "=" in line and not line.startswith("["):
                name, _, value = line.partition("=")
                *path, last = names_of(name)
                node = descend(section, path)
                if last in node:
                    raise ConfigError(f"{last} is already set")
                node[last] = parse_value(value)
            elif line.startswith("[") and line.endswith("]"):
                section = descend(root, names_of(line[1:-1]))
            else:
                raise ConfigError("not a setting")
        except ConfigError as err:
            raise ConfigError(f"line {number}: {err}") from None
    return root


def names_of(text):
    names = [part.strip() for part in text.split(".")]
    if not all(names):
        raise ConfigError("empty name")
    return names


def descend(node, names):
    for name in names:
        node = node.setdefault(name, {})
        if not isinstance(node, dict):
            raise ConfigError(f"{name} is not a section")
    return node


def parse_value(text):
    text = text.strip()
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        return [parse_scalar(item.strip()) for item in split_outside_quotes(inner, ",")] if inner else []
    return parse_scalar(text)


def parse_scalar(text):
    if text.startswith('"'):
        if not re.fullmatch(r'"(?:[^"\\]|\\.)*"', text, re.S):
            raise ConfigError("bad string")
        return re.sub(r"\\(.)", lambda m: ESCAPES.get(m[1], m[0]), text[1:-1], flags=re.S)
    if text in ("true", "false"):
        return text == "true"
    if text == "null":
        return None
    return int(text) if re.fullmatch(r"-?[0-9]+", text) else text
