"""Review cues for prose campaigns witnessed on different municipality routes."""

from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import unquote, urlsplit

from regional_rewrite import _clauses, municipality_route, ordered_matches
from word_salad_filter import normalize


REGIONAL_TOPICS = {
    "skincare": re.compile(r"セラミド|ヒアルロン酸|美容液|角質層|美白|保湿|化粧水"),
    "hairloss": re.compile(r"育毛|発毛|抜け毛|薄毛|脱毛症|頭皮|フィナステリド"),
    "matchmaking": re.compile(r"婚活|婚カツ|縁談|お見合い|結婚相談所|交際|マッチング|出会い|エロイプ|掲示板|相手探し"),
    "loans": re.compile(r"融資|借入|借金|返済|審査|消費者金融|キャッシング"),
    "water": re.compile(r"ウォーターサーバー|水素水|RO膜|HEPAフィルター|スーパーオキシド|浄水|天然水"),
    "body_shape": re.compile(r"豊胸|バストアップ|バスト|胸|マッサージ|下着|軟膏|豊満"),
    "car": re.compile(r"買取|査定|下取り|廃車|愛車|中古車|リサイクル料金"),
}
DAMAGED_ROUTE = re.compile(r"^/[\ufffd/]+$")
LOCAL_DETAILS = re.compile(r"〒\s*\d{3}-\d{4}|(?:所在地|連絡先|電話番号)[：:]|市役所|町役場|自治体が")
LANDING_PITCH = re.compile(r"公式サイト|無料査定|全国対応|おすすめ|お勧め|今すぐ|登録|求人サイト|"
                           r"お得|キャンペーン|ご相談|相談|申し込|会員")


@lru_cache(maxsize=1)
def prefectures():
    from template_index import _place_hierarchy

    labels, _, _ = _place_hierarchy()
    return {parts[0] for parts in labels if len(parts) == 2 and parts[0].endswith(("都", "道", "府", "県"))}


@lru_cache(maxsize=1)
def municipalities():
    from template_index import _place_hierarchy

    labels, _, _ = _place_hierarchy()
    return {parts[1] for parts in labels if len(parts) == 2 and parts[0] in prefectures()}


def regional_route(url):
    if locality := municipality_route(url):
        return locality
    parts = unquote(urlsplit(url).path).strip("/").split("/")
    prefecture = next((part for part in parts if part in prefectures()), None)
    cities = municipalities()
    for part in parts:
        city = part if part in cities else part.split("郡", 1)[-1]
        if city in cities:
            return (prefecture, city) if prefecture else (city,)
    return (prefecture,) if prefecture else None


LOCATION_DOORWAY_PITCH = re.compile(
    r"求人情報|無料|公式サイト|登録|おすすめ|掲示板|出会い系|自動契約機|"
    r"カウンセリング|見積もり|料金相場|療法|治療|手術|送料|初回|転職サイト"
)
REPEATED_LOCAL_OFFER = re.compile(
    r"求人(?:サイト|情報|紹介)|日払い|体験入店|査定|買い取り|買取|無料出張|一括見積もり|"
    r"転職|条件|非公開|ハローワーク|理想の職場"
)
ROMANIZED_REGION_ROUTE = re.compile(r"^/[a-z]+(?:ken|fu|to|do)/[a-z-]+(?:shi|cho|machi|mura|ku)/?$")
NUMBERED_SERVICE_ROUTE = re.compile(r"^/([a-z][a-z-]{2,24})/\d{2,8}/?$")
LOCAL_NICKNAME = re.compile(r"^([一-龯々ァ-ヺー]{2,12})\s")
NAMED_SLOT_ROUTE = re.compile(r"^/([一-龯々]{2,14})(?:-\d{1,4})?/?$")


def witnessed_route_place(url):
    """Read municipality names even when a page embeds them in a Japanese title slug."""
    from template_index import _signature_spans

    if not url:
        return None
    try:
        if place := regional_route(url):
            city = place[-1]
            if city in municipalities():
                return city
        path = unquote(urlsplit(url).path)
    except ValueError:
        return None
    located = {path[a:b] for a, b in _signature_spans(path)
               if path[a:b] in municipalities()}
    return next(iter(located)) if len(located) == 1 else None


def offer_route(url):
    try:
        path = unquote(urlsplit(url).path)
    except ValueError:
        return None
    if ROMANIZED_REGION_ROUTE.fullmatch(path):
        return "romanized_region", None
    if match := NUMBERED_SERVICE_ROUTE.fullmatch(path):
        return match[1], None
    if match := NAMED_SLOT_ROUTE.fullmatch(path):
        return "named_slot", match[1]
    return None


