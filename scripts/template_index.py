"""Disk-backed, corpus-wide evidence for passages differing only in geographic slots.

Ingest after privacy screening, supplying immutable source coordinates (e.g. row:fragment).
Finish indexing the intended corpus before filtering it in a second pass. For parallel
workers, merge their databases; for bounded storage volumes, route signatures by
partition_for() and keep a separate database for each partition.
"""

import hashlib
import json
import re
import sqlite3
import struct
import unicodedata
from contextlib import closing, contextmanager
from functools import lru_cache
from pathlib import Path

from locality_templates import GEO_CONTEXT, REGIONS, _gazetteer, _place_spans


NAMES_FILE = Path(__file__).with_name("jp_municipalities.txt")
WIDTH_RUN = re.compile(r"[\uff01-\uffef]+")
FUNCTION_WORDS = re.compile(r"(?:の|は|が|を|に|へ|で|と|も|から|まで|より|だ|です|でした|である|だった)+")
SCHEMA = "place-substitution-2"


@lru_cache(maxsize=1)
def _place_hierarchy():
    """Map spellings and administrative paths to sets of stable gazetteer IDs."""
    labels = {}
    ids = {}

    def add(path, names):
        number = ids.setdefault(path, len(ids))
        for name in names:
            labels.setdefault(name, set()).add(number)

    for region in sorted(REGIONS):
        add((region,), [(region,)])
    prefecture = ""
    for raw in NAMES_FILE.read_text(encoding="utf-8").splitlines():
        if not raw or raw.startswith("#"):
            continue
        if raw.startswith("["):
            prefecture = raw[1:-1]
            spellings = [(prefecture,)]
            if prefecture != "北海道":
                spellings.append((prefecture[:-1],))
            add((prefecture,), spellings)
            continue
        parts = raw.split()
        city = parts[0]
        city_path = (prefecture, city)
        add(city_path, [(city,), (prefecture, city)])
        if len(parts) == 2:
            ward = parts[1]
            add(city_path, [(city[:-1],)])
            add((prefecture, city, ward), [
                (ward,), (city, ward), (prefecture, ward), (prefecture, city, ward)
            ])
    ancestors = {number: frozenset(ids[path[:length]] for length in range(1, len(path)))
                 for path, number in ids.items()}
    regions = frozenset(ids[(region,)] for region in REGIONS)
    return labels, ancestors, regions


def _normalize(text):
    # Fold only full/half-width characters; e.g. ① and 1 remain different.
    text = WIDTH_RUN.sub(lambda match: unicodedata.normalize("NFKC", match[0]), text)
    return " ".join(unicodedata.normalize("NFC", text).split())


def _trie_pattern(words):
    """Factor shared prefixes and collect terminal letters into character classes."""
    root = {}
    for word in sorted(words):
        node = root
        for ch in word:
            node = node.setdefault(ch, {})
        node[""] = None

    def render(node):
        branches = {}
        for ch, child in node.items():
            if ch:
                branches.setdefault(render(child), []).append(re.escape(ch))
        choices = []
        for suffix, letters in branches.items():
            prefix = letters[0] if len(letters) == 1 else "[" + "".join(letters) + "]"
            choices.append(prefix + suffix)
        body = "|".join(choices)
        if not body:
            return ""
        if "" in node:
            return "(?:" + body + ")?"
        return "(?:" + body + ")" if len(choices) > 1 else body

    return render(root)


@lru_cache(maxsize=1)
def _document_filter():
    full, bare, _ = _gazetteer()
    # Municipal names usually end in one of 市区町村. Searching suffix-first
    # avoids large families of names beginning with common ideographs.
    return re.compile(_trie_pattern(word[::-1] for word in (full | bare)))


@lru_cache(maxsize=1)
def _native_matchers():
    try:
        from ahocorasick_rs import AhoCorasick, Implementation
    except ImportError:
        return None
    full, bare, _ = _gazetteer()
    names = tuple(sorted(full | bare))
    actual = AhoCorasick(names, implementation=Implementation.DFA)
    possible = AhoCorasick(sorted((full | bare) | _normalization_sentinels()), implementation=Implementation.DFA)
    return names, actual, possible


def may_contain_place(text):
    """Fast exclusion before sentence splitting. True includes ambiguous bare matches."""
    if text.isascii():
        return False
    native = _native_matchers()
    if native is not None:
        return bool(native[2].find_matches_as_indexes(text))
    pattern = _document_filter()
    if pattern.search(text[::-1]):
        return True
    # Whitespace folding cannot introduce a name (the dictionary has no spaces).
    # Retry only when width folding or canonical composition might change the text.
    if not WIDTH_RUN.search(text) and unicodedata.is_normalized("NFC", text):
        return False
    return pattern.search(_normalize(text)[::-1]) is not None


