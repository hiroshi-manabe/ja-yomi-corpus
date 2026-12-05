"""Identify Arabic numerals embedded in reading-bearing units."""

from yomi_optional_readings import ARABIC_NUMERAL


def mixed_arabic_numeral(surface):
    return bool(ARABIC_NUMERAL.search(surface) and any(char.isalpha() for char in surface))
