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
SYSTEM_DICTIONARY_V2 = 0xCE9F011A92394434
HEADER_SIZE = 272
RECOMMENDATION_FORMS = ("おすすめ", "お勧め", "お薦め", "お奨め")
RECOMMENDATION_COST_REDUCTION = 2500


@lru_cache(maxsize=1)
def excluded_headwords():
    return frozenset(w for line in EXCLUSIONS.read_text(encoding="utf-8").splitlines()
                     if (w := line.strip()) and not w.startswith("#"))


def lexicon_offsets(data):
    """Locate the double-array trie and the word-ID table after the grammar."""
    if unpack_from("<Q", data)[0] != SYSTEM_DICTIONARY_V2:
        raise ValueError("Expected a Sudachi version 2 system dictionary")
    pos_count, = unpack_from("<H", data, HEADER_SIZE)
    cursor = HEADER_SIZE + 2
    for _ in range(6 * pos_count):
        length = data[cursor]
        cursor += 1
        if length & 0x80:
            length = ((length & 0x7F) << 8) | data[cursor]
            cursor += 1
        cursor += length * 2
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


@lru_cache(maxsize=1)
def annotation_system_dictionary(directory):
    from sudachipy import Dictionary

    original = Path(str(files("sudachidict_core").joinpath("resources", "system.dic")))
    with original.open("rb") as stream:
        version_key = file_digest(stream, "sha256").digest()
    revision = sha256(version_key + EXCLUSIONS.read_bytes() + Path(__file__).read_bytes()).hexdigest()[:20]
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
            for surface in RECOMMENDATION_FORMS:
                for entry in dictionary.lookup(surface):
                    if entry.part_of_speech()[0] == "名詞" and entry.reading_form() == "オススメ":
                        cost_offset = params_start + 6 * entry.word_id() + 4
                        cost, = unpack_from("<h", data, cost_offset)
                        pack_into("<h", data, cost_offset, cost - RECOMMENDATION_COST_REDUCTION)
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
        staged.replace(destination)
    return destination