@lru_cache(maxsize=1)
def _normalization_sentinels():
    full, bare, _ = _gazetteer()
    # Include inputs that may normalize to a gazetteer letter or to a component
    # of a decomposed letter, so Arrow can safely overselect without depending on
    # its ICU normalization tables matching the Python Unicode version.
    letters = set("".join(full | bare))
    components = {ch for letter in letters for ch in unicodedata.normalize("NFD", letter)[1:]}
    triggers = set(components)
    target_letters = letters | components
    for number in range(0x110000):
        ch = chr(number)
        if not unicodedata.decomposition(ch):
            continue
        form = "NFKC" if 0xFF01 <= number <= 0xFFEF else "NFC"
        normalized = unicodedata.normalize(form, ch)
        if normalized != ch and not target_letters.isdisjoint(normalized):
            triggers.add(ch)
    return triggers


@lru_cache(maxsize=1)
def _arrow_pattern():
    triggers = "".join(re.escape(ch) for ch in sorted(_normalization_sentinels()))
    return _document_filter().pattern + "|[" + triggers + "]"


def place_candidate_mask(texts):
    """Return an Arrow boolean mask for possible places; null input maps to false."""
    import pyarrow.compute as pc

    # RE2 is substantially faster on the names' shared administrative suffixes.
    return pc.fill_null(pc.match_substring_regex(pc.utf8_reverse(texts), _arrow_pattern()), False)


def _signature_spans(text):
    native = _native_matchers()
    if native is None:
        return list(_place_spans(text))
    names, actual, _ = native
    full, _, _ = _gazetteer()
    hits = [(start, end) for which, start, end in actual.find_matches_as_indexes(text, overlapping=True)
            if names[which] in full or GEO_CONTEXT.match(text, end)]
    ordered = []
    previous_end = 0
    for start, end in sorted(hits, key=lambda pair: (pair[0], -pair[1])):
        if start >= previous_end:
            ordered.append((start, end))
            previous_end = end
    return ordered


def template_signature(text):
    """Return (non-place fingerprint, encoded identity sets) or None for no usable slot."""
    if text.isascii():
        return None
    text = _normalize(text)
    spans = _signature_spans(text)
    if not spans:
        return None
    labels, _, _ = _place_hierarchy()
    words = [text[start:end] for start, end in spans]
    pieces = []
    slots = []
    prior_end = 0
    i = 0
    while i < len(spans):
        end = i + 1
        # A qualified name, e.g. 北海道札幌市北区, denotes a single location.
        while (end < len(spans) and end < i + 3
               and not text[spans[end - 1][1]:spans[end][0]].strip()
               and tuple(words[i:end + 1]) in labels):
            end += 1
        pieces.append(text[prior_end:spans[i][0]])
        slots.append(sorted(labels[tuple(words[i:end])]))
        prior_end = spans[end - 1][1]
        i = end
    pieces.append(text[prior_end:])
    content = "".join(char for piece in pieces for char in piece if char.isalnum())
    if len(content) < 2 or FUNCTION_WORDS.fullmatch(content):
        return None
    shape = hashlib.blake2b(digest_size=20)
    for piece in pieces:
        data = piece.encode("utf-8")
        shape.update(struct.pack(">I", len(data)))
        shape.update(data)
    variant = json.dumps(slots, separators=(",", ":")).encode("ascii")
    return shape.digest(), variant


def partition_for(signature, count):
    """Route the same skeleton from any source to the same one of count partitions."""
    if count < 1:
        raise ValueError("partition count must be positive")
    return int.from_bytes(signature[0][:8], "big") % count


@lru_cache(maxsize=16384)
def _decode(variant):
    return tuple(frozenset(ids) for ids in json.loads(variant))


def _different(a, b):
    if a == b:
        return False
    _, ancestors, regions = _place_hierarchy()
    for first, second in zip(_decode(a), _decode(b), strict=True):
        # Grouping by ancestor intersection alone would conflate sibling cities.
        # Require every possible place on one side to be distinct from and
        # outside every possible place on the other. Broad regional names may
        # overlap and are insufficient evidence in the changed slot.
        if not first.isdisjoint(second) or not regions.isdisjoint(first | second):
            continue
        if all(left not in ancestors[right] and right not in ancestors[left]
               for left in first for right in second):
            return True
    return False


