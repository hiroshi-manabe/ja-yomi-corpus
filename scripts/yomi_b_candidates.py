"""Reviewed B entries and the allowed first-use partitions for provisional ones."""

import csv
from functools import lru_cache
import json
from pathlib import Path
from unicodedata import normalize

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "lexicon/sudachi-reviewed-b.tsv"
STATE = ROOT / "local-data/review-import/state.json"
TEMPLATES = SOURCE.with_name("registration-templates.json")


# Additional costs for specific competing forms found by replaying corpus text.
# Charging the inflected surface keeps the other forms of its lemma available.
COMPETING_FORM_COSTS = {
    ("配っ", "アシラッ"): 3500,     # 気を配った
    ("突出し", "ツキダシ"): 5000,   # 突出している
    ("本意な", "ホイナ"): 3500,     # 不本意な
    ("目付け", "メッケ"): 6500,     # お目付け役
    ("面倒", "メンド"): 6500,       # 面倒さ
    ("肘張ら", "ヒジバラ"): 3500,   # 肩肘張らず
    ("馬肥", "ウマゴヤシ"): 6500,   # 馬肥ゆる
    ("人名簿", "ジンメイボ"): 5000, # 選挙人名簿
    ("火山灰土", "カザンバイド"): 3500,  # 火山灰土壌
    ("合物", "アイモノ"): 1000,     # 化合物
    ("処か", "ドコロカ"): 1500,     # 何処か
    ("電子対", "デンシツイ"): 2000, # 電子対空砲火
    ("熊野詣", "クマノモウデ"): 1500,  # 熊野詣で
    ("最南", "サイナン"): 1500,     # 最南端
    ("耳炎", "ジエン"): 1000,       # 中耳炎
}


def lookup_key(surface):
    return normalize("NFKC", surface.lower())


@lru_cache(maxsize=1)
def entries():
    result = {}
    with SOURCE.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            key = row["surface"], row["reading"]
            parts = tuple(zip(row["units"].split("/"), row["unit_readings"].split("/"), strict=True))
            pos = row["pos"].split("/")
            if (key in result or not all(s and r for s, r in parts) or len(pos) != 6
                    or tuple(map("".join, zip(*parts))) != key):
                raise ValueError(f"Invalid or duplicate reviewed B entry {key}")
            result[key] = parts, pos
    return result


@lru_cache(maxsize=1)
def _forms():
    """Inflection affects the last component only. Explicit headwords take precedence."""
    templates = json.loads(TEMPLATES.read_bytes())["templates"]
    parts_by_form, lemmas = {}, {}
    for pair, (parts, pos) in entries().items():
        if len(parts) == 1:
            continue
        surface, reading = pair
        parts_by_form[pair] = parts
        suffixes = templates["/".join(pos)]["rows"] if pos[-1] == "終止形-一般" else ()
        for suffix, kana, *_ in suffixes:
            form = surface[:-1] + suffix, reading[:-1] + kana
            if form in entries():
                continue
            s, r = parts[-1]
            last = s[:-1] + suffix, r[:-1] + kana
            if not all(last):
                raise ValueError(f"Empty final component for {form}")
            parts_by_form[form] = (*parts[:-1], last)
            lemmas[form] = pair
        normalized = lookup_key(surface)
        if normalized != surface and len(normalized) == len(surface):
            alias = normalized, reading
            parts_by_form[alias] = tuple((lookup_key(s), r) for s, r in parts)
            lemmas[alias] = pair
    return parts_by_form, lemmas


def provisional_b_forms():
    return _forms()[0]


def _form(surface, reading):
    pair = surface, reading
    if pair in provisional_b_forms():
        return pair
    normalized = lookup_key(surface)
    return (normalized, reading) if len(normalized) == len(surface) else pair


def _resurface(surface, parts):
    offset = 0
    for s, r in parts:
        yield surface[offset:offset + len(s)], r
        offset += len(s)


def provisional_b_parts(surface, reading):
    form = _form(surface, reading)
    parts = provisional_b_forms().get(form, ())
    return parts if surface == form[0] else tuple(_resurface(surface, parts))


def b_key(surface, reading):
    form = _form(surface, reading)
    return "\t".join(_forms()[1].get(form, form))


@lru_cache(maxsize=1)
def _read_state(path, modified):
    return json.loads(path.read_bytes())


def b_decisions(state=None):
    if state is None:
        state = _read_state(STATE, STATE.stat().st_mtime_ns) if STATE.is_file() else {}
    return state.get("provisional_b_decisions", {})


