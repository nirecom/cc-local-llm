"""Layered configuration."""

from .env import overlay
from .errors import ConfigError
from .merge import merge
from .parse import parse
from .refs import resolve


def load(texts, env=None, prefix="APP"):
    """Parse the texts, merge them in order, put the environment on top, and resolve the references.

    References see the final values, whichever layer they come from.
    """
    layers = [resolve(parse(text)) for text in texts]
    return merge(*layers, overlay(env or {}, prefix))
