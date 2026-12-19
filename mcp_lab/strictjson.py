"""Bounded, strict JSON decoding for one frame.

Everything a peer sends goes through decode(). It refuses, with one exception
type and no detail, invalid UTF-8, nesting deeper than MAX_DEPTH, duplicate
keys at any depth, NaN and Infinity, numbers that overflow to infinity,
integer tokens longer than MAX_INTEGER_DIGITS digits, unpaired surrogates,
raw control characters inside strings and anything after the first value.
The depth and integer checks run before any large structure or number is
built.
"""

import json
import math

MAX_DEPTH = 16
MAX_INTEGER_DIGITS = 12


class DecodeError(ValueError):
    """The frame is not acceptable JSON. Carries no detail on purpose."""


def _depth(text):
    deepest = level = 0
    in_string = escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            level += 1
            if level > deepest:
                deepest = level
        elif char in "]}":
            level -= 1
    return deepest


def _pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise DecodeError()
        seen[key] = value
    return seen


def _constant(_name):
    raise DecodeError()


def _integer(token):
    digits = token[1:] if token.startswith("-") else token
    if len(digits) > MAX_INTEGER_DIGITS:
        raise DecodeError()
    return int(token)


def _float(token):
    value = float(token)
    if not math.isfinite(value):
        raise DecodeError()
    return value


def _check_strings(value):
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            _check_text(item)
        elif isinstance(item, dict):
            for key, child in item.items():
                _check_text(key)
                stack.append(child)
        elif isinstance(item, list):
            stack.extend(item)


def _check_text(text):
    for char in text:
        if 0xD800 <= ord(char) <= 0xDFFF:
            raise DecodeError()


def decode(payload):
    """Decode one frame payload (bytes, LF already removed)."""
    try:
        text = payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise DecodeError() from None
    if _depth(text) > MAX_DEPTH:
        raise DecodeError()
    try:
        value = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant,
                           parse_int=_integer, parse_float=_float)
    except (ValueError, RecursionError):
        raise DecodeError() from None
    _check_strings(value)
    return value


def encode(value):
    """Compact JSON, keys sorted at every level, ASCII only, no line feed."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