def repeated_local_offer(text, route):
    """Recover a repeatedly inserted place from a romanized or numbered offer route."""
    from template_index import _signature_spans

    if not route or len(set(REPEATED_LOCAL_OFFER.findall(text))) < 3:
        return None
    shape, name = route
    if shape == "named_slot":
        if text.startswith(name) and text.count(name) >= 4:
            return route
    elif shape == "romanized_region":
        places = [text[a:b] for a, b in _signature_spans(text[:220]) if text[a:b] in municipalities()]
        name = next((p for p in dict.fromkeys(places) if text.count(p) >= 4), None)
        if name:
            return shape, name
    elif (match := LOCAL_NICKNAME.match(text)) and text.count(match[1]) >= 5:
        return shape, match[1]
    return None


class LocalityTemplateArchive:
    """Corroborate a generic commercial page against a near-copy for a different locality."""

    def __init__(self, path):
        self.path = Path(path).resolve()
        self.db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)

    def close(self):
        self.peers.cache_clear()
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *details):
        self.close()

    def receipt(self):
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (
            self.path, Path(__file__), Path(__file__).with_name("regional_rewrite.py"))}

    @lru_cache(maxsize=128)
    def peers(self, host):
        files = defaultdict(dict)
        items = self.db.execute("SELECT row, url, file FROM pages WHERE host = ? ORDER BY row LIMIT 100", (host,))
        for row, url, filename in items:
            place = witnessed_route_place(url)
            route = offer_route(url)
            if place or route:
                files[filename][row] = (place, route)
        result = []
        for filename, places in files.items():
            with gzip.open(filename, "rt", encoding="utf-8") as stream:
                entries = json.load(stream)["pages"]
            for item in entries:
                row = item["row"]
                if row in places and "record" in item:
                    raw = item["record"]["text"]
                    place, route = places[row]
                    offer = repeated_local_offer(normalize(raw), route)
                    clauses = _clauses(raw)
                    if len(clauses) >= 4:
                        result.append((row, place, offer, clauses))
        return result

    def overlays(self, records):
        result = {}
        for row, record in records.items():
            raw, url = record["text"], record["url"]
            if not 320 <= len(raw) <= 8000:
                continue
            text = normalize(raw)
            place = (witnessed_route_place(url)
                     if len(set(LOCATION_DOORWAY_PITCH.findall(text))) >= 2 and not LOCAL_DETAILS.search(text) else None)
            offer = repeated_local_offer(text, offer_route(url))
            if not (place or offer):
                continue
            host = (urlsplit(url).hostname or "").removeprefix("www.")
            clauses = _clauses(raw)
            if len(clauses) < 4:
                continue
            witnesses = {}
            for other, other_place, other_offer, neighbor in self.peers(host):
                if other == row:
                    continue
                if offer and other_offer and offer[0] == other_offer[0] and offer[1] != other_offer[1]:
                    place_name, peer_name = offer[1], other_offer[1]
                    aligned = ordered_matches(clauses, neighbor)
                    changed = [(i, j) for i, j, _ in aligned
                               if place_name in clauses[i][1] and peer_name in neighbor[j][1]]
                    shared = sum(len(clauses[i][2] & neighbor[j][2]) for i, j in changed)
                    has_reused_sections = len(aligned) >= 4 and sum(not change for _, _, change in aligned) >= 2
                    if len(changed) >= 3 and shared >= 70 or (
                            offer[0] == "named_slot" and changed and has_reused_sections):
                        result[row] = [(0, len(raw))]
                        break
                    if len(changed) >= 2 and shared >= 16:
                        witnesses.setdefault(peer_name, set()).update(i for i, _ in changed)
                if not place or not other_place or other_place == place:
                    continue
                matches = ordered_matches(clauses, neighbor)
                if len(matches) < 4:
                    continue
                identical_parts = [clauses[i][1] for i, _, changed in matches if not changed]
                swapped_parts = [clauses[i][1] for i, j, changed in matches if changed
                                 and place in clauses[i][1] and other_place in neighbor[j][1]]
                shared = sum(len(clauses[i][2] & neighbor[j][2]) for i, j, _ in matches)
                if ((identical_parts and swapped_parts and shared >= 120)
                        or len(identical_parts) >= 5 and sum(map(len, identical_parts)) >= 175):
                    result[row] = [(0, len(raw))]
                    break
            if len(witnesses) >= 2 and len(set().union(*witnesses.values())) >= 4:
                result[row] = [(0, len(raw))]
        return result


