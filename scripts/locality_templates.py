"""Identify municipality-prefixed commercial text for cross-page template comparison."""

import posixpath
import re
import unicodedata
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


def repeated_locality_keys(observations):
    """Return (hostname, skeleton) keys supported by three distinct places and pages."""
    groups = {}
    for text, url in observations:
        signature = locality_signature(text)
        if not signature:
            continue
        source = _source_page(url)
        if source:
            place, skeleton = signature
            host, page = source
            places = groups.setdefault((host, skeleton), {})
            pages = places.setdefault(place, set())
            # A matching of three ever needs to avoid at most two other pages.
            if len(pages) < 3:
                pages.add(page)
    return frozenset(key for key, places in groups.items() if _three_distinct_assignments(places))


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
