"""Generate missing modern godan potential verbs for the annotation dictionary."""

from functools import lru_cache
from importlib.metadata import version
import json
from mmap import ACCESS_READ, mmap
from pathlib import Path
from struct import unpack_from

from yomi_sudachi_core import excluded_headwords, lexicon_offsets

TEMPLATES = Path(__file__).resolve().parents[1] / "lexicon" / "registration-templates.json"
# Surface ending, reading ending, and the inflection class of the potential.
ENDINGS = {
    "う": ("ウ", "え", "エ", "ア"),
    "く": ("ク", "け", "ケ", "カ"),
    "ぐ": ("グ", "げ", "ゲ", "ガ"),
    "す": ("ス", "せ", "セ", "サ"),
    "つ": ("ツ", "て", "テ", "タ"),
    "ぬ": ("ヌ", "ね", "ネ", "ナ"),
    "ぶ": ("ブ", "べ", "ベ", "バ"),
    "む": ("ム", "め", "メ", "マ"),
    "る": ("ル", "れ", "レ", "ラ"),
}
TERMINAL = "終止形-一般"
# Derived forms compete in the lattice with the ordinary dictionary's entries.
GENERATED_COST_PENALTY = 2200
COMPETING_PARSE_PENALTY = 12000
# Keep the generated verb from taking over the food name きしめん.
LEMMA_COST_PENALTIES = {"きしめる": 12000}
PARTICLE_PREFIXES = frozenset("はもがとてでをにへのかや")


def encoded_length(data, offset):
    length = data[offset]
    if length & 0x80:
        return ((length & 0x7F) << 8) | data[offset + 1], offset + 2
    return length, offset + 1


def surfaces_for_pos(dictionary_path, pos_ids):
    """Read the surface and POS fields of a v2 system dictionary's word records."""
    with dictionary_path.open("rb") as stream, mmap(stream.fileno(), 0, access=ACCESS_READ) as data:
        _, _, ids_start, ids_size = lexicon_offsets(data)
        params_offset = ids_start + ids_size
        count, = unpack_from("<I", data, params_offset)
        # Word parameters are three i16 values per entry, followed by the
        # table of absolute word-info offsets (one u32 per entry).
        info_offsets = params_offset + 4 + 6 * count
        for index in range(count):
            offset, = unpack_from("<I", data, info_offsets + 4 * index)
            length, surface_start = encoded_length(data, offset)
            surface_end = surface_start + 2 * length
            _, pos_offset = encoded_length(data, surface_end)
            pos, = unpack_from("<H", data, pos_offset)
            if pos in pos_ids:
                yield data[surface_start:surface_end].decode("utf-16-le")


def godan(pos):
    return pos[0] == "動詞" and pos[4].startswith("五段-") and pos[5] == TERMINAL


@lru_cache(maxsize=1)
def core_godan(system):
    from sudachipy import Dictionary

    dictionary = Dictionary(dict=str(system))
    pos_ids = set()
    pos_id = 0
    while (pos := dictionary.pos_of(pos_id)) is not None:
        if godan(pos):
            pos_ids.add(pos_id)
        pos_id += 1
    surfaces = set(surfaces_for_pos(system, pos_ids))
    # Use lookup to respect the system dictionary's excluded lookup keys.
    return {(surface, morph.reading_form()) for surface in surfaces
            for morph in dictionary.lookup(surface) if godan(morph.part_of_speech())}


def has_regular_auxiliary_parse(lemma, tokenizer, mode):
    words = tokenizer.tokenize(lemma, mode)
    if len(words) < 2:
        return False
    head, auxiliary = words[len(words) - 2], words[len(words) - 1]
    pos = head.part_of_speech()
    return (auxiliary.part_of_speech()[0] == "助動詞"
            and auxiliary.dictionary_form() in {"れる", "られる", "せる", "させる"}
            and pos[0] in {"動詞", "助動詞"}
            and pos[5].startswith(("未然形", "連用形")))


def inflection_penalty(surface, suffix, dictionary):
    if suffix == "ん":
        return COMPETING_PARSE_PENALTY
    remainder = dictionary.lookup(surface[1:])
    remainder_pos = {m.part_of_speech()[0] for m in remainder}
    # Short kana prefixes can also be particles, as in も｜とれる.
    if "ぁ" <= surface[0] <= "ゖ" and remainder_pos:
        if surface[0] in PARTICLE_PREFIXES or "代名詞" in remainder_pos:
            return COMPETING_PARSE_PENALTY
    # Bare stems can collide with noun uses or phrases such as 極｜まれ.
    if not suffix and ("形状詞" in remainder_pos
                       or any(m.part_of_speech()[0] == "名詞" for m in dictionary.lookup(surface))):
        return COMPETING_PARSE_PENALTY
    return 0


def potential_rows(system, reviewed):
    from sudachipy import Dictionary, SplitMode

    templates = json.loads(TEMPLATES.read_bytes())
    if templates["core"] != version("SudachiDict-core"):
        raise ValueError("Potential templates require their pinned Sudachi core version")
    paradigms = templates["templates"]
    dictionary = Dictionary(dict=str(system))
    tokenizer = dictionary.create()
    bases = core_godan(system) | {(row["surface"], row["reading"]) for row in reviewed
                                   if godan(row["sudachi"]["pos"])}
    reviewed_lemmas = {
        row["surface"] for row in reviewed
        if row["sudachi"]["pos"][0] == "動詞"
        and row["sudachi"]["pos"][4].startswith("下一段-")
        and row["sudachi"]["pos"][5] == TERMINAL
    }
    generated = set()
    for surface, reading in sorted(bases):
        if not reading or (ending := ENDINGS.get(surface[-1:])) is None:
            continue
        base_kana, kana, katakana, row = ending
        if not reading.endswith(base_kana):
            continue
        stem, reading_stem = surface[:-1] + kana, reading[:-1] + katakana
        lemma, lexical_reading = stem + "る", reading_stem + "ル"
        pair = lemma, lexical_reading
        if lemma in excluded_headwords() or lemma in reviewed_lemmas or pair in generated:
            continue
        if any(m.part_of_speech()[0] == "動詞"
               and m.part_of_speech()[4].startswith("下一段-")
               and m.dictionary_form() == lemma
               for m in dictionary.lookup(lemma)):
            continue
        generated.add(pair)
        penalty = GENERATED_COST_PENALTY + LEMMA_COST_PENALTIES.get(lemma, 0)
        # Prefer a productive passive or causative where Sudachi already
        # recognizes one. The potential stays available as another candidate.
        short_kana = len(surface) == 2 and all("ぁ" <= character <= "ゖ" for character in surface)
        if short_kana or has_regular_auxiliary_parse(lemma, tokenizer, SplitMode.B):
            penalty += COMPETING_PARSE_PENALTY
        pos = ["動詞", "一般", "*", "*", f"下一段-{row}行"]
        paradigm = paradigms["/".join([*pos, TERMINAL])]["rows"]
        for suffix, kana_suffix, form, left, right, cost in paradigm:
            inflected = stem + suffix
            if inflected in excluded_headwords():
                continue
            cost += penalty + inflection_penalty(inflected, suffix, dictionary)
            spec = dict(connection=left, right_connection=right, cost=min(cost, 32767), pos=[*pos, form])
            if form != TERMINAL:
                spec.update(normalized=lemma, dictionary_form=[lemma, lexical_reading])
            yield dict(surface=inflected, reading=reading_stem + kana_suffix, sudachi=spec)
