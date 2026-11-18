"""Identify municipality-prefixed commercial text for cross-page template comparison."""

import hashlib
import posixpath
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit


# The suffix and following particle constrain the slot. This is a search
# heuristic; a match alone does not establish that the prefix names a place.
PLACE = re.compile(
    r"^[-・●■◆\s]*(?P<place>[一-鿿々ヶヵぁ-ゖァ-ヺー]{1,22}?[市区町村郡都道府県])"
    r"(?P<tail>(?:の|に|で|なら|から).+)$"
)
COMMERCIAL = re.compile(r"料金|相場|価格|費用|見積|ランキング|おすすめ|資料請求|を紹介|を探す|をお探し|お任せ|事務所を表示")
TUTOR_DIRECTORY = re.compile(r"/area/city_[0-9]+/?")


def locality_signature(text):
    """Return (possible place, exact normalized skeleton) for a corpus inventory."""
    if len(text) > 120:
        return None
    normalized = unicodedata.normalize("NFKC", text).strip()
    match = PLACE.fullmatch(normalized)
    if match and COMMERCIAL.search(match["tail"]):
        return match["place"], "<地名>" + match["tail"]
    return None


def _source_page(url):
    try:
        page = urlsplit(url)
        host = page.hostname
    except ValueError:
        return None
    if page.scheme not in {"http", "https"} or not host:
        return None
    # Treat tracking queries, fragments, aliases for the same path and HTTP/S
    # as one page. Query-routed sites consequently supply less evidence.
    path = "/" + unquote(page.path).lstrip("/")
    return host.lower().rstrip("."), posixpath.normpath(path)


def _three_distinct_assignments(pages_by_place):
    """Find three place-page pairs sharing neither a place nor a page."""
    if len(pages_by_place) < 3:
        return False
    owner = {}

    def assign(place, tried):
        for page in pages_by_place[place]:
            if page in tried:
                continue
            tried.add(page)
            if page not in owner or assign(owner[page], tried):
                owner[page] = place
                return True
        return False

    for place in pages_by_place:
        if assign(place, set()) and len(owner) == 3:
            return True
    return False


def _catalogs(observations, signature_functions):
    catalogs = [{} for _ in signature_functions]
    for text, url in observations:
        signatures = [signature(text) for signature in signature_functions]
        if not any(signatures):
            continue
        source = _source_page(url)
        if not source:
            continue
        host, page = source
        for groups, found in zip(catalogs, signatures):
            if found:
                place, skeleton = found
                places = groups.setdefault((host, skeleton), {})
                pages = places.setdefault(place, set())
                # A matching of three ever needs to avoid at most two other pages.
                if len(pages) < 3:
                    pages.add(page)
    return tuple(frozenset(key for key, places in group.items() if _three_distinct_assignments(places))
                 for group in catalogs)


def repeated_locality_keys(observations):
    """Return (hostname, skeleton) keys supported by three distinct places and pages."""
    return _catalogs(observations, (locality_signature,))[0]


def locality_template_reason(text, url, *, repeated=frozenset()):
    """Flag the verified publisher heading or a site template supported by the inventory."""
    signature = locality_signature(text)
    if not signature:
        return None
    source = _source_page(url)
    if not source:
        return None
    host, path = source
    _, skeleton = signature
    if (skeleton == "<地名>の家庭教師の料金相場っていくら?"
            and host == "kateikyoushi.kuraveil.jp" and TUTOR_DIRECTORY.fullmatch(path)):
        return "local_service_heading"
    if (host, skeleton) in repeated:
        return "repeated_locality_template"
    return None


