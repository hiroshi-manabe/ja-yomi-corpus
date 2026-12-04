"""Source units for which leaving ruby blank is an explicit reading choice."""

import re

ARABIC_NUMERAL = re.compile(r"[0-9０-９]+(?:[,，][0-9０-９]{3})*(?:[.．][0-9０-９]+)?")
KANJI_DIGITS = "〇○◯零一二三四五六七八九壱弐参壹貳參"
DIGIT_RUN = re.compile(rf"(?:[{KANJI_DIGITS}][\ufe00-\ufe0f\U000e0100-\U000e01ef]*){{2,}}")
W_RUN = re.compile(r"[wｗ]+")
JAPANESE_BEFORE = re.compile(r"[ぁ-ゖァ-ヺ一-龯々ー][\s!?！？、。…」』）]*$")
VARIABLE_BEFORE = re.compile(r"(?:幅|高さ|長さ|変数|記号|文字)\s*$")
REMARK_END = re.compile(r"\s*(?:[。！？!?、…」』）)]|\.(?=\s|$)|$)")


def optional_reading_choices(surface):
    """Return additional readings, or None when omission is not supported."""
    if W_RUN.fullmatch(surface):
        return ("ダブリュー" * len(surface),)
    if DIGIT_RUN.fullmatch(surface):
        return ()
    return None


def laughter_spans(text):
    for match in W_RUN.finditer(text):
        start, end = match.span()
        before = text[:start]
        if (JAPANESE_BEFORE.search(before) and REMARK_END.match(text, end)
                and not (end - start == 1 and VARIABLE_BEFORE.search(before))):
            yield start, end
