"""Source units for which leaving ruby blank is an explicit reading choice."""

import re

ARABIC_DIGITS = re.compile(r"[0-9０-９]+")
ARABIC_NUMERAL = re.compile(r"[0-9０-９]+(?:[,，][0-9０-９]{3})*(?:[.．][0-9０-９]+)?")
CIRCLES = "〇○◯"
NONCIRCLE_DIGITS = "零一二三四五六七八九壱弐参壹貳參"
KANJI_DIGITS = CIRCLES + NONCIRCLE_DIGITS
CIRCLE_RUN = re.compile(rf"(?:[{CIRCLES}][\ufe00-\ufe0f\U000e0100-\U000e01ef]*)+")
DIGIT_RUN = re.compile(rf"(?!{CIRCLE_RUN.pattern}\Z)(?:[{KANJI_DIGITS}][\ufe00-\ufe0f\U000e0100-\U000e01ef]*){{2,}}")
W_RUN = re.compile(r"[wｗ]+")
JAPANESE_BEFORE = re.compile(r"[ぁ-ゖァ-ヺ一-龯々ー][\s!?！？、。…・」』）←]*$")
VARIABLE_BEFORE = re.compile(r"(?:幅|高さ|長さ|変数|記号|文字|重み|係数|座標|電力|単位|キー|アルファベット)\s*$")
REMARK_END = re.compile(r"(?:[。！？!?、…」』）)”’「『（(←→＋♪]|[.．](?=\s|$)|$)")
JAPANESE_AFTER = re.compile(r"[ぁ-ゖァ-ヺ一-龯々]")
LETTER_USE = re.compile(r"(?:キー|ボタン|サイズ|掛け|軸|型|内|[がをはのにへ]|で(?!も)|と(?:は|の|して)|式)")
PAREN_LAUGH = re.compile(r"[（(]\s*$")


def model_laughter(surface, reading):
    """Only a standalone lowercase w run may silently omit an API laughter gloss."""
    return (isinstance(reading, str) and isinstance(surface, str) and W_RUN.fullmatch(surface)
            and re.fullmatch(r"(?:[わワ][らラ][いイ]?)+[?？]?", reading))


def optional_reading_choices(surface):
    """Return additional readings, or None when omission is not supported."""
    if W_RUN.fullmatch(surface):
        return ("ダブリュー" * len(surface),)
    if DIGIT_RUN.fullmatch(surface):
        return ()
    return None


def laughter_spans(text):
    """Recognize informal interjections without turning a unit or variable into laughter."""
    for match in W_RUN.finditer(text):
        start, end = match.span()
        before, after = text[:start], text[end:]
        tail = after.lstrip()
        # A lowercase run may separate two remarks without any punctuation.
        if VARIABLE_BEFORE.search(before) or LETTER_USE.match(tail):
            continue
        if JAPANESE_BEFORE.search(before):
            if (REMARK_END.match(tail) or JAPANESE_AFTER.match(tail)
                    or len(match.group()) > 1 and after[:1].isspace()):
                yield start, end
        elif (PAREN_LAUGH.search(before) and tail.startswith(("）", ")"))
              and not re.search(r"(?:[a-zA-ZＡ-Ｚａ-ｚ]|関数|変数|幅|電力)\s*[（(]\s*$", before)):
            yield start, end
        elif not before.strip() and match.group() == "ｗ" and JAPANESE_AFTER.match(tail):
            yield start, end
