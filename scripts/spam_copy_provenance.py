"""Trace reused Japanese passage fragments to independent cached source pages."""

from collections import defaultdict
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from ahocorasick_rs import AhoCorasick

from spam_coverage_gate import PROMOTION
from spam_source_evidence import FIRSTHAND_CONTEXT, JAPANESE_AUTHORED_LINE, PERSONAL_VOICE
from word_salad_filter import normalize


CLAUSE = re.compile(r"[^。！？!?\r\n]+")
JAPANESE = re.compile(r"[ぁ-ゖァ-ヺ一-龯々]")
WORD_SEPARATORS = re.compile(r"\s+")
URL = re.compile(r"https?://[^\s<>「」『』）)]+")
CREDIT = re.compile(r"出典|引用元|原文|転載元|原著|原記事|翻訳元|配信元|提供元|転載許可|source[:：]"
                    r"|came from", re.I)
PUBLICATION_STAMP = re.compile(r"(?m)^\s*(?:記事提供|文・写真|執筆者|ライター|記者|著者|翻訳)[:：]")
SHOP_CUES = re.compile(r"商品番号|商品コード|最安価格|発売元|出品者|送料無料|メルカリ|在庫状況|即日融資|"
                       r"ランキング上位商品|公式サイトはこちら|価格比較|商品レビュー")
BLOG_HOST = re.compile(r"(?:\.hatenablog\.(?:com|jp)|\.hateblo\.jp|\.hatenadiary\.jp|"
                       r"\.blogspot\.(?:com|jp)|\.blog\.jp|\.livedoor\.blog|"
                       r"\.jimdofree\.com|\.muragon\.com|\.exblog\.jp)$")
BLOG_PATH = re.compile(r"^/(?:entry/[^/]+|\d{4}/\d{2}/[^/]+\.(?:html?|php)|"
                       r"archives/\d+\.html|\d{5,}/?$)")
HOSTED_ARTICLE = {
    "ameblo.jp": re.compile(r"^/[^/]+/entry-\d+\.html$"),
    "note.com": re.compile(r"^/[^/]+/n/n[0-9a-f]{8,}$"),
    "blog.goo.ne.jp": re.compile(r"^/[^/]+/e/[0-9a-f]{24,}$"),
}
DATED_PATH = re.compile(r"/(?:entry/)?(?:19|20)\d{2}[/_-]\d{1,2}[/_-]\d{1,2}(?:[/_-]|$)")
AUTHOR_HEADER = re.compile(r"(?m)^(?:執筆者|記者|取材・文|文・写真|著者|文|ライター)[:：][ \t]*"
                           r"([一-龯々ァ-ヺー]{2,12}(?:[ \t]+[一-龯々ァ-ヺー]{1,14})?)[ \t]*(?:$|\n)")
RECOVERY_AFFILIATE = re.compile(r"アフィリエイト広告|広告を掲載しています|無料登録はこちら|出会い系|キャッシング|"
                                r"公式サイト.{0,12}(?:こちら|コチラ)|検索結果|全商品|同梱区分")
ANCESTRAL_BLOG = re.compile(r"(?m)^(?:\d{4}[年/.-]\d{1,2}[月/.-]\d{1,2}日?).{0,25}$")
MAX_ANCHOR_DOCUMENTS = 24
ANCHOR_LENGTH = 22