# Bare prefectures, designated cities and regions are also personal names or
# common words. Only count these aliases in plausible geographic contexts.
REGIONS = "東北 関東 首都圏 甲信越 北陸 東海 中部 近畿 関西 山陰 山陽 四国 九州".split()
GEO_CONTEXT = re.compile(
    r"$|[のにでへをはがもと、。！？!?（）()「」『』・/\s]|から|まで|より|周辺|近郊|方面|エリア|地方|地域|"
    r"出身|生まれ|旅行|観光|駅|空港|港"
)
SERVICE = re.compile(
    r"家庭教師|業者|専門店|販売店|店舗|施工|工務店|不動産|賃貸|物件|求人|事務所|"
    r"クリニック|医院|病院|サロン|美容院|葬儀|ホテル|宿泊|修理|クリーニング|リフォーム|相談所|"
    r"清掃|不用品|鍵屋|鍵料金|一戸建て|戸建て|分譲|マンション|住宅|お住まい探し|施工事例|掃除事例|保証料"
)
LANDING_COPY = re.compile(
    r"お探し(?:なら|の方)|を探すなら|(?:お任せ|ご相談|お問い合わせ|お問い合[わ]?せ)ください|"
    r"(?:を|一覧を)(?:表示|掲載|紹介)して(?:います|おります)|(?:の一覧|のランキング)(?:です|はこちら)|"
    r"おすすめ.{0,12}(?:業者|店舗|物件|ホテル|クリニック).{0,4}ランキング"
)
AREA = re.compile(r"全域|一帯|対応エリア|対応地域|サービスエリア")
SERVICE_AVAILABILITY = re.compile(r"(?:に|が|も)?対応(?:可能|いたします|しております|しています|できます)|出張(?:可能|対応)")
BUYING_GUIDE = re.compile(r"この(?:ページ|記事)では|当(?:ページ|サイト|記事)では|本記事では")
COMPARISON = re.compile(r"選ぶべき|おすすめ|オススメ|比較|ランキング")
PRESENTATION = re.compile(r"紹介(?:していきます|します|いたします)|解説(?:していきます|します)|取り上げます")
EMPTY_DIRECTORY = re.compile(
    r"(?:検索結果|物件|求人|募集|店舗|空室|情報)(?:が|は)?(?:ございません|ありません|見つかりません|0件)"
    r"|(?:検索条件|指定条件)に(?:合う|該当する).{0,15}(?:ありません|見つかりません)"
)
AREA_PRICE_LINK = re.compile(
    r"(?:地域別|エリア別|市区町村別|エリアごと).{0,12}(?:料金|価格|費用)"
    r"|(?:料金|価格|費用).{0,12}(?:対応エリア|地域別|エリア別)"
)
LINK_ACTION = re.compile(r"こちら|(?:ご)?確認(?:する|ください|[い頂]ただけ|頂け)|クリック|タップ|一覧|から選")
SERVICE_DIRECTORY = re.compile(
    r"(?:施工|修理|清掃|掃除)事例が(?:多数|豊富に)(?:あります|ございます)"
    r"|(?:料金|費用)からご確認(?:頂け|いただけ)"
    r"|(?:お住まい|お部屋|物件)探し.{0,45}(?:ぜひ|是非)?ご覧(?:になって)?ください"
)
PRICE_HEADING = re.compile(r"(?:料金|費用|価格)(?:の)?相場(?:って|は)?いくら")


