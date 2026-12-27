"""Build the annotation Sudachi core with local lookup and cost adjustments."""

from functools import lru_cache
from hashlib import file_digest, sha256
from importlib.resources import files
from mmap import mmap
from pathlib import Path
from shutil import copyfile
from struct import pack_into, unpack_from
from tempfile import TemporaryDirectory

EXCLUSIONS = Path(__file__).resolve().parents[1] / "lexicon" / "sudachi-excluded-headwords.txt"
READING_CORRECTIONS = EXCLUSIONS.with_name("sudachi-reading-corrections.tsv")
COST_ADJUSTMENTS = EXCLUSIONS.with_name("sudachi-cost-adjustments.tsv")
B_UNIT_OVERRIDES = EXCLUSIONS.with_name("sudachi-b-unit-overrides.tsv")
SYSTEM_DICTIONARY_V2 = 0xCE9F011A92394434
HEADER_SIZE = 272
RECOMMENDATION_FORMS = ("おすすめ", "お勧め", "お薦め", "お奨め")
RECOMMENDATION_COST_REDUCTION = 2500


@lru_cache(maxsize=1)
def excluded_headwords():
    return frozenset(w for line in EXCLUSIONS.read_text(encoding="utf-8").splitlines()
                     if (w := line.strip()) and not w.startswith("#"))


@lru_cache(maxsize=1)
def system_reading_corrections():
    corrections = {}
    for line in READING_CORRECTIONS.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        surface, original, replacement = line.split("\t")
        corrections[surface, original] = replacement
    return corrections


def length_prefix(data, offset):
    length = data[offset]
    if length < 128:
        return length, offset + 1
    return ((length & 0x7F) << 8) | data[offset + 1], offset + 2


def utf16_span(data, offset):
    length, start = length_prefix(data, offset)
    return start, start + length * 2


def reading_offset(data, offset):
    _, end = utf16_span(data, offset)
    _, cursor = length_prefix(data, end)
    _, end = utf16_span(data, cursor + 2)
    return end + 4


def patch_b_splits(data, dictionary, params_start, overrides):
    from sudachipy import SplitMode

    count, = unpack_from("<I", data, params_start - 4)
    info_table = params_start + 6 * count
    for surface, reading in overrides:
        for entry in dictionary.lookup(surface):
            if entry.surface() != surface or entry.reading_form() != reading:
                continue
            split = entry.split(SplitMode.B)
            if not split:
                continue
            slot = info_table + 4 * entry.word_id()
            offset, = unpack_from("<I", data, slot)
            end = (unpack_from("<I", data, slot + 4)[0]
                   if entry.word_id() + 1 < count else len(data))
            _, a_start = utf16_span(data, reading_offset(data, offset))
            b_start = a_start + 1 + 4 * data[a_start]
            split_size = 4 * len(split)
            if (data[b_start] != len(split) or b_start + 1 + split_size > end
                    or unpack_from(f"<{len(split)}I", data, b_start + 1)
                    != tuple(m.word_id() for m in split)):
                raise ValueError(f"Sudachi B split field disagrees for {surface}")
            # Keep the WordInfo record size and leave the A split intact.
            data[b_start:end] = b"\0" + data[b_start + 1 + split_size:end] + bytes(split_size)


# Use the core A components in B as well. Leave C and the original costs intact.
B_USE_A = {("各", word) for word in ("会社", "企業", "方面", "期間", "球団")} | {("日本", "初")}


def patch_word_info(data, dictionary, params_start):
    from sudachipy import SplitMode

    count, = unpack_from("<I", data, params_start - 4)
    info_table = params_start + 6 * count
    replacements = {}
    for (surface, original), replacement in system_reading_corrections().items():
        before = original.encode("utf-16-le")
        after = replacement.encode("utf-16-le")
        for entry in dictionary.lookup(surface):
            if entry.reading_form() != original:
                continue
            # The table points to absolute WordInfo offsets.
            slot = info_table + 4 * entry.word_id()
            offset, = unpack_from("<I", data, slot)
            length_at = reading_offset(data, offset)
            start, stop = utf16_span(data, length_at)
            if data[start:stop] != before:
                raise ValueError(f"Sudachi reading field disagrees for {surface}")
            if len(before) == len(after):
                data[start:stop] = after
                continue
            end = unpack_from("<I", data, slot + 4)[0] if entry.word_id() + 1 < count else len(data)
            length = len(after) // 2
            prefix = (bytes((length,)) if length < 128 else
                      bytes((0x80 | length >> 8, length & 0xFF)))
            replacements[slot] = data[offset:length_at] + prefix + after + data[stop:end]
    # A second split array grows the record, so relocate it just as for a longer reading.
    for expected in sorted(B_USE_A):
        surface = "".join(expected)
        for entry in dictionary.lookup(surface):
            parts = entry.split(SplitMode.A)
            if (entry.surface() != surface or entry.split(SplitMode.B)
                    or tuple(m.surface() for m in parts) != expected
                    or "".join(m.reading_form() for m in parts) != entry.reading_form()):
                continue
            slot = info_table + 4 * entry.word_id()
            offset, = unpack_from("<I", data, slot)
            end = unpack_from("<I", data, slot + 4)[0] if entry.word_id() + 1 < count else len(data)
            record = replacements.get(slot) or data[offset:end]
            _, a = utf16_span(record, reading_offset(record, 0))
            b = a + 1 + 4 * len(parts)
            if (record[a] != len(parts) or record[b] or
                    unpack_from(f"<{len(parts)}I", record, a + 1) != tuple(m.word_id() for m in parts)):
                raise ValueError(f"Unexpected Sudachi split fields for {surface}")
            replacements[slot] = record[:b] + record[a:b] + record[b + 1:]
    cursor = len(data)
    for slot, word_info in replacements.items():
        pack_into("<I", data, slot, cursor)
        cursor += len(word_info)
    return b"".join(replacements.values())


