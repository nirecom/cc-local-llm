from .env import overlay
from .errors import ConfigError
from .merge import merge
from .parse import parse
from .refs import resolve


def load(texts, env=None, prefix="APP"):
    return resolve(merge(*(parse(text) for text in texts), overlay(env or {}, prefix)))