class TemplateIndex:
    """Index of witnessed place substitutions; no sentence surfaces are stored."""

    def __init__(self, path, *, corpus_id, read_only=False):
        if not corpus_id:
            raise ValueError("A pinned corpus_id is required")
        if read_only:
            self.db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=60)
        else:
            self.db = sqlite3.connect(path, timeout=60)
        self.metadata = {
            "corpus": corpus_id,
            "schema": SCHEMA,
            "unicode": unicodedata.unidata_version,
            "gazetteer": hashlib.sha256(NAMES_FILE.read_bytes()).hexdigest(),
        }
        try:
            if not read_only:
                with self._transaction():
                    self.db.execute("CREATE TABLE IF NOT EXISTS metadata (name TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID")
                    if not self.db.execute("SELECT 1 FROM metadata LIMIT 1").fetchone():
                        self.db.executemany("INSERT INTO metadata VALUES (?, ?)", self.metadata.items())
                    self._check(self.db)
                    self.db.execute("""CREATE TABLE IF NOT EXISTS pending (
                        shape BLOB, variant BLOB, occurrence TEXT,
                        PRIMARY KEY(shape, variant, occurrence)) WITHOUT ROWID""")
                    self.db.execute("""CREATE TABLE IF NOT EXISTS confirmed (
                        shape BLOB PRIMARY KEY, variant_a BLOB NOT NULL, occurrence_a TEXT NOT NULL,
                        variant_b BLOB NOT NULL, occurrence_b TEXT NOT NULL) WITHOUT ROWID""")
            else:
                self._check(self.db)
        except BaseException:
            self.close()
            raise

    def _check(self, connection):
        found = dict(connection.execute("SELECT name, value FROM metadata"))
        if found != self.metadata:
            raise ValueError("Incompatible corpus, normalization, gazetteer or index version")

    @contextmanager
    def _transaction(self):
        # Serialize writers before reading pending witnesses. A failed batch rolls back.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.db.close()

    def _observe(self, shape, variant, occurrence):
        if self.db.execute("SELECT 1 FROM confirmed WHERE shape=?", (shape,)).fetchone():
            return
        duplicate_locations = 0
        for previous, source in self.db.execute(
                "SELECT variant, occurrence FROM pending WHERE shape=?", (shape,)):
            if previous == variant:
                if source == occurrence:
                    return
                duplicate_locations += 1
            elif source != occurrence and _different(previous, variant):
                self.db.execute("INSERT INTO confirmed VALUES (?, ?, ?, ?, ?)",
                                (shape, previous, source, variant, occurrence))
                self.db.execute("DELETE FROM pending WHERE shape=?", (shape,))
                return
        # Two coordinates suffice for this variant: at least one differs from any
        # particular future coordinate. Preserve ambiguous variants until resolved.
        if duplicate_locations < 2:
            self.db.execute("INSERT INTO pending VALUES (?, ?, ?)", (shape, variant, occurrence))

    def ingest_signatures(self, observations, *, wanted=None):
        """Commit a batch of (coordinate, signature) pairs atomically. None is ignored."""
        with self._transaction():
            for coordinate, signature in observations:
                if signature is not None and (wanted is None or signature[0] in wanted):
                    if not isinstance(coordinate, str) or not coordinate:
                        raise ValueError("Each occurrence requires a nonempty string coordinate")
                    self._observe(*signature, coordinate)

    def ingest(self, observations, *, wanted=None):
        """Ingest (immutable coordinate, original text) pairs without retaining text."""
        self.ingest_signatures(((coord, template_signature(text)) for coord, text in observations), wanted=wanted)

    def __contains__(self, shape):
        """Use a first-pass index as the disk-backed set of wanted skeleton digests."""
        row = self.db.execute(
            "SELECT 1 FROM confirmed WHERE shape=? UNION ALL SELECT 1 FROM pending WHERE shape=? LIMIT 1",
            (shape, shape)).fetchone()
        return row is not None

    def merge_from(self, path):
        """Union independently built source-shard evidence, including singleton families."""
        main_file = self.db.execute("PRAGMA database_list").fetchone()[2]
        if main_file and Path(path).samefile(main_file):
            return
        uri = Path(path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=60)) as other:
            other.execute("BEGIN")
            self._check(other)
            with self._transaction():
                for shape, a, src_a, b, src_b in other.execute("SELECT * FROM confirmed"):
                    self.db.execute("INSERT OR IGNORE INTO confirmed VALUES (?, ?, ?, ?, ?)",
                                    (shape, a, src_a, b, src_b))
                    self.db.execute("DELETE FROM pending WHERE shape=?", (shape,))
                for shape, variant, occurrence in other.execute("SELECT * FROM pending"):
                    self._observe(shape, variant, occurrence)

    def witness_coordinates(self, signature):
        """Return two different verified source coordinates for a confirmed skeleton."""
        if signature is None:
            return None
        return self.db.execute("SELECT occurrence_a, occurrence_b FROM confirmed WHERE shape=?",
                               (signature[0],)).fetchone()

    def is_template(self, text):
        return self.witness_coordinates(template_signature(text)) is not None

    def stats(self):
        confirmed, = self.db.execute("SELECT COUNT(*) FROM confirmed").fetchone()
        pending, = self.db.execute("SELECT COUNT(DISTINCT shape) FROM pending").fetchone()
        return {"confirmed_families": confirmed, "pending_families": pending}