def _regroup(source, selected, target):
    """Map a subset of the proposed boundaries between a lemma and its actual form."""
    if not source or not selected:
        raise ValueError("Missing provisional B components")
    result = []
    i = 0
    for part in selected:
        start = i
        s, r = "", ""
        while i < len(source) and len(s) < len(part[0]):
            s += source[i][0]
            r += source[i][1]
            i += 1
        if start == i or (s, r) != tuple(part):
            raise ValueError(f"Invalid provisional B partition {selected}")
        result.append(list(map("".join, zip(*target[start:i]))))
    if i != len(source):
        raise ValueError(f"Incomplete provisional B partition {selected}")
    return result


def b_decision(surface, reading, parts):
    key = b_key(surface, reading)
    canonical = provisional_b_forms().get(tuple(key.split("\t")))
    return key, _regroup(provisional_b_parts(surface, reading), parts, canonical)


def b_partition(surface, reading, decisions):
    if not decisions:
        return None
    key = b_key(surface, reading)
    if key not in decisions:
        return None
    canonical = provisional_b_forms().get(tuple(key.split("\t")))
    return _regroup(canonical, decisions[key], provisional_b_parts(surface, reading))


def register_b_entries(rows, system, templates):
    """Reuse identical entries. Keep alternative readings available at a higher cost."""
    from sudachipy import Dictionary
    from yomi_dictionary_registration import template_rows
    from yomi_sudachi_core import excluded_headwords

    dictionary = Dictionary(dict=str(system))
    existing = {(row["surface"], row["reading"]) for row in rows}
    seen = set()
    for (surface, reading), (_, pos) in entries().items():
        secondary = surface in seen
        seen.add(surface)
        # Issue proposals fold Latin variants. The B table needs literal headwords
        # as well as the normalized keys that Sudachi uses during tokenization.
        for word in dict.fromkeys((surface, lookup_key(surface))):
            if (word, reading) in existing or word in excluded_headwords():
                continue
            matches = dictionary.lookup(word)
            if any(m.reading_form() == reading for m in matches):
                continue
            forms = template_rows({"lemma": word, "reading": reading}, pos, templates)
            if forms is None:
                raise ValueError(f"No Sudachi inflection template for {word} ({reading})")
            # Avoid replacing an existing reading just by adding a new variant.
            penalty = 4500 if secondary or matches else 0
            for row in forms:
                spec = row["sudachi"]
                extra = COMPETING_FORM_COSTS.get((row["surface"], row["reading"]), 0)
                spec["cost"] = min(32767, spec["cost"] + penalty + extra)
            rows.extend(forms)
            existing.add((word, reading))


def apply_splits(rows, system, decisions):
    from mmap import ACCESS_READ, mmap
    from struct import unpack_from
    from sudachipy import Dictionary
    from yomi_sudachi_core import lexicon_offsets

    dictionary = Dictionary(dict=str(system))

    # Override an existing core analysis with the same connections and a one-point
    # preference. Other readings and unrelated dictionary IDs stay unchanged.
    with system.open("rb") as stream, mmap(stream.fileno(), 0, access=ACCESS_READ) as data:
        _, _, start, size = lexicon_offsets(data)
        for surface, reading in provisional_b_forms():
            if b_key(surface, reading) not in decisions:
                continue
            for morph in dictionary.lookup(surface):
                if morph.reading_form() != reading:
                    continue
                left, right, cost = unpack_from("<hhh", data, start + size + 4 + 6 * morph.word_id())
                spec = dict(connection=left, right_connection=right, pos=list(morph.part_of_speech()),
                            cost=max(-32767, cost - 1), normalized=morph.normalized_form())
                rows.append(dict(surface=surface, reading=reading, sudachi=spec))

    # A negative left ID makes a split component available by word ID only.
    # Registering it independently could affect unrelated sentences.
    components = {}
    for row in rows:
        pair = row["surface"], row["reading"]
        parts = row["sudachi"].get("reviewed_parts")
        if not parts and pair in provisional_b_forms():
            parts = b_partition(*pair, decisions)
        if not parts or len(parts) < 2:
            continue
        ids = []
        for i, (word, kana) in enumerate(parts):
            if i == len(parts) - 1 and row["sudachi"]["pos"][0] in {"動詞", "形容詞"}:
                pos = row["sudachi"]["pos"]
            else:
                pos = next((m.part_of_speech() for m in dictionary.lookup(word) if m.reading_form() == kana),
                           ("名詞", "普通名詞", "一般", "*", "*", "*"))
            key = word, kana, tuple(pos)
            if key not in components:
                components[key] = f"U{len(rows) + len(components)}"
            ids.append(components[key])
        row["sudachi"]["b_split"] = "/".join(ids)
    for word, kana, pos in components:
        rows.append(dict(surface=word, reading=kana, sudachi=dict(connection=-1, right_connection=0, cost=0, pos=pos)))