def lexicon_offsets(data):
    """Locate the double-array trie and the word-ID table after the grammar."""
    if unpack_from("<Q", data)[0] != SYSTEM_DICTIONARY_V2:
        raise ValueError("Expected a Sudachi version 2 system dictionary")
    pos_count, = unpack_from("<H", data, HEADER_SIZE)
    cursor = HEADER_SIZE + 2
    for _ in range(6 * pos_count):
        _, cursor = utf16_span(data, cursor)
    left, right = unpack_from("<HH", data, cursor)
    trie_start = cursor + 4 + 2 * left * right + 4
    trie_size, = unpack_from("<I", data, trie_start - 4)
    ids_start = trie_start + 4 * trie_size + 4
    ids_size, = unpack_from("<I", data, ids_start - 4)
    return trie_start, trie_size, ids_start, ids_size


def lookup_table_offset(data, offsets, key):
    trie_start, trie_size, ids_start, ids_size = offsets

    def node(index):
        if not 0 <= index < trie_size:
            raise ValueError("Invalid Sudachi trie offset")
        return unpack_from("<I", data, trie_start + 4 * index)[0]

    def child_offset(unit):
        return (unit >> 10) << ((unit & 0x200) >> 6)

    index = child_offset(node(0))
    for char in key.encode("utf-8"):
        unit = node(index ^ char)
        if unit & 0x800000FF != char:
            return None
        index ^= char ^ child_offset(unit)
    if not unit & 0x100:
        return None
    position = node(index) & 0x7FFFFFFF
    if position >= ids_size or position + 1 + 4 * data[ids_start + position] > ids_size:
        raise ValueError("Invalid Sudachi word-ID table offset")
    return ids_start + position


def adjust_cost(data, params_start, entry, delta):
    offset = params_start + 6 * entry.word_id() + 4
    cost, = unpack_from("<h", data, offset)
    pack_into("<h", data, offset, max(-32768, min(32767, cost + delta)))


def patch_costs(data, dictionary, params_start, b_overrides):
    from sudachipy import SplitMode

    for line in COST_ADJUSTMENTS.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        surface, reading, delta = line.split("\t")
        for entry in dictionary.lookup(surface):
            if (entry.surface() == surface and entry.reading_form() == reading
                    and ((surface, reading) in b_overrides or not entry.split(SplitMode.B))):
                adjust_cost(data, params_start, entry, int(delta))


@lru_cache(maxsize=1)
def annotation_system_dictionary(directory):
    from sudachipy import Dictionary

    original = Path(str(files("sudachidict_core").joinpath("resources", "system.dic")))
    with original.open("rb") as stream:
        version_key = file_digest(stream, "sha256").digest()
    revision = sha256(version_key + EXCLUSIONS.read_bytes() + READING_CORRECTIONS.read_bytes()
                      + COST_ADJUSTMENTS.read_bytes() + B_UNIT_OVERRIDES.read_bytes()
                      + Path(__file__).read_bytes()).hexdigest()[:20]
    destination = directory / f"sudachi-core-{revision}.dic"
    if destination.is_file():
        return destination
    dictionary = Dictionary(dict=str(original))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as temp:
        staged = Path(temp) / "system.dic"
        copyfile(original, staged)
        with staged.open("r+b") as stream, mmap(stream.fileno(), 0) as data:
            offsets = lexicon_offsets(data)
            _, _, ids_start, ids_size = offsets
            params_start = ids_start + ids_size + 4
            b_overrides = {
                tuple(line.split("\t"))
                for line in B_UNIT_OVERRIDES.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.startswith("#")
            }
            patch_b_splits(data, dictionary, params_start, b_overrides)
            appended = patch_word_info(data, dictionary, params_start)
            for surface in RECOMMENDATION_FORMS:
                for entry in dictionary.lookup(surface):
                    if entry.part_of_speech()[0] == "名詞" and entry.reading_form() == "オススメ":
                        adjust_cost(data, params_start, entry, -RECOMMENDATION_COST_REDUCTION)
            patch_costs(data, dictionary, params_start, b_overrides)
            for surface in sorted(excluded_headwords()):
                expected = {entry.word_id() for entry in dictionary.lookup(surface)}
                position = lookup_table_offset(data, offsets, surface)
                if position is None and not expected:
                    continue
                if position is None or not expected or set(unpack_from(
                        f"<{data[position]}I", data, position + 1)) != expected:
                    raise ValueError(f"Sudachi lookup index disagrees for {surface}")
                # Zero the count only. Word IDs, splits and connection costs elsewhere remain valid.
                data[position] = 0
        if appended:
            with staged.open("ab") as stream:
                stream.write(appended)
        staged.replace(destination)
    return destination
