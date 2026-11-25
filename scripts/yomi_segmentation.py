"""Prepare Sudachi B units for reading annotation."""

from importlib.metadata import version

MERGE_RULE_VERSION = 3
POLITE_NEGATIVE_PAST = ("ませ", "ん", "でし", "た")
CONTRACTED_AUXILIARIES = {
    "てる", "でる", "てく", "でく", "とく", "どく",
    "ちゃう", "じゃう", "ちまう", "じまう", "とる", "どる",
}


def sudachi_b():
    from sudachipy import Dictionary, SplitMode

    tokenizer = Dictionary(dict="core").create()
    return lambda text: tokenizer.tokenize(text, SplitMode.B)


def sudachi_versions():
    return {name: version(name) for name in ("SudachiPy", "SudachiDict-core")}


def checked_units(text, units):
    """Validate [start, end, surface] records against the exact source."""
    result = []
    cursor = 0
    for start, end, surface in units:
        if start != cursor or not start < end <= len(text) or surface != text[start:end]:
            raise ValueError(f"Units do not cover the source at character {cursor}")
        result.append((start, end, surface))
        cursor = end
    if cursor != len(text):
        raise ValueError(f"Units end at {cursor}, but the source has {len(text)} characters")
    return result


def verb_ending(previous, current):
    if previous is None or current is None:
        return False
    conjugation = previous[5]
    if current[:2] == ("助詞", "接続助詞"):
        return ((current[6] in {"て", "で"} and conjugation.startswith("連用形"))
                or (current[6] == "ば" and conjugation.startswith("仮定形")))
    if current[0] == "助動詞":
        if current[4] in {"助動詞-タ", "助動詞-マス"} or current[7] in CONTRACTED_AUXILIARIES:
            return conjugation.startswith("連用形")
        if current[4] in {"助動詞-ナイ", "助動詞-ヌ"}:
            return conjugation.startswith("未然形")
    return False


def contracted_doku_te(initial, trailing, tags):
    """Recognize どいて after a nasal continuative when Sudachi splits ど｜い｜て."""
    if (initial is None or initial[0] != "動詞" or initial[5] != "連用形-撥音便"
            or tuple(unit[2] for unit in trailing) != ("ど", "い", "て")):
        return False
    do, i, te = (tags.get(unit[:2]) for unit in trailing)
    return (do is not None and do[:2] == ("助詞", "接続助詞")
            and i is not None and i[0] == "動詞" and i[7] == "いる"
            and te is not None and te[:2] == ("助詞", "接続助詞"))


def prepare_units(text, tokenize, original=None):
    """Merge inflections while keeping source offsets and validated BCCWJ units."""
    raw = [(m.begin(), m.end(), m.surface(), (*m.part_of_speech(), m.surface(), m.dictionary_form()))
           for m in tokenize(text) if m.begin() != m.end()]
    tags = {(start, end): pos for start, end, _, pos in raw}
    units = checked_units(text, original if original is not None else (row[:3] for row in raw))
    output = []
    i = 0
    while i < len(units):
        start, end, _ = units[i]
        initial = tags.get((start, end))
        if contracted_doku_te(initial, units[i + 1:i + 4], tags):
            i += 3
            end = units[i][1]
        elif initial is not None and initial[0] == "動詞":
            previous = initial
            while i + 1 < len(units):
                next_start, next_end, _ = units[i + 1]
                current = tags.get((next_start, next_end))
                if not verb_ending(previous, current):
                    break
                i += 1
                end = next_end
                previous = current
                if current[0] == "助詞":
                    break
                if tuple(unit[2] for unit in units[i - 1:i + 3]) == POLITE_NEGATIVE_PAST:
                    copula = tags.get(units[i + 1][:2])
                    past = tags.get(units[i + 2][:2])
                    if (current[4] == "助動詞-ヌ" and copula is not None and past is not None
                            and copula[4] == "助動詞-デス" and past[4] == "助動詞-タ"):
                        i += 2
                        end = units[i][1]
                        break
        elif initial is not None and initial[4] == "助動詞-デス" and i + 1 < len(units):
            next_start, next_end, _ = units[i + 1]
            current = tags.get((next_start, next_end))
            if verb_ending(initial, current) and current[4] == "助動詞-タ":
                i += 1
                end = next_end
        output.append((start, end, text[start:end]))
        i += 1
    return output
