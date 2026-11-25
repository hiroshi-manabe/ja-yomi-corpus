"""A stricter corpus selection tier based on evidence about the source of a page."""

from collections import defaultdict
import re
from urllib.parse import urlsplit

from word_salad_filter import normalize


INSTITUTION = re.compile(r"(?:^|\.)(ac|ed|go|lg|co|or)\.jp$")
BLOG = re.compile(r"(?:\.blog\d*\.fc2\.com|\.exblog\.jp|\.(?:cocolog-nifty|air-nifty|tea-nifty|txt-nifty|way-nifty)\.com)$")
BLOG_ARTICLE = re.compile(r"(?:/blog-entry-\d+\.html$|^/\d{5,}/?$|/\d{4}/\d{2}/[^/]+(?:\.html)?/?$)")
PERSONAL_VOICE = re.compile(r"私[はがのも]|わたし|僕[はがのも]|俺[はがのも]|うち[のは]|自分|思(?:い|っ)|気がし|行ってき|見てき|撮って|話して|読んで|いました|友(?:人|達)|きのう|昨日")
AFFILIATE_LAYOUT = re.compile(r"無料登録|ランク上位商品|ランキング上位|楽天市場|公式サイト.{0,8}(?:こちら|コチラ)|[↓]{3,}|お申込みはこちら")
CATALOG_THEFT = re.compile(r"商品の状態|発送元の地域|発送までの日数|出品者負担|商品レビューを行ってください|割引クーポン")
LOCAL_REPORTING = re.compile(
    r"市役所|市議会|県庁|県議会|衆院|参院|国会|都教委|県教委|"
    r"(?:北海道|東京)都?[内都府県]|[一-龯]{1,4}(?:県内|市内)|"
    r"取材班|(?:本紙|私|筆者)(?:が|は)[^。\n]{0,32}(?:取材|訪ね|訪問|聞いた)|"
    r"(?:撮影|取材|文|執筆)[ ]*[:：・][ ]*[一-龯々]{2,12}"
)
FIRSTHAND_CONTEXT = re.compile(
    r"当店|当校|本校|当院|当館|当センター|弊社|当社|当園|"
    r"先日|先週|昨日|きのう|この前|我が家|祖母|地元|"
    r"行ってき|見てき|持ってき|撮ってき|お越し|ご来店|実際に使|使ってみ"
)
JAPANESE_AUTHORED_LINE = re.compile(
    r"(?m)^(?:著者|著|執筆|記者|寄稿|文・写真)[ \t]*[:：][ \t]*[一-龯々]{2,12}(?:[ \t]|$)"
)


class SourceEvidence:
    """Accept institution URLs, grounded first-person posts and vetted publisher paths."""

    def __init__(self, scopes, revision):
        if scopes["revision"] != revision:
            raise ValueError("Source evidence belongs to a different FineWeb2 revision")
        self.routes = defaultdict(list)
        self.require_japanese_context = scopes.get("require_japanese_context", False)
        for scope in scopes["scopes"]:
            host, prefix, register = (scope[k] for k in ("host", "prefix", "register"))
            if not host or not prefix.startswith("/") or not prefix.endswith("/") or not register:
                raise ValueError("Invalid source scope")
            self.routes[host.casefold().rstrip(".").removeprefix("www.")].append((prefix, register))

    def lane(self, record):
        try:
            url = urlsplit(record["url"])
            host = (url.hostname or "").rstrip(".").removeprefix("www.")
        except ValueError:
            return None
        if url.scheme not in {"http", "https"} or not host:
            return None
        text = normalize(record["text"])
        if len(set(CATALOG_THEFT.findall(text))) >= 3:
            return None
        has_context = self.require_japanese_context and self.has_japanese_context(text)
        path = url.path or "/"
        for prefix, register in self.routes.get(host, ()):
            if path.startswith(prefix):
                if (not self.require_japanese_context or has_context
                        or register in {"questions_and_dialogue", "public_report", "practical"}):
                    return register
        if match := INSTITUTION.search(host):
            if self.require_japanese_context and match[1] in {"co", "or"} and not has_context:
                return None
            if match[1] == "co":
                return "organization"
            if match[1] == "or":
                return "association"
            return "public_and_education"
        if (BLOG.search(host) and BLOG_ARTICLE.search(path) and len(text) >= 275
                and len(set(PERSONAL_VOICE.findall(text))) >= 3 and not AFFILIATE_LAYOUT.search(text)):
            if not self.require_japanese_context or has_context:
                return "personal_account"
        return None

    @staticmethod
    def has_japanese_context(text):
        if LOCAL_REPORTING.search(text) or JAPANESE_AUTHORED_LINE.search(text):
            return True
        firsthand = set(FIRSTHAND_CONTEXT.findall(text))
        voice = set(PERSONAL_VOICE.findall(text))
        return bool(firsthand and voice and len(firsthand | voice) >= 3)