@lru_cache(maxsize=1)
def _gazetteer():
    full, bare = set(), set(REGIONS)
    for line in Path(__file__).with_name("jp_municipalities.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            prefecture = line[1:-1]
            full.add(prefecture)
            if prefecture != "北海道":
                bare.add(prefecture[:-1])
        else:
            parts = line.split()
            full.update(parts)
            if len(parts) == 2 and len(parts[0][:-1]) >= 2:
                bare.add(parts[0][:-1])
    lengths = {}
    for name in full | bare:
        lengths.setdefault(name[0], set()).add(len(name))
    lengths = {char: sorted(sizes, reverse=True) for char, sizes in lengths.items()}
    return full, bare, lengths


def _place_spans(text):
    """Nonoverlapping longest administrative-name matches in normalized text."""
    full, bare, lengths = _gazetteer()
    start = 0
    while start < len(text):
        for size in lengths.get(text[start], ()):
            end = start + size
            if end > len(text):
                continue
            word = text[start:end]
            if word in full or (word in bare and GEO_CONTEXT.match(text, end)):
                yield start, end
                start = end
                break
        else:
            start += 1


def has_place_mention(text):
    """The watch flag alone leaves the fragment eligible."""
    normalized = unicodedata.normalize("NFKC", text)
    return next(_place_spans(normalized), None) is not None


def _place_signature(normalized, spans):
    # One contiguous place slot, including adjacent prefecture and city names.
    # An itinerary with separate places cannot supply template evidence.
    if not spans or any(a[1] != b[0] for a, b in zip(spans, spans[1:])):
        return None
    start, end = spans[0][0], spans[-1][1]
    left, right = normalized[:start], normalized[end:]
    if sum(char.isalnum() for char in left + right) < 12:
        return None
    digest = hashlib.blake2b((left + "\0" + right).encode(), digest_size=16).digest()
    return normalized[start:end], digest


def _repeated_place_candidate(text):
    normalized = unicodedata.normalize("NFKC", text).strip()
    return _place_signature(normalized, list(_place_spans(normalized)))


def repeated_place_keys(observations):
    """Index identical text with one varying place slot anywhere on three site pages."""
    return _catalogs(observations, (_repeated_place_candidate,))[0]


def place_catalogs(observations):
    """Build the original and expanded place indexes in one pass over fragments."""
    return _catalogs(observations, (locality_signature, _repeated_place_candidate))


def place_template_reasons(text, url="", *, repeated=frozenset()):
    """Geographic sales/listing cues or a site-supported variable place slot."""
    normalized = unicodedata.normalize("NFKC", text).strip()
    spans = list(_place_spans(normalized))
    if not spans:
        return ()
    reasons = []
    coverage_pitch = AREA.search(normalized) and SERVICE_AVAILABILITY.search(normalized)
    buying_guide = BUYING_GUIDE.search(normalized) and COMPARISON.search(normalized) and PRESENTATION.search(normalized)
    directory_listing = EMPTY_DIRECTORY.search(normalized) or (AREA_PRICE_LINK.search(normalized) and LINK_ACTION.search(normalized))
    if PRICE_HEADING.search(normalized) or (SERVICE.search(normalized) and (
            LANDING_COPY.search(normalized) or SERVICE_DIRECTORY.search(normalized) or coverage_pitch or buying_guide or directory_listing)):
        reasons.append("place_commercial_copy")
    if repeated:
        signature = _place_signature(normalized, spans)
        source = _source_page(url)
        if signature and source and (source[0], signature[1]) in repeated:
            reasons.append("repeated_place_template")
    return tuple(reasons)


@lru_cache(maxsize=1)
def _prefecture_pattern():
    # Use unbounded aliases here to recognize pasted lists, with corroboration
    # across many different prefectures and multiple unusually dense lines.
    names = {}
    for line in Path(__file__).with_name("jp_municipalities.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            name = line[1:-1]
            names[name] = name
            if name != "北海道":
                names[name[:-1]] = name
    return re.compile("|".join(sorted(names, key=len, reverse=True))), names


KEYWORD_SEPARATORS = re.compile(r"[\s,、・/|;\[【■◆★▶]+")
END_PREDICATE = re.compile(r"(?:ます|ました|です|でした|した|する|れた|いる|いた|った|ない)[。!?！？]?[」』】）)]*$")


def geographic_page_reasons(text):
    """Find pages dominated by multi-prefecture keyword lists, regardless of topic."""
    pattern, names = _prefecture_pattern()
    dense_names = set()
    dense_lines = dense_chars = total_lines = total_chars = 0
    for line in text.splitlines():
        line = unicodedata.normalize("NFKC", line).strip()
        if not line:
            continue
        total_lines += 1
        total_chars += len(line)
        places = {names[match[0]] for match in pattern.finditer(line)}
        if len(places) < 2 or len(KEYWORD_SEPARATORS.findall(line)) < 3 or END_PREDICATE.search(line):
            continue
        if sum("ぁ" <= char <= "ゖ" for char in line) > 0.30 * len(line):
            continue
        dense_names.update(places)
        dense_lines += 1
        dense_chars += len(line)
    if (len(dense_names) >= 12 and dense_lines >= 3 and
            dense_lines * 4 >= total_lines and dense_chars * 3 >= total_chars):
        return ("geographic_keyword_page",)
    return ()