class RegionalCampaignScreen:
    def __init__(self, path, archive=None):
        self.path = Path(path)
        self.archive_path = Path(archive).resolve() if archive else None
        self.archive = (sqlite3.connect(self.archive_path.as_uri() + "?mode=ro", uri=True)
                        if self.archive_path else None)
        payload = json.loads(self.path.read_bytes())
        self.revision = payload["revision"]
        self.witnesses = {}
        self.anchors = defaultdict(set)
        for campaign, rows in payload["campaigns"].items():
            if campaign not in REGIONAL_TOPICS:
                raise ValueError(f"Unknown regional campaign topic: {campaign}")
            for record in rows:
                row, url, text = record["row"], record["url"], record["text"]
                clauses = _clauses(text)
                if row in self.witnesses or len(clauses) < 5:
                    raise ValueError(f"Duplicate or insufficient regional witness: {row}")
                self.witnesses[row] = (campaign, urlsplit(url).hostname, regional_route(url), clauses)
                for anchor in set().union(*(clause[2] for clause in clauses)):
                    self.anchors[anchor].add(row)

    def receipt(self):
        paths = [self.path, Path(__file__), Path(__file__).with_name("regional_rewrite.py")]
        if self.archive_path:
            paths.append(self.archive_path)
        return {"sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths},
                "witnesses": len(self.witnesses)}

    def overlays(self, records):
        output = {}
        for row, record in records.items():
            spans = self.matched_spans(row, record)
            if spans:
                output[row] = {"corroborated-regional-prose-campaign": spans}
        return output

    @lru_cache(maxsize=128)
    def archived_regions(self, host):
        if self.archive is None or not host:
            return ()
        files = defaultdict(dict)
        for row, url, filename in self.archive.execute(
                "SELECT row, url, file FROM pages WHERE host = ? ORDER BY row LIMIT 60", (host,)):
            place = regional_route(url)
            if place:
                files[filename][row] = place
        result = []
        for filename, places in files.items():
            with gzip.open(filename, "rt", encoding="utf-8") as stream:
                pages = json.load(stream)["pages"]
            for entry in pages:
                row = entry["row"]
                if row in places and "record" in entry:
                    raw = entry["record"]["text"]
                    clauses = _clauses(raw)
                    if len(clauses) >= 5:
                        result.append((row, places[row], clauses, set().union(*(p[2] for p in clauses))))
        return result

    def matched_spans(self, row, record):
        raw = record["text"]
        if not 450 <= len(raw) <= 6500:
            return []
        url = record["url"]
        try:
            address = urlsplit(url)
        except ValueError:
            return []
        place = regional_route(url)
        damaged = DAMAGED_ROUTE.fullmatch(unquote(address.path))
        if not place and not damaged:
            return []
        text = normalize(raw)
        mentioned = place and any(place_name in text for place_name in place)
        if mentioned and LOCAL_DETAILS.search(text):
            return []
        topics = {kind for kind, cue in REGIONAL_TOPICS.items() if len(set(cue.findall(text))) >= 3}
        if not topics and not (place and "エロイプ募集" in text[:150] and text.count("エロイプ") >= 4):
            return []
        clauses = _clauses(raw)
        if len(clauses) < 5:
            return []
        target_anchors = set().union(*(part[2] for part in clauses))
        candidates = Counter(peer for anchor in target_anchors for peer in self.anchors.get(anchor, ()))
        alignments = defaultdict(dict)
        for peer, shared in candidates.most_common():
            if shared < 60:
                break
            kind, hostname, peer_place, spans = self.witnesses[peer]
            if peer == row or kind not in topics or place and place == peer_place or mentioned:
                continue
            if damaged and (hostname != address.hostname or not peer_place):
                continue
            aligned = ordered_matches(clauses, spans)
            if len(aligned) >= 5 and sum(changed for _, _, changed in aligned) >= 3:
                alignments[kind].setdefault((hostname, peer_place), set()).update(left for left, _, _ in aligned)
        host = (address.hostname or "").removeprefix("www.")
        for peer, peer_place, peer_clauses, anchors in self.archived_regions(host):
            if peer == row or peer_place == place or len(anchors & target_anchors) < 60:
                continue
            aligned = ordered_matches(clauses, peer_clauses)
            if len(aligned) >= 5 and (sum(changed for _, _, changed in aligned) >= 3
                                      or len(set(LANDING_PITCH.findall(text))) >= 2):
                alignments["archived_municipal_siblings"].setdefault((host, peer_place), set()).update(
                    left for left, _, _ in aligned)
        for alignments_for_topic in alignments.values():
            if len(alignments_for_topic) < 2:
                continue
            supported = set().union(*alignments_for_topic.values())
            if len(supported) >= 7 and len(supported) >= .6 * len(clauses):
                return [(0, len(raw))]
            return sorted(clauses[index][0] for index in supported)
        return []
