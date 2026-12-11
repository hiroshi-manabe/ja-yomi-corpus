"""Explicit Japanese encoding and glyph variants for dictionary lookup."""
from functools import lru_cache
from itertools import islice, product

# Keep Japanese encoding variants explicit. Historical and Chinese spelling
# conversions are outside the lookup policy.
_GROUPS = ("頬頰", "高髙", "崎﨑", "吉𠮷", "塚塚")
_VARIANTS = {char: group for group in _GROUPS for char in group}


@lru_cache(maxsize=8192)
def spelling_variants(surface):
    """Try the original, canonical spelling, and up to 64 combinations."""
    canonical = "".join(_VARIANTS.get(ch, ch)[0] for ch in surface)
    alternatives = (_VARIANTS.get(ch, ch) for ch in canonical)
    return tuple(dict.fromkeys((surface, canonical, *map("".join, islice(product(*alternatives), 64)))))
