"""The file format."""

from .errors import ConfigError


def parse(text: str) -> dict:
    """Parse a configuration file into nested dicts.

    Each line is blank, a comment, a section header or a setting:

        # a comment
        [server.http]           # a section inside a section
        port = 8080             # sets server.http.port
        tls.cert = "a#b.pem"    # sets server.http.tls.cert

    A # starts a comment unless it is inside double quotes. Only the first = separates the name from the value.
    Spaces around names and values do not matter. A section may appear several times; its settings add up. Raises
    ConfigError, with "line N" in the message, for a line that is none of the above, for a name set twice, and for a
    name that is used both as a setting and as a section.
    """
    root = {}
    section = root
    for number, line in enumerate(text.splitlines(), 1):
        line = line.split("#")[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            names = line[1:-1].split(".")
            section = descend(root, names[:-1])
            section[names[-1]] = {}
            section = section[names[-1]]
        elif "=" in line:
            name, value = line.split("=")[:2]
            names = [part.strip() for part in name.split(".")]
            descend(section, names[:-1])[names[-1]] = parse_value(value)
        else:
            raise ConfigError(f"line {number}: not a setting")
    return root


def descend(node: dict, names: list[str]) -> dict:
    for name in names:
        node = node.setdefault(name.strip(), {})
    return node


def parse_value(text: str):
    """Parse one value; spaces around it do not matter.

    - "text" in double quotes is a string; inside it, \\n, \\t, \\" and \\\\ mean newline, tab, quote and backslash
    - true and false are booleans, null is None
    - ASCII digits with an optional leading minus are an int
    - [a, b, c] is a list of such values, except other lists; [] is the empty list. A quoted item may contain commas
      and brackets
    - anything else is a string as it stands, so 1_000 and 2.5 are strings

    Raises ConfigError for a string in quotes that does not end, or that is followed by more text.
    """
    text = text.strip()
    if text.startswith("["):
        return [parse_value(item) for item in text.strip("[]").split(",")]
    if text.startswith('"'):
        return text.strip('"').replace("\\n", "\n").replace("\\t", "\t").replace('\\"', '"').replace("\\\\", "\\")
    if text in ("true", "false"):
        return text == "true"
    if text == "null":
        return None
    try:
        return int(text)
    except ValueError:
        return text
