"""Screen embedded Latin-script phrases before selecting reading candidates."""

import re
import unicodedata


LATIN = r"A-Za-zÀ-ÖØ-öø-ÿĀ-ſḀ-ỿ"
WORD = rf"[{LATIN}]+(?:[’'‐-][{LATIN}]+)*"
NEXT_WORD = rf"[,;:!?().“”\"-]*[ \t]+[“\"(]*{WORD}"
PHRASE = re.compile(rf"{WORD}(?:{NEXT_WORD}){{3,}}")
LONG_PHRASE = re.compile(rf"{WORD}(?:{NEXT_WORD}){{5,}}")
LETTER = re.compile(rf"[{LATIN}]")
JAPANESE = re.compile(r"[ぁ-ゖァ-ヺ一-龯㐀-䶿々〇]")


def keep_indices(parts, allowed):
    if not allowed:
        return allowed
    flagged = set()
    long_fragments = 0
    prose_letters = 0
    japanese_letters = 0
    for index, part in enumerate(parts):
        text = unicodedata.normalize("NFKC", part.text)
        japanese = len(JAPANESE.findall(text))
        japanese_letters += japanese
        letters = 0
        for match in PHRASE.finditer(text):
            flagged.add(index)
            if LONG_PHRASE.fullmatch(match[0]):
                letters += len(LETTER.findall(match[0]))
        if letters >= 22:
            prose_letters += letters
            if letters >= 40 or letters >= japanese:
                long_fragments += 1
    if long_fragments >= 2 and prose_letters >= 100 and 4 * prose_letters >= japanese_letters:
        return set()
    return allowed - flagged
