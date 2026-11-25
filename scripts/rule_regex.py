"""A bounded cache for the specialist rules' Python regular expressions.

The rule bank has more recurring patterns than the shared regex cache can hold.
Keep them in a separate cache while using the same engine and matching methods.
"""

from functools import lru_cache
import re

I = re.I
M = re.M
S = re.S
escape = re.escape
compile = lru_cache(maxsize=4096)(re.compile)


def search(pattern, text, flags=0):
    return compile(pattern, flags).search(text)


def match(pattern, text, flags=0):
    return compile(pattern, flags).match(text)


def fullmatch(pattern, text, flags=0):
    return compile(pattern, flags).fullmatch(text)


def findall(pattern, text, flags=0):
    return compile(pattern, flags).findall(text)


def finditer(pattern, text, flags=0):
    return compile(pattern, flags).finditer(text)


def split(pattern, text, maxsplit=0, flags=0):
    return compile(pattern, flags).split(text, maxsplit)


def sub(pattern, replacement, text, count=0, flags=0):
    return compile(pattern, flags).sub(replacement, text, count)