def receipt():
    return {"sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "anchor_length": ANCHOR_LENGTH, "max_anchor_documents": MAX_ANCHOR_DOCUMENTS}


def hostname(url):
    try:
        return (urlsplit(url).hostname or "").lower().removeprefix("www.").rstrip(".")
    except ValueError:
        return ""


def owner(host):
    # On hosted publishing platforms each subdomain can represent a separate author.
    from register_audit import name_of_site

    if BLOG_HOST.search(host) or host.endswith((".exblog.jp", ".web.app", ".firebaseapp.com", ".fc2.com")):
        return host
    return name_of_site(host)


def compact(text):
    return WORD_SEPARATORS.sub("", normalize(text))


def clauses(text):
    for match in CLAUSE.finditer(text):
        value = compact(match[0])
        if 37 <= len(value) <= 220 and len(JAPANESE.findall(value)) >= 24:
            yield match.start(), match.end(), value


def evenly_sample(parts, count):
    if len(parts) <= count:
        return parts
    return [parts[i * (len(parts) - 1) // (count - 1)] for i in range(count)]


def anchors_for(value, partial):
    last = len(value) - ANCHOR_LENGTH
    offsets = sorted({last // 4, last // 2, 3 * last // 4}) if partial else [last // 2]
    return [(value[start:start + ANCHOR_LENGTH], start) for start in offsets]


def matching_start(text, start, surface, offset, partial):
    if start >= offset and text.startswith(surface, start - offset):
        return start - offset
    if not partial:
        return None
    right = ANCHOR_LENGTH
    while offset + right < len(surface) and start + right < len(text):
        if text[start + right] != surface[offset + right]:
            break
        right += 1
    left = 0
    while left < min(start, offset) and text[start - left - 1] == surface[offset - left - 1]:
        left += 1
    if left + right >= max(36, len(surface) * .58):
        return start - left
    return None


@dataclass
class Peer:
    row: int
    url: str
    spans: dict = field(default_factory=dict)


class CopyIndex:
    """Index candidate anchors; scan reference bodies without storing them in memory."""

    def __init__(self, targets, max_clauses=36, *, partial=False):
        if max_clauses < 2:
            raise ValueError("At least two clauses are required for cross-page comparison")
        self.targets = targets
        self.partial = partial
        self.reference_rows = 0
        self.hosts = {row: owner(hostname(record["url"])) for row, record in targets.items()}
        self.samples = {}
        anchors = defaultdict(list)
        for row, record in targets.items():
            sampled = evenly_sample(list(clauses(record["text"])), max_clauses)
            self.samples[row] = sampled
            for low, high, surface in sampled:
                for seed, offset in anchors_for(surface, partial):
                    anchors[seed].append((row, low, high, surface, offset))
        anchors = {seed: hits for seed, hits in anchors.items() if len(hits) <= MAX_ANCHOR_DOCUMENTS}
        self.anchors = list(anchors.values())
        self.matcher = AhoCorasick(list(anchors)) if anchors else None

    def match(self, references):
        if self.matcher is None:
            return {}
        observed = defaultdict(dict)
        frequency = [0] * len(self.anchors)
        seen_reference = set()
        for row, record in references:
            if row in seen_reference:
                continue
            seen_reference.add(row)
            url = record["url"]
            source = owner(hostname(url))
            if not source:
                continue
            text = compact(record["text"])
            seeds = set()
            for key, start, _ in self.matcher.find_matches_as_indexes(text, overlapping=True):
                if frequency[key] >= MAX_ANCHOR_DOCUMENTS:
                    continue
                seeds.add(key)
                for target, low, high, surface, offset in self.anchors[key]:
                    if row == target or source == self.hosts[target]:
                        continue
                    if (matched := matching_start(text, start, surface, offset, self.partial)) is not None:
                        peer = observed[target].setdefault(row, Peer(row, url))
                        exact = matched == start - offset and text.startswith(surface, matched)
                        old = peer.spans.get((low, high))
                        if old is None or exact and not old[2]:
                            peer.spans[(low, high)] = matched, key, exact
            for key in seeds:
                frequency[key] += 1
        self.reference_rows = len(seen_reference)
        results = {}
        for row, matches in observed.items():
            peers = []
            for hit in matches.values():
                supported = sorted((span, offset, exact) for span, (offset, key, exact) in hit.spans.items()
                                   if frequency[key] < MAX_ANCHOR_DOCUMENTS)
                ordered = []
                for span, offset, exact in supported:
                    if not ordered or offset > ordered[-1][1]:
                        ordered.append((span, offset, exact))
                spans = [span for span, _, _ in ordered]
                if len(spans) >= 2 and sum(end - start for start, end in spans) >= 100:
                    peers.append({"row": hit.row, "url": hit.url, "spans": spans,
                                  "exact_spans": [span for span, _, exact in ordered if exact]})
            if peers:
                results[row] = sorted(peers, key=lambda peer: (-len(peer["spans"]), peer["row"]))[:12]
        return results


def credited_hosts(text):
    return {owner(hostname(url)) for line in text.splitlines() if CREDIT.search(line)
            for url in URL.findall(line) if hostname(url)}


def uncredited_blocks(record, peers):
    credit = credited_hosts(record["text"])
    return [peer for peer in peers if owner(hostname(peer["url"])) not in credit]


def copy_decision(record, peers, sample_count):
    """Distinguish a coherent single-source copy from non-overlapping copied blocks."""
    text = record["text"]
    uncredited = uncredited_blocks(record, peers)
    strong = [p for p in uncredited if len(p["spans"]) >= 3]
    primary = strong[0] if strong else None
    for i, first in enumerate(strong):
        first_spans = set(map(tuple, first["spans"]))
        for second in strong[i + 1:]:
            if owner(hostname(first["url"])) == owner(hostname(second["url"])):
                continue
            second_spans = set(map(tuple, second["spans"]))
            # Parallel copies of one article have overlapping clauses.
            if len(first_spans & second_spans) >= 2:
                continue
            if max(first_spans)[1] <= min(second_spans)[0] or max(second_spans)[1] <= min(first_spans)[0]:
                return {"kind": "uncredited_multi_source", "block": True,
                        "peers": [first["row"], second["row"]]}
    if primary:
        copied = primary["spans"]
        if len(copied) >= 3 and sample_count >= len(copied) + 2 and distinct_shop(text, copied):
            return {"kind": "uncredited_copy_with_separate_sales_block", "block": True,
                    "peers": [primary["row"]]}
        return {"kind": "uncredited_single_source", "block": False, "peers": [primary["row"]]}
    if peers and len(uncredited) < len(peers):
        return {"kind": "credited_reuse", "block": False,
                "peers": [p["row"] for p in peers if p not in uncredited]}
    if peers:
        return {"kind": "short_shared_passages", "block": False, "peers": [p["row"] for p in peers]}
    return {"kind": "no_reference_match", "block": False, "peers": []}


def distinct_shop(text, spans):
    start, end = min(lo for lo, _ in spans), max(hi for _, hi in spans)
    original_copy = text[start:end]
    outside = text[:start] + "\n" + text[end:]
    return len(set(SHOP_CUES.findall(outside))) >= 3 and not SHOP_CUES.search(original_copy)


def positive_source(record, decision):
    """Require affirmative provenance or grounded article evidence for publisher recovery."""
    if decision["block"] or decision["kind"] == "uncredited_single_source":
        return None
    text = record["text"]
    normalized = normalize(text)
    try:
        host = hostname(record["url"])
        path = unquote(urlsplit(record["url"]).path)
    except ValueError:
        return None
    if len(normalized) < 260 or SHOP_CUES.search(normalized) or RECOVERY_AFFILIATE.search(normalized):
        return None
    if len(set(PROMOTION.findall(normalized))) > 3:
        return None
    head = normalized[:560]
    if (DATED_PATH.search(path) and (AUTHOR_HEADER.search(head) or JAPANESE_AUTHORED_LINE.search(head))
            and PUBLICATION_STAMP.search(head) and len(list(clauses(text))) >= 5):
        return "dated_article_with_byline"
    hosted_path = HOSTED_ARTICLE.get(host)
    if (BLOG_HOST.search(host) and BLOG_PATH.search(path) or hosted_path and hosted_path.search(path)):
        firsthand = set(FIRSTHAND_CONTEXT.findall(normalized))
        personal = set(PERSONAL_VOICE.findall(normalized))
        solid_voice = len(firsthand) >= 2 and len(firsthand | personal) >= 5
        dated_voice = len(firsthand) >= 1 and len(firsthand | personal) >= 4 and (
            DATED_PATH.search(path) or ANCESTRAL_BLOG.search(head))
        if ((solid_voice or dated_voice) and len(WORD_SEPARATORS.findall(normalized[:240])) < 34
                and len(list(clauses(text))) >= 4):
            return "grounded_first_person_blog"
    return None


def credited_section(record, start, end, peers):
    """Allow only a verified credited span on a page with otherwise localized copy noise."""
    text = record["text"]
    credit = credited_hosts(text)
    if not credit:
        return False
    if any(start < hi and lo < end for candidate in uncredited_blocks(record, peers)
           for lo, hi in candidate["spans"]):
        return False
    for peer in peers:
        exact = peer["exact_spans"]
        if owner(hostname(peer["url"])) not in credit or len(exact) < 3:
            continue
        lower, upper = peer["spans"][0][0], peer["spans"][-1][1]
        local_context = text[max(0, lower - 260):lower] + text[upper:upper + 260]
        # At least one sentence-sized span contains the original eligible text.
        if CREDIT.search(local_context) and any(lo <= start and end <= hi + 1 for lo, hi in exact):
            return True
    return False
