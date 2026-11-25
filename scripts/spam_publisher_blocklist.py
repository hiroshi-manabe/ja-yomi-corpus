"""Apply reviewed URL scopes for spam and corpus source formats in the pinned FineWeb2 snapshot."""

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, unquote, urlsplit

from regional_rewrite import municipality_route


DEFAULT_REGISTRY = Path(__file__).with_name("spam_publisher_blocklist.json")
FIREBASE_CBD_ROUTE = re.compile(r"/[a-z]{5}/[a-z]{0,5}cbd[0-9]{1,4}(?:-[0-9]{1,2})?\.html")
FIREBASE_NUMBERED_ROUTE = re.compile(r"/[a-z]{5}/[a-z-]{0,12}[0-9]{1,4}(?:-[0-9]{1,2})?\.html")
FIREBASE_NUMERIC_LEAF = re.compile(r"/[0-9]{3,6}\.html?")
FIREBASE_CODED_DIRECTORY_ROUTE = re.compile(r"/[a-z]{4,12}[0-9]{4,5}[a-z]{1,5}/[a-z0-9-]{3,100}\.html")
FIREBASE_SHORT_JP_ROUTE = re.compile(r"/[a-z0-9][a-z0-9-]{0,80}-[a-z0-9]{3,5}\.html")
GENERATED_RETAIL_ROUTE = re.compile(
    r"/(?!(?i:archives?|articles?|contents?|detail|download|products?)/)"
    r"[A-Za-z]{5,22}/[A-Za-z]{4,24}[1-4][0-9]{6}\.html?"
)
GENERATED_RETAIL_CODE_ROUTE = re.compile(
    r"/[a-z]{1,18}[a-f]{4}/[a-f]{6}([1-9][0-9]{5,6})\.(aspx?|s?html?)"
)
DOUBLE_RETAIL_CODE_ROUTE = re.compile(r"/[a-z]{6,22}/[a-f]{4}[1-4][0-9]{6}-[a-f]{3}[1-4][0-9]{6}")
GENERATED_RETAIL_SIX_DIGIT = re.compile(r"/([a-z]{4,22})/([A-Za-z]{4,24})([1-9][0-9]{5})\.html?")
GENERATED_RETAIL_FIVE_DIGIT = re.compile(r"/([A-Za-z]{4,22})/([A-Za-z]{4,24})((?!19[0-9]{2}|20[0-9]{2})[1-9][0-9]{4})\.html?")
RETAIL_STANDARD_DIRECTORIES = frozenset(
    "archive archives article articles blog blogs column content contents detail diary download entry event gallery "
    "body diet html index maint make media movie news photo photos product products search shop topics".split()
)
RETAIL_STANDARD_FILENAMES = frozenset(
    "article contents detail entry event guide index item news page post result search view".split()
)
RETAIL_SIX_DIGIT_DATE = re.compile(
    r"(?:[0-9]{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])|(?:19|20)[0-9]{2}(?:0[1-9]|1[0-2]))"
)
RETAIL_PHP_PATHS = {"/index.php/index.php"} | frozenset(
    f"/{name}.php" for name in (
        "abby anger ant archive blog content ext fibber forum general glass head header hiccup jdongn link links mah "
        "mds mihnta model novial occiput page post rasse report reune sample text trust txpssa wander"
    ).split()
)
WORDPRESS_RETAIL_WRAPPER = re.compile(r"/wp-content/[a-z]{3,18}\.php")
RETAIL_PHP_QUERY = re.compile(
    r"(?=[A-Za-z0-9./_-]{7,95}$)(?=.*[A-Za-z])(?=.*[0-9]{3})[A-Za-z0-9][A-Za-z0-9./_-]+"
)
ENCODED_LOCATION_DOORWAY = re.compile(r"/[a-z]{4,12}_[1-9][0-9]?/5[A-Za-z0-9_-]{10,40}/entry[1-9][0-9]{1,4}\.html")
QUERY_POST_ROUTE = re.compile(r"/post/[^/+\r\n]+(?:\+[^/+\r\n]+)+\+?")
JAPANESE_QUERY = re.compile(r"[ぁ-ゖァ-ヺ一-龯]")
LOAN_MACHINE_DOORWAY = re.compile(r"/(?:loanarea/acomatm|aifulmap)[0-9]{3,5}\.php")
SOMEE_SNIPPET_HOST = re.compile(r"[0-9]{1,3}-[a-z]{5,9}\.somee\.com")
SOMEE_SNIPPET_ROUTE = re.compile(r"/[a-z-]{2,24}/[a-z]{2}[0-9]{4,5}(?:[a-z]{2}[0-9]{2,3}){2}[a-z]{2}\.html")
SOMEE_DATED_SNIPPET_ROUTE = re.compile(r"/[a-z0-9-]{2,33}/page-[0-9]{1,4}-20[0-9]{2}-[0-9]{2}-[0-9]{2}\.html?")
SHORT_SNIPPET_PROJECT_HOST = re.compile(r"([a-z]{4})\.[a-z0-9-]{3,30}\.(?:ru|site)")
SHORT_SNIPPET_PROJECT_ROUTE = re.compile(r"/(?:[a-f0-9]{2,20}(?:[-/][a-f0-9]{1,20})?)?")
STANDARD_SUBDOMAINS = frozenset("blog chat docs file game help home info mail news shop site test user wiki wwws".split())
PREFECTURE_REPEAT_ROUTE = re.compile(
    r"/([a-z]{3,26})/(\1_[0-9]{1,4})(?:\.html|/(?:c[0-9]{1,3}|\2_(?:deai|kyujin)[0-9]{1,5})\.html)?"
)
PREFECTURE_HYPHEN_AFFILIATE_SUBPAGE = re.compile(
    r"/([a-z]{3,26})/\1-([0-9]{1,4})/\1_\2_[a-z][a-z0-9_-]{0,99}[0-9]\.html"
)
PREFECTURE_AFFILIATE_SUBPAGE = re.compile(
    r"/([a-z]{3,26})/(\1_[0-9]{1,4})/(?:\2_|(?![a-z]+_[0-9]{1,4}_))[a-z][a-z0-9_-]{0,99}[0-9]\.html"
)
PREFECTURE_EXTENSIONLESS_AFFILIATE_SUBPAGE = re.compile(
    r"/([a-z]{3,26})/(\1_[0-9]{1,3})/\2_[a-z]{1,5}[0-9]{1,4}"
)
ROMANIZED_PREFECTURES = frozenset(
    "hokkaido aomori iwate miyagi akita yamagata fukushima ibaraki tochigi gunma saitama chiba tokyo kanagawa "
    "niigata toyama ishikawa fukui yamanashi nagano gifu shizuoka aichi mie shiga kyoto osaka hyogo nara "
    "wakayama tottori shimane okayama hiroshima yamaguchi tokushima kagawa ehime kochi fukuoka saga nagasaki "
    "kumamoto oita miyazaki kagoshima okinawa".split()
)
REPEATED_LOCALITY_OR_JOB_SLUGS = ROMANIZED_PREFECTURES | frozenset(
    f"{name}ken" for name in ROMANIZED_PREFECTURES - {"hokkaido", "kyoto", "osaka", "tokyo"}
) | {
    "gummaken", "hokkaidou", "kyotofu", "osakafu", "tokyoto",
    "deiriyamazakibaito", "sebunirebunbaito",
}
ENCODED_LOCALITY_AFFILIATE_ROUTE = re.compile(
    r"/([a-z]{3,12})_b/(?:[A-Za-z0-9]{4}){1,4}(?:5biC|6YOh)(?:/entry[0-9]{1,5}\.html)?"
)
GENERATED_DASHED_RETAIL_PATH = re.compile(
    r"/[a-z]{4,9}-(?:[0-9]{5,6}|(?!19|20)[0-9]{4})[a-z][a-z0-9-]{2,24}(?:/[a-z0-9-]{2,30})?\.html?"
)
ROOT_DICTIONARY_RETAIL_ROUTE = re.compile(r"/([a-zA-Z]{4,24})([1-9][0-9]{5,6})\.html?")
ROOT_RETAIL_STANDARD_FILENAMES = RETAIL_STANDARD_FILENAMES | frozenset(
    "archive articles blog categories category download entries gallery history information journal media movie newspaper "
    "offices pages photos posts product products report reviews stories topic topics video".split()
)
ROOT_RETAIL_DATE = re.compile(r"[0-9]{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])")
AUTO_APPRAISAL_DOORWAY = re.compile(r"/(?:kiji-[0-9]{5}(?:\.html?)?|toukou-[0-9]{4,5}\.html?)")
SPUN_AUTOMOTIVE_PATH_ID = re.compile(r"/(?:(?:page|post|kiji|article)_id=|postid-?)[0-9]{4,8}")
ALTERNATING_FILENAME = re.compile(
    r"/(?!page|menu[0-9])(?:(?:[bcdfghjklmnpqrstvwxz][aeiouy]){2,5}[bcdfghjklmnpqrstvwxz]?[0-9]{5}"
    r"|(?:[bcdfghjklmnpqrstvwxz][aeiouy]){2,5}[bcdfghjklmnpqrstvwxz]?(?!19|20)[0-9]{4})\.html?"
)
OPAQUE_INDEX_PATH = re.compile(r"/index\.php/([a-z0-9][a-z0-9-]{9,47})(?:\.html?)?")
OPAQUE_INDEX_DIGITS = re.compile(r"[0-9]+")
SCREEN_RECORDER_ROUTE = re.compile(
    r"/(?:cam-recorder|screen-recorder(?:-[a-z0-9-]+)?)/((?:camstudio|sukurinrekoda))[a-z0-9-]*-\1[a-z0-9-]*\.html"
)
CODED_SITE_PHP = re.compile(r"/site/[a-z]{4,12}[0-9]{1,2}\.php")
CODED_SEARCH_DIRECTORY_PHP = re.compile(
    r"/(?:blog|forum|journal|docs|site)/(?:[a-z]{2,5}[0-9]{1,2}[a-z]{1,4}"
    r"|(?=[a-z0-9]{6,10}\.php$)(?=[a-z0-9]*[a-z])[0-9][a-z0-9]+)\.php"
)
RETAIL_TEMPLATE_QUERY = re.compile(r"smsite=[a-z0-9]{2,20}&smid=[0-9]{1,4}&smtemp=[a-z0-9.-]{1,34}")
RETAIL_ENCODED_SHOE_LEAF = re.compile(r"xn-----[a-z0-9]{3,20}-fv4hjd[a-z0-9]{8,42}\.html")
CODED_ROOT_PHP = re.compile(r"/[a-z]{2,5}[0-9][a-z]{1,4}\.php")
NUMBER_LED_SEARCH_PHP = re.compile(r"/(?=[a-z0-9]{6,10}\.php$)(?=[a-z0-9]*[a-z])[0-9][a-z0-9]+\.php")
NUMBER_LED_SEARCH_ARGS = re.compile(r"(?:id|tag|page|[0-9a-f]{6})=[^&]+")
REPEATED_PHP_DIRECTORY = re.compile(r"/([a-z]{3,14})/\1\.php")
REPEATED_PHP_ITEM_QUERY = re.compile(r"[A-Za-z0-9_-]{3,30}/[0-9]{4,5}[a-z]{4}item")
RETAIL_ITEM_SLOT = re.compile(
    r"/getid(?:m(?:[0-9]{3,8})?)?/(?:[0-9]{3,6}[a-z]{4}|[a-z]{3}[0-9]{4,6}[a-z]{4})"
    r"(?:items?|tidm[0-9]{1,8})(?:\.html?)?"
)
RETAIL_INVERTED_ITEM_SLOT = re.compile(
    r"/[0-9]{4,6}[a-z]{4}items?/(?:eti|etidm?(?:[0-9]{1,5}[a-z]{0,3})?\.html?)"
)
RETAIL_ITEM_SUFFIX = re.compile(
    r"/(?:items?/)?(?:[a-z]{3,8}[0-9]{3,6}(?:[a-z]{2,6})?|[0-9]{5,6}[a-z]{4,6})"
    r"(?:getidm|tidm)(?:[0-9]{0,8}\.html?|[0-9]{1,8}[a-z]{1,3}(?:\.html?)?)"
)
RAKUTEN_AFFILIATE_CATALOGUE = re.compile(
    r"/(?:[a-z][a-z0-9-]{2,23}/)?category(?:[0-9]{1,3}|_pickups)/"
    r"[a-z0-9][a-z0-9-]{2,39}-[0-9]{6,8}\.html?"
)
USEFULGOODS_HOST = re.compile(r"[a-z]{3}\.usefulgoods\.ru")
USEFULGOODS_ROUTE = re.compile(r"/[0-9]{5,8}(?:[/-][0-9]{1,4})?")
XREA_RECRUITMENT_HOST = re.compile(
    r"(?:[a-z]{8}\.s(?:100|33[3-7]|36[1-9]|37[0-8]|50[2-4])"
    r"|[a-z]{7}\.s503|[a-z]{5}\.s(?:337|348|361|362|364|366|368|370|401))\.xrea\.com"
)
XREA_RECRUITMENT_QUERY = re.compile(r"(?:p=[0-9]{1,5}|cat=[0-9]{1,3}&paged=[0-9]{1,3}|paged=[0-9]{1,3}&m=[0-9]{6})")
RU_HEX_LEAF = r"(?=[a-f0-9]{0,13}[a-f])(?=[a-f0-9]{0,13}[0-9])[a-f0-9]{9,14}"
RU_HASHED_RESULTS = re.compile(rf"/{RU_HEX_LEAF}/[0-9]{{1,6}}")
RU_DASHED_HASHED_RESULTS = re.compile(
    r"/(?=[a-f0-9]{0,13}[a-f])(?=[a-f0-9]{0,13}[0-9])[a-f0-9]{8,14}-[0-9]{1,6}"
)
RU_NUMBER_AND_HASH = re.compile(r"/[0-9]{1,6}-(?=[a-f0-9]*[a-f])(?=[a-f0-9]*[0-9])[a-f0-9]{8,14}")
RU_HASHED_TIMESTAMP_HOST = re.compile(r"(?=[0-9a-f]*[0-9])(?=[0-9a-f]*[a-f])[0-9a-f]{10}\.")
RU_TIMESTAMP_LEAF = re.compile(r"/1[3-9][0-9]{12,13}/?")
RU_NEGATIVE_SNIPPET_LEAF = re.compile(r"/(?:deposit|(?:19|20)[0-9]{2})/-[0-9]{1,3}\.html?")
RU_NUMBERED_HASH = re.compile(rf"/[0-9]{{1,3}}/{RU_HEX_LEAF}")
RU_ROOT_HASH = re.compile(rf"/{RU_HEX_LEAF}")
RU_NUMBERED_MERCHANT_LEAF = re.compile(r"/[a-z0-9-]{4,26}/[0-9]{5}[a-z]{4,6}[0-9]{4,8}")
MARKETPLACE_MIRROR_ROUTE = re.compile(r"/g[0-9]{6,7}\.shtml")
POSTAL_SCREENING_DOORWAY = re.compile(r"/[ぁ-ゖァ-ヺ一-龯々ー]{2,22}(?:駅|市|町|村|区)のHIV郵送検査\.html")
CHILDCARE_JOB_DOORWAY = re.compile(
    r"/[ぁ-ゖァ-ヺ一-龯々ー]{2,25}(?:駅|市|町|村|区)の(?:幼稚園|保育園|保育士)(?:の)?求人\.html"
)
XYZ_STATION_HOST = re.compile(r"[a-z][a-z0-9-]{2,50}eki-station\.xyz")
XYZ_CITY_HOST = re.compile(r"[a-z]{3,36}-city\.xyz")
XYZ_SHORT_KEYWORD_HOST = re.compile(r"[a-z]{6,7}\.xyz")
XYZ_NUMBERED_KEYWORD = re.compile(r"/[0-9]{2}/[^/]{2,140}")
XYZ_NUMBERED_LOCALITY = re.compile(r"/entry[0-9]{2,4}\.html?")
LOCALITY_OFFER_HEADING = re.compile(
    r"/(?:北海道|東京都|大阪府|京都府|[一-龯]{2,3}県)[^/]{2,22}にお住(?:い|まい)のあなたに(?:(?:おすすめ|人気)の|、安心して)[^/]{1,85}"
)
ENCODED_LOCALITY_OFFER = re.compile(r"%E3%81%AB%E3%81%8A%E4%BD%8F", re.I)
CODED_KEYWORD_SUBDIRECTORY = re.compile(
    r"/(?:(?:forum|journal)/[^/]{4,90}-(?=[0-9a-f]{0,5}[a-f])[0-9a-f]{6}"
    r"|(?:forum|journal|blog|docs)/(?=[0-9a-f]{0,5}[a-f])[0-9a-f]{6}-[^/]{4,130})"
)
CODED_NESTED_KEYWORD_PREFIX = re.compile(
    r"/[a-z][a-z0-9-]{2,24}/(?=[a-f0-9]{0,5}[a-f])(?=[a-f0-9]{0,5}[0-9])[a-f0-9]{6}-"
)
GENERATED_KEYWORD_CODE_ROUTE = re.compile(
    r"/(?=[a-z0-9]{10}/)(?=[a-z0-9]*[0-9][a-z])[a-z0-9]{10}/[^/]+_[^/]+\.html"
)
XYZ_OPAQUE_NUMBERED_LEAF = re.compile(r"/[a-z]{2}[0-9]{3,5}\.html?")
CASINO_SITE_NUMBERED_ROUTE = re.compile(r"/[0-9]{1,3}/[0-9]{2,6}\.html?")
CASINO_SITE_HOST = re.compile(r"[a-z0-9-]*(?:casino|slots|spin)[a-z0-9-]*\.site")
MARKETPLACE_PAGE_QUERY = re.compile(r"page_id=[A-Z][0-9]{5,7}")
SECTION_FINANCE_ROUTE = re.compile(r"/section-[0-9]{1,3}/post-[0-9]{5,7}\.html?")
TRAVEL_TEMPLATE_ROUTE = re.compile(
    r"/(?:america2|cambodia|canada|cancun2|egypt|france|germany2|hongkong|india|italy|korea|mexicanos"
    r"|nepal|poland|portugal|russia2?|sanfrancisco|seoul|spain|taipei|taiwan2)/cat[0-9]{3}/post_[0-9]{1,4}\.html?"
)
REGIONAL_NUMBERED_COLLAGE = re.compile(r"/(?:kanto|kinki)/[0-9]{2,5}")
BANK_TEMPLATE_ROUTE = re.compile(r"/(?:kinri|ginkokinri)/cat[0-9]{3}/post_[0-9]{1,4}\.html?")
SLOTTED_KEYWORD_PAGE = re.compile(r"/pos201_k[0-9]{3}")
NUMBERED_PHP_ARTICLE = re.compile(r"/article[0-9]{3}\.php")
NUMBERED_PHP_ACCOUNT = re.compile(r"[a-z]{8,13}\.[a-z0-9-]{4,22}\.(?:com|net|biz)")
PAGINATED_KEYWORD_CATALOGUE = re.compile(r"/[a-z]{3,4}/[^/]{1,80}s2p[0-9]{1,3}\.html")
CODED_SITE_QUERY = re.compile(r"[0-9a-f]{6}=")
NUMBERED_ONLINE_CASINO_ROUTE = re.compile(r"/onlinecasino/onlinecasino[0-9]{5,7}(?:\.html?)?")
ROOT_SNIPPET_FILENAME = re.compile(
    r"/(?!doc|faq|lab|law|map|sub|web)[bcdfghjklmnpqrstvwxyz][aeiouy]"
    r"[bcdfghjklmnpqrstvwxyz][0-9]{5}\.html?"
)
CODE_DIRECTORY_RETAIL = re.compile(
    r"/(?!(?:categories|collection|department|exhibition|newsletter)/)[a-z]{10}/[a-z]{2}-[0-9]{6,7}\.html?"
)
KEYWORD_TOY_CATALOGUE = re.compile(
    r"/jimu/(?:-[a-z][0-9]{3}[a-z][0-9][a-z]"
    r"|20[01][0-9](?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])[0-9]{12})\.html?"
)
DESERTFUL_RETAIL_ROUTE = re.compile(r"/desertful/[0-9]{6}\.html")
NUMBERED_DICTIONARY_CATALOGUE = re.compile(r"/(?:desertful|spermophyta)/[0-9]{6}\.html")
NUMBERED_CATALOGUE_HOST = re.compile(r"[a-z]{6}\.(?:tw|tokyo|net|com)")
NUMBERED_CATALOGUE_PATH = re.compile(r"/([a-z][a-z0-9-]{2,24})/[0-9]{5,6}\.html")
NUMBERED_QUESTION_HOST = re.compile(r"[0-9]{5}\.wang")
SHORT_CO_SNIPPET_HOST = re.compile(r"[a-z]{5,6}\.co")
NUMBERED_JAPANESE_HTML = re.compile(r"/[0-9]{2,5}/[^/]{2,140}\.html")
CODED_DICTIONARY_RETAIL_LEAF = re.compile(
    r"/[a-z]{4,23}/[a-f]{3,6}[0-9]{5,7}-[a-f]{3,5}[0-9]{1,6}(?:\.html?)?"
)
GENERATED_FASHION_ITEM = re.compile(r"/fashion/(fashion_[0-9]{2})/\1_(?:lovely|net|trend)[0-9]{3,5}\.html")
TWO_HASH_PHP_PATH = re.compile(r"/el[a-z]{0,14}(?:_[a-z]{0,18}){1,5}\.php")
TWO_HASH_PHP_QUERY = re.compile(r"/[A-Za-z0-9._/-]{28,240}")
QUERY_HEX_TOKEN = re.compile(
    r"(?<=[/-])(?=[a-f0-9]{0,16}[a-f])(?=[a-f0-9]{0,16}[0-9])[a-f0-9]{11,17}(?=[/-]|$)"
)
LOAN_AFFILIATE_HOST_TREE = "01caching.bex.jp"
SPUN_CATEGORY_ARTICLE = re.compile(r"/cat[0-9]{5}/post_[0-9]{1,4}\.html")
SPUN_FX_AFFILIATE_ROUTE = re.compile(r"/(?:fxacount|fx-overseas|fx-hikaku|fxxm|titanfx|fxpost)[0-9]{3,6}")
BRAND_SNIPPET_ASP = re.compile(r"/(?:chanel122|moncler1125)-[0-9]{1,2}\.asp", re.I)
WAKEN_RETAIL_QUERY = re.compile(r"(?=[a-z0-9_./-]*[0-9])[a-z0-9_./-]{10,90}")
NESTED_KEYWORD_ROUTE = re.compile(
    r"/(?=[a-z0-9]{10}/)(?=[a-z0-9]*[0-9])(?=[a-z0-9]*[a-z])[a-z0-9]{10}"
    r"/[^/_]{2,21}(?:_[^/_]{2,21}){2,6}\.html"
)
CODED_ARCHIVE_NAMED_QUERY = re.compile(r"(?:id|tag|page)=[0-9a-f]{6}-[^&]+")
CODED_ARCHIVE_SUFFIX_QUERY = re.compile(
    r"(?:tag|id)=[^&-]+(?:-[^&-]+){2,14}-(?=[0-9a-f]{0,5}[0-9])[0-9a-f]{6}"
)
CASINO_HEADLINE_ROUTE = re.compile(r"/パチンコ/[^/]{2,70}k8-(?:カジノ|casino)[^/]{0,45}", re.I)
CODED_MERCHANDISE_LEAF = re.compile(
    r"/(?:[^/]+/)?(?:[a-z]{2,14}[-._])?"
    r"[a-z0-9][0-9]{2}[a-z][a-z0-9]{2}[0-9][a-z0-9]{2}\.(?:cgi|do|htm|ja|jsp|page)"
)
CODED_RETAIL_FOLDER = re.compile(
    r"/[a-z0-9][a-z0-9-]{3,21}/[0-9]{4,5}[a-z]{4}(?=[a-z0-9-]*[0-9-])[a-z0-9-]{4,45}\.htm"
)
CODED_RETAIL_HTML = re.compile(
    r"/[a-z][a-z0-9-]{3,21}/(?:[0-9]{5}|(?!19|20)[0-9]{4})[a-z]{4}"
    r"[a-z]{0,5}[0-9][a-z0-9-]{3,44}\.html"
)
CODED_RETAIL_BARE = re.compile(r"/[a-z0-9][a-z0-9-]{3,21}/([0-9]{4,5})[a-z]{4}([0-9]{5,16})")
CODED_RETAIL_ITEM_ROUTE = re.compile(
    r"(?:/[0-9]{5}[a-z]{4}[0-9]{3,8}\.html?|/[a-z]{6}-[0-9]{4}-[0-9]{5}\.html?"
    r"|/0[0-9]{14}\.html?"
    r"|/[0-9]{4,5}[a-z]{4}items?/[0-9]{1,6}[a-z]{0,2}(?:\.html?)?"
    r"|/[a-z][a-z0-9-]{3,21}/[0-9]{5}[a-z]{4,6}-[a-z0-9-]{4,30})"
)
RETAIL_PICKUP_ROUTE = re.compile(r"/pickup/[A-Z][0-9]{5,7}")
COMPOUND_DIRECTORY_RETAIL_ITEM = re.compile(r"/[a-z]{16,32}/item[0-9]{1,4}\.html?")
COMPOUND_DIRECTORY_RETAIL_CGI = re.compile(r"/[a-z]{10,24}[a-f]{4}/[a-f]{6}[0-9]{7}\.cgi")
HOSTED_RETAIL_ACCOUNT = re.compile(r"[a-z]{3}[0-9]{0,4}\.[a-z0-9-]{6,18}\.(?:com|net|jp)")
HOSTED_RETAIL_ITEM = re.compile(r"/[a-z][a-z0-9_]{6,21}/item[0-9]{1,4}\.html?")
STITCHED_EXAM_ADVERT_ROUTE = re.compile(r"/test-([^/]{3,80})-[0-9]{6}/[A-Za-z0-9_.-]{3,50}-exam")
CATEGORIZED_FINANCE_ROUTE = re.compile(r"/category-[0-9]{1,2}/article-[0-9]{5,8}\.html?")
ENCODED_LOCATION_DIRECTORY = re.compile(
    r"/[a-z]{4,12}_(?:a|[1-9][0-9]?)/5(?=[A-Za-z0-9_-]{20,45}$)[A-Za-z0-9_-]+77yI[A-Za-z0-9_-]+"
)
HOST_MIRRORED_RETAIL_PATH = re.compile(
    r"/[0-9]{6,7}[-/]([a-z]{3,12})/[a-z0-9-]{4,48}(?:\.html?)?"
)
HOST_MIRRORED_RETAIL_LEAF = re.compile(
    r"/([0-9]{6,7})[-/]?([a-z]{7,22})(?:\.html?)?"
)
HOST_MIRRORED_DASHED_LEAF = re.compile(r"/([0-9]{6,7})-([a-z]{3,7})-[a-z][a-z0-9-]{3,25}(?:\.html?)?")
YEAR_MONTH_URL_NUMBER = re.compile(r"(?:19|20)[0-9]{2}(?:0[1-9]|1[0-2])")
XYZ_DOORWAY_HOST = re.compile(r"[a-z]{2,15}-[a-z]{3,15}\.xyz")
XYZ_DOORWAY_ROUTE = re.compile(r"/[\wー々]{1,30}[駅都道府県市区町村]の[\wー々]{2,24}\.html")
NUMBERED_DATING_PHP = re.compile(r"/[a-z]{7,24}-0[0-9]{2}\.php")
GENERATED_FORUM_TOPIC = re.compile(r"/forum/(?:general-discussions?|welcome-to-the-forum)/[a-z0-9][a-z0-9-]{6,95}")
INJECTED_FORUM_TOPIC = re.compile(
    r"/forum/[a-z][a-z-]{3,35}/(?=[a-z0-9-]{7,96}$)"
    r"[a-z0-9-]*(?:kazino|ruretuto|surotuto|buratukuziyatuku)[a-z0-9-]*"
)
FOUR_PART_RETAIL_ROUTE = re.compile(r"/[a-z]{4}/[0-9]{7}_[0-9]{4,5}_[a-z]{5}_[0-9]{10}")
NESTED_CODED_RETAIL_ROUTE = re.compile(r"/[a-z]{1,5}/[0-9]{7}_[0-9]{8}/[a-z]{4}[0-9]{4}_[0-9]{2}\.[a-z]{2}")
REGIONAL_PROFILE_BOARD = re.compile(
    r"/girls/(?:hokkaido|hokkaido-tohoku|kanto|chubu-tokai|chubu-hokushinestu|kinki|chugoku|sikoku|kyusyu)"
    r"/[^/]{1,27}[市区町村]"
)
OPAQUE_CASINO_LEAF = re.compile(r"/(?:archives|casino)/[^/]{2,42}\.(?=[a-z0-9]*[0-9])[a-z0-9]{4,7}")
XYZ_KEYWORD_HOST = re.compile(r"[a-z]{6,7}\.xyz")
DASHED_KEYWORD_ROUTE = re.compile(r"/[^/\-]{2,22}(?:-[^/\-]{2,22}){2,5}(?:\.html)?")
REGIONAL_JOB_HOST = re.compile(r"xn--[a-z0-9-]+\.(?:xyz|sakura\.ne\.jp|jpn\.org|x0\.com)")
REGIONAL_JOB_ROUTE = re.compile(r"/([a-z]{4,24})/[0-9]{1,5}")
REGIONAL_JOB_CATEGORIES = frozenset(
    "aromatherapy busu covid debu fatty girlsbar handhealth handservice hibarai imageclub maebarai "
    "mikeikensha ryou sexypub shoshinsha snack sokujitu sokujitukinmu taikeifumon takujisho yorunoarubaito "
    "alibi aromaeste cabaretclub chatele chatgirl chatlady deliveryhealth fashionhealth fuzoku fuzokueste "
    "hakencaba hirucaba hotelhealth jiyushukkin kaisyuneste lounge maillady mizushobai nenreifumon newclub "
    "nightwork onakura onanismclub oppaipub osawaripub pinksalon ryoukanbi seikan sexycabaret smclub "
    "esthetician nuginashi rentalkanojo soapland taikennhuten".split()
)
WORK_KEYWORD_HOST = re.compile(r"[a-z]{3,15}-[a-z]{3,15}\.work")
WORK_LOCALITY_ROUTE = re.compile(
    r"/[^/]{1,25}[県都府道][^/]{1,25}[市区町村](?:の|で)[^/]{2,32}\.html"
)
HOST_MIRRORED_PHP = re.compile(r"/([a-z]{5,20})_[A-Za-z]{7,9}\.php")
WORK_KEYWORD_ROUTE = re.compile(r"/[^/_]{2,18}(?:_[^/_]{2,18}){2,5}\.html")
ROOT_KEYWORD_TOKEN = r"[A-Za-zぁ-ゖァ-ヺ一-龯々ー0-9]{1,18}"
ROOT_UNDERSCORE_KEYWORDS = re.compile(rf"/{ROOT_KEYWORD_TOKEN}(?:_{ROOT_KEYWORD_TOKEN}){{2,8}}\.html?")
XYZ_SHORT_FEED_HOST = re.compile(r"[a-z]{4,6}[0-9]{2}\.xyz")
XYZ_NUMBERED_AFFILIATE_HOST = re.compile(r"pna[0-9]{4}jp0203\.xyz")
XYZ_SHORT_FEED_POST = re.compile(r"/[0-9]{3,4}")
GOLF_PREFECTURE_POST = re.compile(r"/(?:北海道|東京都|(?:京都|大阪)府|[一-龯]{2,4}県)/[0-9]{3,4}")
RU_NUMERIC_SUBDOMAIN = re.compile(r"[0-9]{8,9}\.[a-z0-9][a-z0-9-]{2,32}\.ru")
RU_NUMERIC_ROOT = re.compile(r"/[0-9]{5,10}")
REGIONAL_BEAUTY_HOST = re.compile(r"buy-?[a-z0-9]{3,20}\.xyz")
REGIONAL_BEAUTY_SLUG = re.compile(
    r"/(?:北海道|東京都|大阪府|京都府|[一-龯]{2,3}県)[^/]{1,18}[市区町村]"
    r"(?:でおすすめの[^/]{1,24}脱毛(?:おすすめ|おす)|のミュゼで[^/]{1,22}脱毛するなら)"
)
SIDELINE_CAMPAIGN_HOST = re.compile(r"sideline-[a-z]{4,14}\.info")
INJECTED_WORK_SLUG = re.compile(r"/naishokushi-ruha?/[^/]{8,100}")
BEAUTY_AFFILIATE_HOST = re.compile(r"buy-[a-z0-9-]{3,20}\.xyz")
BEAUTY_AFFILIATE_LEAF = re.compile(r"/[^/｜|]{1,50}(?:脱毛|除毛)[｜|][^/]{2,100}")
AFFILIATE_JOB_ROUTE = re.compile(r"/cate_[a-z0-9]{8}/cont_[a-z0-9]{8}")
CODED_ID_LEAF = re.compile(r"/id-[^/]{1,55}-b[0-9]{4,7}\.html")
CODED_MANGA_ROUTE = re.compile(r"/(?:[a-z]{3,18}/)?details/manga-b[0-9]{3}[a-z]{4,8}[0-9]{4,8}")
NETGAMERS_DOORWAY_ROUTE = re.compile(
    r"/(?:([a-z]{4,18})/details/iphone7\1|shokushu/details/iphone7syokusyu)-d_[0-9]{6}"
)
HEADLINE_NETWORKS = {"warotamaker.com", "warotamaker2.com", "warotagamer.com"}
HEADLINE_FORM = "reviewed-headline-feed-route"
SOCIAL_FORM = "reviewed-social-keyword-roundup-route"
SOURCE_FORM_STAGES = {HEADLINE_FORM: "headline_navigation", SOCIAL_FORM: "social_keyword_roundup"}
SOCIAL_ROUNDUPS = {
    ("jazong.com:nineteen-digit-tweet-search-pages", "jazong.com", "nineteen_digit_tweet_scrape", None, None, ""),
    ("voyalamoda.com:fragmented-post-montage", "voyalamoda.com", "numbered_slug", "/t", 19, ""),
}
ARCHIVE_DATE = re.compile(r"(?:19|20)[0-9]{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])?")
ARCHIVE_PAGE = re.compile(r"[1-9][0-9]{0,5}")
ROUTE_SHAPES = {
    "stylife_affiliate_product_slot": re.compile(r"/stylife/[0-9]{2}/191346-[A-Z][0-9]{5}\.html"),
    "keyword_download_snippet": re.compile(r"/jp/[a-z0-9-]{4,45}-[0-9]{3,4}\.html"),
    "generated_fashion_catalogue": re.compile(r"/fashion/(fashion_[0-9]{2})/\1_lovely[0-9]{3,4}\.html"),
    "bookreader_title_slot": re.compile(r"/article3/article3_5/bookreader[0-9]{3,4}\.html"),
    "ebookstore_title_slot": re.compile(r"/(search[1-5])/\1_[0-9]{1,2}/ebookstore[0-9]{3,4}\.html"),
    "four_digit_education_rewrite": re.compile(r"/entry[0-9]{4}\.html"),
    "local_insurance_place_slot": re.compile(r"/[ぁ-ゖァ-ヶ一-龯々ー0-9]{2,30}"),
    "prefecture_house_sale_rewrite": re.compile(
        r"/(?:iwate|yamaguchi|tokyo)/entry[0-9]{3,4}\.html"
    ),

    "ebook_title_slot_catalogue": re.compile(r"/(wiki[1-9][0-9]?)/\1_[0-9]{1,2}/free[0-9]{3,5}\.html"),
    "opaque_real_estate_rewrite": re.compile(r"/(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{7}\.html"),
    "aluminiferous_product_splice": re.compile(r"/hemase/aluminiferous[0-9]{7}\.html"),
    "generated_download_snippet": re.compile(r"/[a-z]{4,12}[0-9]{4,5}[a-z]{1,5}/[0-9]{5,6}\.html"),
    "numbered_japanese_review": re.compile(r"/[ぁ-ゖァ-ヶ一-龯々・ー]{2,30}/[0-9]{4}"),
    "numbered_casino_promotion": re.compile(r"/get/[a-z0-9]{2,12}(?:-[a-z0-9]{1,24}){2,12}-[0-9]{6}"),
    "localized_duga24_gallery": re.compile(r"/Duga/Duga24/gallery24[0-9]{3}/index\.html"),
    "dated_funeral_word_salad": re.compile(r"/201[34](?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])\.html"),
    "numbered_affiliate_course_reviews": re.compile(r"/(?:韓国語|英語|ダンス)/[0-9]{4}"),
    "foreign_host_retail_namespace": re.compile(
        r"/(?:daishinshop/[0-9]{4}[a-z]{4}[0-9]{4}-[0-9]{7}|ikebe-rockhouse/[0-9]{5}[a-z]{4}[0-9]{6})\.htm"
    ),
    "generated_resale_post": re.compile(r"/s[a-z0-9]{0,3}ux[a-z0-9]{4,6}/post\.htm"),
    "four_digit_clipped_snippet_html_route": re.compile(r"/[a-z]-[0-9]{4}\.html"),
    "three_digit_clipped_snippet_php_route": re.compile(r"/[a-z]-[0-9]{3}\.php"),
    "clipped_snippet_php_route": re.compile(r"/[a-z]-[0-9]{4,5}\.php"),
    "three_digit_root_affiliate": re.compile(r"/[0-9]{3}"),
    "six_digit_video_catalogue_view": re.compile(r"/av/view/[0-9]{6}\.html"),
    "six_digit_media_teaser_archive": re.compile(r"/archives/[0-9]{6}"),
    "copied_automotive_article": re.compile(r"/articles/(?:-|amp|gallery)/[0-9]{5}"),
    "five_digit_root_article": re.compile(r"/[0-9]{5}"),
    "regional_vehicle_locksmith": re.compile(r"/area/[a-z]{4,20}(?:ken|fu|to|do)/[a-z]{3,28}(?:shi|cho|machi|mura|son|ku)"),
    "earnings_slots": re.compile(r"/cate_[a-z0-9]{8}/cont_[a-z0-9]{8}"),
    "station_loan_money": re.compile(r"/([a-z]+)/(\1_[0-9]{1,3})/\2_money[0-9]{1,4}\.html"),
    "station_loan_yushi": re.compile(r"/([a-z]+)/(\1_[0-9]{1,3})/\2_yushi[0-9]{1,4}\.html"),
    "auction_lot": re.compile(r"/[^/]{2,55}-rc-[0-9]{2}"),
    "encoded_tag_slug": re.compile(r"/tag/[a-z0-9-]{2,110}-(?:[a-f0-9]{2}){5,55}"),
    "dated_mahjong_snippets": re.compile(r"/20[0-9]{2}/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01])/"
                                           r"[^/]{2,60}雀荘[^/]{4,65}"),
    "green_juice_doorway": re.compile(r"/美味しい青汁[^/]{5,50}"),
    "dated_clinic_rewrites": re.compile(r"/20[0-9]{2}/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01])/"
                                        r"(?=[^/]*(?:整体|矯正|カイロ))[^/]{2,75}-[0-9]{1,3}"),
    "regional_board_landing": re.compile(r"/(?:line/[^/]{1,10}lineid交換募集掲示板/[^/]{2,15}lineid交換募集掲示板"
                                         r"|sirouto/[^/]{1,10}素人掲示板/[^/]{2,15}素人掲示板)"),
    "localized_dti_detail": re.compile(r"/Dti/[A-Za-z]{3,24}[0-9]/[0-9]{4,5}/index\.html"),
    "localized_mgs_detail": re.compile(r"/Mgs/Mgs[0-9]/gallery[0-9]{3,5}/index\.html"),
    "cloned_outlet_item": re.compile(r"/(?:a-price/[0-9]{5}[a-z]{4}[0-9]{13}"
                                    r"|egaos/[0-9]{4}[a-z]{8}[0-9]{4})"),
    "fashion_listing_codes": re.compile(r"/[0-9]{4,5}[a-z][a-z0-9]{10,13}/[a-f0-9]{5,9}\.html?"),
    "generated_retail_hex_path": re.compile(r"/[0-9a-f]{12,16}/[0-9a-f]{12,16}/[a-z][a-z0-9-]{16,110}"),
    "five_digit_localized_snippet_route": re.compile(r"/[a-z]{4,13}[0-9]{5}\.html?"),
    "five_digit_clipped_snippet_html_route": re.compile(r"/[a-z]{5,12}[0-9]{5}\.html?"),
    "dictionary_retail_six_digit": re.compile(r"/[a-z]{5,22}/[A-Za-z]{4,24}5[0-9]{5}\.html?"),
    "dictionary_retail_items": re.compile(r"/[a-z]{7,22}/[A-Za-z]{8,24}[0-9]{6}\.html"),
    "translated_question_articles": re.compile(r"/(?:what-(?:is|are)|how-do-you)(?:-[a-z]{2,22}){3,12}"),
    "station_childcare_jobs": re.compile(r"/([a-z]{3,16}(?:ken|fu|to|do))/(\1_[0-9]{1,3})/\2_kyujin[0-9]{1,4}\.html"),
    "night_work_slots": re.compile(r"/(?:livechat|sexycabaretclub|girlsbar|seikan|fuzoku|deliveryhealth)/[0-9]{3,4}"),
    "live_chat_slots": re.compile(r"/livechat/[0-9]{4}"),
    "night_job_ad_slots": re.compile(r"/(?:snack|nghtwork|chatlady)/[0-9]{3,4}"),
    # Kept for replaying older registries. No current publisher uses this route.
    "archive_attachment_slug": re.compile(r"/archives/[0-9]+/[^/]+"),
    "dated_story_attachment_splices": re.compile(r"/post-[0-9]{3,4}/attachment/[0-9]{3,4}"),
    "coded_merchant_snippet_pages": re.compile(r"/aa10[0-9]{8}/cc10[0-9]{8}\.html"),
    "mixed_review_catalogue": re.compile(r"/aws/rev/[0-9]{5,6}\.php"),
    "five_digit_game_antenna_posts": re.compile(r"/archives/[0-9]{5}"),
    "six_digit_game_antenna_posts": re.compile(r"/archives/[0-9]{6}"),
    "four_digit_localized_article_scrape": re.compile(r"/[0-9]{4}(?:-[a-z0-9]{1,22}){3,18}\.html"),
    "dated_canned_question_diary": re.compile(r"/date/201[78]/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01])"),
    "dated_stock_housing_diary": re.compile(r"/entry/201[568]/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01])/061[34][0-5][0-9]"),
    "nineteen_digit_tweet_scrape": re.compile(r"/t[0-9]{19}"),
    "dated_2020_2021_news_splice": re.compile(r"/202[01]/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01])/"
                                              r"(?=[^/]*[ぁ-ゖァ-ヺ一-龯])[^/]{8,160}"),
    "eight_digit_headline_feed": re.compile(r"/feed/[0-9]{8}"),
    "nine_digit_headline_feed": re.compile(r"/feed/[0-9]{9}"),
    "six_digit_compiled_faq": re.compile(r"/[0-9]{6}"),
    "scraped_catalogue_fiction": re.compile(r"/(?:c16h10|spewiness)/[0-9]{6}\.html"),
    "desertful_catalogue": DESERTFUL_RETAIL_ROUTE,
    "mirrored_image_post": re.compile(r"/pornogratuites/blog-entry-[0-9]{5}\.html"),
    "retail_epoophoron_listing": re.compile(r"/epoophoron/[0-9]{5}\.html"),
    "spun_buyback_html": re.compile(r"/買取[^/]{2,55}\.html"),
    "dated_renovation_montage": re.compile(r"/entry/201[6-8]/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01])/[0-9]{6}"),
    "dated_affiliate_montage": re.compile(r"/entry/2018/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01])/[0-9]{6}"),
    "scheduled_2017_collage": re.compile(r"/entry/2017/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01])/0650[0-5][0-9]"),
    "dated_zzvor_clinic_archive": re.compile(r"/(?:zzvor(?:28asuka|30rie|32ryou)/201[67]|zzvor67ami/201[79])/"
                                             r"(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01])"),
    "stock_endorsement_topics": re.compile(r"/(?:水泳|アンチエイジング|うつ病|書道|チック症)/[0-9]{4,5}"),
    "multilingual_keyword_html": re.compile(r"/[a-z0-9]{5,10}/[0-9]{4}\.html"),
    "casino_snippet_date": re.compile(r"/2021/02/26/(?=[^/]*(?:カジノ|スロット|決闘))[^/]{8,65}"),
    "dotted_retail_php": re.compile(r"/top\.(?=[a-z0-9]{9}\.php)(?=[a-z0-9]*[0-9])[a-z0-9]+\.php"),
    "merchant_coupon_slugs": re.compile(r"/promo/(?:[a-z0-9-]+\.)+[a-z]{2,12}"),
}
PATH_LIST_SCOPES = {"date_archive", "numbered_clinic_post"}
QUERY_SCOPES = {"exact_query", "exam_query", "reverse_exam_query", "numeric_query"}
PATH_SCOPES = {"path_prefix", "numbered_slug", *QUERY_SCOPES}
CODED_RETAIL_QUERY = re.compile(r"[a-z]{4}(?:-[0-9][a-z]{2,15}[0-9]{3,5}[a-z]{2,9}-[0-9]{5}-[a-z]{2}"
                                r"|/[0-9]{2}[a-z]{4,14}[0-9][a-z][0-9]{15})")
INJECTED_RETAIL_QUERY = re.compile(r"[a-z]{7}[0-9]{5}[a-z][a-z0-9]{2,8}(?:-[a-z0-9-]{2,30}/[0-9]{2,10})?\.htm")
DASHED_RETAIL_QUERY = re.compile(r"[a-z]{7}-[0-9]{5,6}[a-z][a-z0-9]{6,18}(?:/[a-z0-9]{5,12})?\.htm")
EXAM_OFFER_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,68}_(?=[^-]*[ぁ-ゖァ-ヺー一-龯々])"
                             r"[ぁ-ゖァ-ヺー一-龯々A-Za-z0-9]{2,40}-[0-9]{6}")
REVERSE_EXAM_OFFER_SLUG = re.compile(r"(?=[^/]*[ぁ-ゖァ-ヺー一-龯々])"
                                    r"[ぁ-ゖァ-ヺー一-龯々A-Za-z0-9]{2,36}-[0-9]{6}/"
                                    r"[A-Za-z0-9][A-Za-z0-9_.-]{1,60}-exam\.html")
CLINIC_POST = re.compile(r"(/[a-zA-Z0-9_-]+)/20[0-9]{2}/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01])/"
                        r"(?=[^/]*(?:整体|矯正|カイロ))[^/]{2,65}-[0-9]{1,3}")


def is_ean13(digits):
    if len(digits) != 13:
        return False
    total = sum(map(int, digits[::2])) + 3 * sum(map(int, digits[1::2]))
    return total % 10 == 0


def calendar_archive(query):
    try:
        args = parse_qs(query, keep_blank_values=True, max_num_fields=16)
    except ValueError:
        return False
    months = args.get("m", [])
    pages = args.get("paged", [])
    return (args.keys() <= {"m", "paged"} and len(months) == 1 and bool(ARCHIVE_DATE.fullmatch(months[0]))
            and (not pages or len(pages) == 1 and bool(ARCHIVE_PAGE.fullmatch(pages[0]))))


class PublisherBlocklist:
    def __init__(self, path=DEFAULT_REGISTRY):
        raw = Path(path).read_bytes()
        registry = json.loads(raw)
        self.revision = registry["evidence_revision"]
        self.sha256 = hashlib.sha256(raw).hexdigest()
        self.rules = defaultdict(list)
        self.host_trees = {}
        self.form_rules = defaultdict(list)
        self.form_reasons = {}
        self.firebase_project_stems = set()
        self.firebase_numbered_routes = len(set(registry.get("firebase_numbered_route_rows", ()))) >= 2
        self.firebase_cbd_routes = len(set(registry.get("firebase_cbd_route_rows", ()))) >= 2
        for rule in registry.get("firebase_project_stems", ()):
            stem = rule["stem"]
            if (not re.fullmatch(r"[a-z][a-z0-9]{2,29}", stem) or stem in self.firebase_project_stems
                    or len(set(rule["confirmed_rows"])) < 2):
                raise ValueError(f"Invalid Firebase project stem {stem!r}")
            self.firebase_project_stems.add(stem)
        if compound := registry.get("firebase_project_compounds"):
            prefixes, suffixes = compound["prefixes"], compound["suffixes"]
            if (not prefixes or not suffixes
                    or any(not re.fullmatch(r"[a-z]{2,20}", part) for part in (*prefixes, *suffixes))
                    or len(set(compound["confirmed_rows"])) < 2):
                raise ValueError("Invalid Firebase compound project stems")
            self.firebase_project_stems.update(prefix + suffix for prefix in prefixes for suffix in suffixes)
        self.encoded_location_doorways = len(set(registry.get("encoded_location_doorway_rows", ()))) >= 2
        self.query_post_routes = len(set(registry.get("query_post_route_rows", ()))) >= 2
        self.somee_snippet_routes = len(set(registry.get("somee_snippet_route_rows", ()))) >= 2
        self.short_snippet_routes = len(set(registry.get("short_snippet_project_route_rows", ()))) >= 2
        self.loan_machine_routes = len(set(registry.get("loan_machine_doorway_route_rows", ()))) >= 2
        self.prefecture_repeat_routes = len(set(registry.get("prefecture_repeat_route_rows", ()))) >= 2
        self.generated_retail_routes = len(set(registry.get("generated_retail_route_rows", ()))) >= 2
        self.retail_six_digit_routes = len(set(registry.get("generated_retail_six_digit_rows", ()))) >= 2
        self.retail_five_digit_routes = len(set(registry.get("generated_retail_five_digit_rows", ()))) >= 2
        self.retail_dashed_paths = len(set(registry.get("generated_dashed_retail_path_rows", ()))) >= 2
        self.retail_root_paths = len(set(registry.get("generated_root_retail_rows", ()))) >= 2
        self.spun_automotive_ids = len(set(registry.get("spun_automotive_path_id_rows", ()))) >= 2
        self.number_led_search_routes = len(set(registry.get("number_led_search_rows", ()))) >= 2
        self.auto_appraisal_routes = len(set(registry.get("automotive_affiliate_route_rows", ()))) >= 2
        self.alternating_filename_routes = len(set(registry.get("generated_alternating_filename_rows", ()))) >= 2
        self.retail_template_query = len(set(registry.get("retail_template_query_rows", ()))) >= 2
        self.retail_encoded_shoes = len(set(registry.get("retail_encoded_shoe_rows", ()))) >= 2
        self.toy_catalogue_routes = len(set(registry.get("keyword_toy_catalogue_rows", ()))) >= 2
        self.desertful_retail_routes = len(set(registry.get("desertful_retail_route_rows", ()))) >= 2
        self.numbered_catalogue_directories = frozenset(registry.get("numbered_catalogue_directories", ()))
        self.numbered_catalogue_storefronts = len(set(registry.get("numbered_catalogue_storefront_rows", ()))) >= 2
        self.numbered_question_sites = len(set(registry.get("numbered_question_site_rows", ()))) >= 2
        self.spun_category_articles = len(set(registry.get("spun_category_article_rows", ()))) >= 2
        self.spun_fx_affiliate_routes = len(set(registry.get("spun_fx_affiliate_route_rows", ()))) >= 2
        self.brand_snippet_asp_routes = len(set(registry.get("brand_snippet_asp_rows", ()))) >= 2
        self.lookalike_wp_routes = len(set(registry.get("lookalike_wp_route_rows", ()))) >= 2
        self.numbered_co_snippets = len(set(registry.get("numbered_co_snippet_rows", ()))) >= 2
        self.coded_dictionary_retail_leaves = len(set(registry.get("coded_dictionary_retail_leaf_rows", ()))) >= 2
        self.generated_fashion_item_routes = len(set(registry.get("generated_fashion_item_rows", ()))) >= 2
        self.two_hash_php_routes = len(set(registry.get("two_hash_php_route_rows", ()))) >= 2
        loan_trees = registry.get("additional_loan_affiliate_host_trees", {})
        self.loan_affiliate_host_trees = tuple(host for host, rows in loan_trees.items() if len(set(rows)) >= 2)
        if len(set(registry.get("loan_affiliate_host_tree_rows", ()))) >= 2:
            self.loan_affiliate_host_trees += (LOAN_AFFILIATE_HOST_TREE,)
        self.loan_affiliate_host_suffixes = tuple("." + host for host in self.loan_affiliate_host_trees)
        self.waken_retail_routes = len(set(registry.get("waken_retail_route_rows", ()))) >= 2
        self.xrea_recruitment_routes = len(set(registry.get("xrea_recruitment_route_rows", ()))) >= 2
        self.usefulgoods_routes = len(set(registry.get("usefulgoods_snippet_route_rows", ()))) >= 2
        self.ru_hashed_result_routes = len(set(registry.get("ru_hashed_results_route_rows", ()))) >= 2
        self.ru_negative_snippet_leaves = len(set(registry.get("ru_negative_snippet_leaf_rows", ()))) >= 2
        self.ru_root_hash_routes = len(set(registry.get("ru_root_hash_route_rows", ()))) >= 2
        self.ru_numbered_merchant_routes = len(set(registry.get("ru_numbered_merchant_route_rows", ()))) >= 2
        self.marketplace_mirror_routes = len(set(registry.get("marketplace_mirror_route_rows", ()))) >= 2
        self.xyz_numbered_keywords = len(set(registry.get("xyz_numbered_keyword_rows", ()))) >= 2
        self.opaque_xyz_leaves = len(set(registry.get("opaque_xyz_leaf_rows", ()))) >= 2
        self.casino_site_routes = len(set(registry.get("casino_site_numbered_route_rows", ()))) >= 2
        self.marketplace_page_ids = len(set(registry.get("marketplace_page_id_rows", ()))) >= 2
        self.coded_keyword_subdirectories = len(set(registry.get("coded_keyword_subdirectory_rows", ()))) >= 2
        self.coded_nested_keyword_routes = len(set(registry.get("coded_nested_keyword_route_rows", ()))) >= 2
        self.generated_keyword_code_routes = len(set(registry.get("generated_keyword_code_route_rows", ()))) >= 2
        self.somee_dated_snippets = len(set(registry.get("somee_dated_snippet_rows", ()))) >= 2
        self.xyz_station_city_routes = len(set(registry.get("xyz_station_city_route_rows", ()))) >= 2
        self.childcare_job_doorways = len(set(registry.get("childcare_job_doorway_rows", ()))) >= 2
        self.postal_screening_doorways = len(set(registry.get("postal_screening_doorway_rows", ()))) >= 2
        self.locality_offer_routes = len(set(registry.get("xyz_locality_heading_route_rows", ()))) >= 2
        self.section_finance_routes = len(set(registry.get("section_finance_route_rows", ()))) >= 2
        self.travel_template_routes = len(set(registry.get("travel_template_route_rows", ()))) >= 2
        self.regional_numbered_collages = len(set(registry.get("regional_numbered_collage_rows", ()))) >= 2
        self.bank_template_routes = len(set(registry.get("bank_template_route_rows", ()))) >= 2
        self.slotted_keyword_pages = len(set(registry.get("slotted_keyword_page_rows", ()))) >= 2
        self.numbered_php_articles = len(set(registry.get("numbered_php_article_rows", ()))) >= 2
        self.paginated_keyword_catalogues = len(set(registry.get("paginated_keyword_catalogue_rows", ()))) >= 2
        self.retail_item_slots = len(set(registry.get("retail_item_route_rows", ()))) >= 2
        self.rakuten_affiliate_catalogues = len(set(registry.get("rakuten_affiliate_catalogue_rows", ()))) >= 2
        self.coded_search_ids = len(set(registry.get("coded_search_id_rows", ()))) >= 2
        self.repeated_php_directories = len(set(registry.get("repeated_php_directory_rows", ()))) >= 2
        self.forum_query_collages = len(set(registry.get("forum_query_collage_rows", ()))) >= 2
        self.opaque_index_paths = len(set(registry.get("opaque_index_path_rows", ()))) >= 2
        self.screen_recorder_routes = len(set(registry.get("generated_recorder_route_rows", ()))) >= 2
        self.coded_site_php = len(set(registry.get("generated_site_php_rows", ()))) >= 2
        self.numbered_casino_routes = len(set(registry.get("numbered_casino_route_rows", ()))) >= 2
        self.root_snippet_filenames = len(set(registry.get("root_snippet_filename_rows", ()))) >= 2
        self.code_directory_retail = len(set(registry.get("code_directory_retail_rows", ()))) >= 2
        self.nested_keyword_routes = len(set(registry.get("nested_keyword_route_rows", ()))) >= 2
        self.casino_headline_routes = len(set(registry.get("generated_k8_route_rows", ()))) >= 2
        self.host_mirrored_retail_paths = len(set(registry.get("host_mirrored_retail_route_rows", ()))) >= 2
        self.retail_php_routes = len(set(registry.get("generated_retail_php_rows", ()))) >= 2
        self.coded_merchandise_leaves = len(set(registry.get("coded_merchandise_leaf_rows", ()))) >= 2
        self.retail_coded_folders = len(set(registry.get("coded_retail_folder_rows", ()))) >= 2
        self.retail_coded_item_routes = len(set(registry.get("coded_retail_item_route_rows", ()))) >= 2
        self.compound_directory_retail = len(set(registry.get("compound_directory_retail_rows", ()))) >= 2
        self.compound_directory_retail_cgi = len(set(registry.get("compound_directory_retail_cgi_rows", ()))) >= 2
        self.hosted_retail_items = len(set(registry.get("hosted_retail_item_rows", ()))) >= 2
        self.stitched_exam_adverts = len(set(registry.get("stitched_exam_advert_rows", ()))) >= 2
        self.injected_wordpress_widget = len(set(registry.get("injected_wordpress_widget_rows", ()))) >= 2
        self.curation_tree_domains = tuple(host for host, rows in registry.get("curation_tree_domains", {}).items()
                                           if len(set(rows)) >= 2)
        self.curation_tree_suffixes = tuple("." + host for host in self.curation_tree_domains)
        self.curation_landing_suffixes = tuple(
            "." + host for host, rows in registry.get("curation_landing_domains", {}).items() if len(set(rows)) >= 2
        )
        self.retail_pickup = len(set(registry.get("retail_pickup_route_rows", ()))) >= 2
        self.categorized_finance_paths = len(set(registry.get("categorized_finance_route_rows", ()))) >= 2
        self.xyz_split_municipalities = len(set(registry.get("xyz_split_municipality_rows", ()))) >= 2
        self.xyz_doorways = len(set(registry.get("xyz_regional_doorway_rows", ()))) >= 2
        self.numbered_dating_php = len(set(registry.get("numbered_dating_php_rows", ()))) >= 2
        self.generated_forum_topics = len(set(registry.get("generated_forum_topic_rows", ()))) >= 2
        self.injected_forum_categories = len(set(registry.get("injected_forum_category_rows", ()))) >= 2
        self.four_part_retail_routes = len(set(registry.get("four_part_retail_route_rows", ()))) >= 2
        self.nested_coded_retail = len(set(registry.get("nested_coded_retail_rows", ()))) >= 2
        self.regional_profile_boards = len(set(registry.get("regional_profile_board_rows", ()))) >= 2
        self.opaque_casino_leaf = len(set(registry.get("opaque_casino_leaf_rows", ()))) >= 2
        self.work_locality_routes = len(set(registry.get("work_locality_route_rows", ()))) >= 2
        self.host_mirrored_php = len(set(registry.get("host_mirrored_php_rows", ()))) >= 2
        self.xyz_keyword_routes = len(set(registry.get("xyz_keyword_route_rows", ()))) >= 2
        self.co_keyword_routes = len(set(registry.get("co_keyword_route_rows", ()))) >= 2
        self.regional_job_routes = len(set(registry.get("regional_job_route_rows", ()))) >= 2
        self.work_keyword_routes = len(set(registry.get("work_keyword_route_rows", ()))) >= 2
        self.root_underscore_keywords = len(set(registry.get("root_underscore_keyword_rows", ()))) >= 2
        self.xyz_short_feed_posts = len(set(registry.get("xyz_short_feed_post_rows", ()))) >= 2
        self.xyz_numbered_affiliate = len(set(registry.get("xyz_numbered_affiliate_rows", ()))) >= 2
        self.golf_prefecture_posts = len(set(registry.get("golf_prefecture_post_rows", ()))) >= 2
        self.ru_numeric_subdomains = len(set(registry.get("ru_numeric_subdomain_rows", ()))) >= 2
        self.ru_numeric_roots = len(set(registry.get("ru_numeric_root_rows", ()))) >= 2
        self.ru_number_and_hash = len(set(registry.get("ru_number_and_hash_rows", ()))) >= 2
        self.ru_hashed_timestamps = len(set(registry.get("ru_hashed_timestamp_rows", ()))) >= 2
        self.ru_timestamp_batches = tuple(
            "/" + prefix for prefix, rows in registry.get("ru_snippet_timestamp_batches", {}).items()
            if re.fullmatch(r"[0-9]{7,11}", prefix) and len(set(rows)) >= 2
        )
        self.regional_beauty_doorways = len(set(registry.get("regional_beauty_doorway_rows", ()))) >= 2
        self.sideline_campaign_routes = len(set(registry.get("sideline_campaign_route_rows", ()))) >= 2
        self.injected_work_routes = len(set(registry.get("injected_work_route_rows", ()))) >= 2
        self.beauty_affiliate_leaf = len(set(registry.get("beauty_affiliate_leaf_rows", ()))) >= 2
        self.affiliate_job_paths = len(set(registry.get("affiliate_job_path_rows", ()))) >= 2
        self.coded_id_leaves = len(set(registry.get("coded_id_leaf_rows", ()))) >= 2
        self.regional_health_job_routes = len(set(registry.get("regional_health_job_rows", ()))) >= 2
        self.coded_manga_routes = len(set(registry.get("coded_manga_route_rows", ()))) >= 2
        self.netgamers_doorways = len(set(registry.get("netgamers_doorway_rows", ()))) >= 2
        self.snippet_project_namespaces = frozenset(registry.get("snippet_project_namespaces", {}))
        seen = set()
        for item in registry["scopes"]:
            host, kind, name = (item[key] for key in ("host", "scope", "id"))
            prefix = item.get("path")
            paths = item.get("paths")
            digits = item.get("digits")
            query_key = item.get("query_key")
            suffix = item.get("suffix", "")
            witnesses = item["confirmed_rows"]
            if (not name or name in seen or not host or host != host.lower().removeprefix("www.")
                    or any(c in host for c in "/:@?#* ") or host.endswith(".")
                    or kind not in {"municipality", "host_date_archive", "host_tree", "dictionary_retail_query", "coded_retail_query", "injected_retail_query", "dashed_retail_query", *PATH_SCOPES, *PATH_LIST_SCOPES, *ROUTE_SHAPES}
                    or kind == "host_tree" and ("." not in host or host in self.host_trees)
                    or kind not in PATH_SCOPES and prefix is not None
                    or kind in PATH_SCOPES and (
                        not isinstance(prefix, str) or not prefix.startswith("/")
                        or (kind != "numbered_slug" and prefix != (prefix.rstrip("/") or "/"))
                        or (kind == "numbered_slug" and "//" in prefix))
                    or kind in PATH_LIST_SCOPES and (
                        not isinstance(paths, list) or not paths or any(
                            not isinstance(path, str) or not re.fullmatch(r"/[A-Za-z0-9_-]+", path)
                            for path in paths))
                    or kind not in PATH_LIST_SCOPES and paths is not None
                    or kind == "numbered_slug" and (
                        type(digits) is not int or not 1 <= digits <= 22
                        or not isinstance(suffix, str) or suffix not in {"", ".html", ".htm"} or prefix == "/" and not suffix)
                    or kind != "numbered_slug" and "suffix" in item
                    or kind != "numbered_slug" and digits is not None
                    or kind in QUERY_SCOPES and (not isinstance(query_key, str)
                                                  or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", query_key))
                    or kind not in QUERY_SCOPES and query_key is not None
                    or len(set(witnesses)) < 2):
                raise ValueError(f"Invalid publisher blocklist scope {name!r}")
            seen.add(name)
            if kind == "host_tree":
                self.host_trees[host] = name
                continue
            registered_domain = ".".join(host.split(".")[-2:])
            feed = (kind in {"eight_digit_headline_feed", "nine_digit_headline_feed"}
                    or kind == "numbered_slug" and prefix == "/feed/" and digits in {8, 9} and not suffix)
            if registered_domain in HEADLINE_NETWORKS and feed:
                self.form_reasons[name] = HEADLINE_FORM
            elif (name, host, kind, prefix, digits, suffix) in SOCIAL_ROUNDUPS:
                self.form_reasons[name] = SOCIAL_FORM
            rules = self.form_rules if name in self.form_reasons else self.rules
            rules[host].append((kind, prefix, name, frozenset(paths or ()), digits, query_key, suffix))
        self.host_tree_suffixes = tuple("." + host for host in self.host_trees)

    def match(self, url):
        """Return a reviewed spam scope for this URL."""
        return self._match(url, self.rules, include_campaign_routes=True)

    def headline_feed_scope(self, url):
        """Return a reviewed exact-host feed scope used in sentence selection."""
        form = self.source_form(url)
        return form[1] if form and form[0] == HEADLINE_FORM else None

    def source_form(self, url):
        """Return (extraction reason, reviewed scope ID) for a sentence-only exclusion."""
        if scope := self._match(url, self.form_rules):
            return self.form_reasons[scope], scope
        return None

    def _match(self, url, by_host, *, include_campaign_routes=False):
        try:
            address = urlsplit(url)
            host = (address.hostname or "").rstrip(".").removeprefix("www.")
        except ValueError:
            return None
        if address.scheme not in {"http", "https"}:
            return None
        rules = by_host.get(host, ())
        path = (unquote(address.path).rstrip("/") or "/") if rules else ""
        for kind, prefix, name, paths, digits, query_key, suffix in rules:
            if kind == "path_prefix" and (prefix == "/" or path == prefix or path.startswith(prefix + "/")):
                return name
            if (kind == "host_date_archive" or kind == "date_archive" and path in paths) and calendar_archive(address.query):
                return name
            if kind == "numbered_clinic_post" and not address.query:
                if (post := CLINIC_POST.fullmatch(path)) and post[1] in paths:
                    return name
            if kind == "numbered_slug" and path.startswith(prefix):
                remainder = path[len(prefix):]
                number = remainder.removesuffix(suffix)
                if (remainder.endswith(suffix) and len(number) == digits
                        and number.isascii() and number.isdecimal()):
                    return name
            if kind in ROUTE_SHAPES and not address.query and ROUTE_SHAPES[kind].fullmatch(path):
                return name
            if kind == "dictionary_retail_query" and path == "/index.php" and re.fullmatch(
                    r"[a-z]{7,14}/[a-z]{6,16}[0-9]{7}\.html", address.query):
                return name
            if kind == "coded_retail_query" and path == "/index.php" and CODED_RETAIL_QUERY.fullmatch(address.query):
                return name
            if kind == "injected_retail_query" and path == "/wander.php" and INJECTED_RETAIL_QUERY.fullmatch(address.query):
                return name
            if kind == "dashed_retail_query" and path == "/wander.php" and DASHED_RETAIL_QUERY.fullmatch(address.query):
                return name
            if kind in QUERY_SCOPES and path == prefix:
                try:
                    args = parse_qs(address.query, keep_blank_values=True, max_num_fields=8)
                except ValueError:
                    continue
                if args.keys() == {query_key} and len(args[query_key]) == 1:
                    value = args[query_key][0]
                    if (kind == "exact_query" and value.strip()
                            or kind == "numeric_query" and re.fullmatch(r"[0-9]{1,12}", value)
                            or kind == "exam_query" and EXAM_OFFER_SLUG.fullmatch(value)
                            or kind == "reverse_exam_query" and REVERSE_EXAM_OFFER_SLUG.fullmatch(value)):
                        return name
            if kind == "municipality":
                location = municipality_route(url)
                if location and path == "/" + "/".join(location):
                    return name
        if not include_campaign_routes:
            return None
        if tree_scope := self.host_trees.get(host):
            return tree_scope
        if self.host_tree_suffixes and host.endswith(self.host_tree_suffixes):
            parent = host.partition(".")[2]
            while parent:
                if tree_scope := self.host_trees.get(parent):
                    return tree_scope
                parent = parent.partition(".")[2]
        if self.generated_retail_routes and not address.query:
            if address.path.endswith((".asp", ".asp/", ".aspx", ".aspx/", ".shtm", ".shtm/", ".shtml", ".shtml/")):
                if (route := GENERATED_RETAIL_CODE_ROUTE.fullmatch(address.path.rstrip("/"))):
                    return f"generated-retail:hexadecimal-{route[2]}-route"
            elif "-" in address.path and DOUBLE_RETAIL_CODE_ROUTE.fullmatch(address.path.rstrip("/")):
                return "generated-retail:paired-hexadecimal-product-codes"
        if not address.query and address.path.endswith((".html", ".htm", ".html/", ".htm/")):
            path_length = len(address.path)
            if (self.root_snippet_filenames and 13 <= path_length <= 15
                    and ROOT_SNIPPET_FILENAME.fullmatch(address.path.rstrip("/"))):
                return "search-snippets:short-alternating-root-filename"
            if (self.code_directory_retail and 24 <= path_length <= 28
                    and CODE_DIRECTORY_RETAIL.fullmatch(address.path.rstrip("/"))):
                return "generated-retail:coded-directory-with-numbered-product"
        if (self.generated_retail_routes or self.retail_six_digit_routes or self.retail_five_digit_routes
                or self.retail_dashed_paths or self.retail_root_paths
                or self.alternating_filename_routes) and not address.query:
            if address.path.endswith((".html", ".htm", ".html/", ".htm/")):
                retail_path = address.path.rstrip("/")
                if self.generated_retail_routes and GENERATED_RETAIL_ROUTE.fullmatch(retail_path):
                    return "generated-retail:seven-digit-dictionary-route"
                if self.retail_dashed_paths and GENERATED_DASHED_RETAIL_PATH.fullmatch(retail_path):
                    return "generated-retail:dashed-item-path"
                if self.alternating_filename_routes and ALTERNATING_FILENAME.fullmatch(retail_path):
                    return "search-snippets:alternating-letter-filename"
                if self.retail_root_paths and (root_retail := ROOT_DICTIONARY_RETAIL_ROUTE.fullmatch(retail_path)):
                    filename, number = root_retail.groups()
                    if ((len(filename) >= 6 or len(number) == 7)
                            and filename.lower() not in ROOT_RETAIL_STANDARD_FILENAMES
                            and not ROOT_RETAIL_DATE.fullmatch(number)):
                        return "generated-retail:dictionary-root-filename"
                match = GENERATED_RETAIL_SIX_DIGIT.fullmatch(retail_path) if self.retail_six_digit_routes else None
                if not match and self.retail_five_digit_routes:
                    match = GENERATED_RETAIL_FIVE_DIGIT.fullmatch(retail_path)
                if match:
                    directory, filename, number = match.groups()
                    directory, filename = directory.lower(), filename.lower()
                    if (directory not in RETAIL_STANDARD_DIRECTORIES and filename not in RETAIL_STANDARD_FILENAMES
                            and filename != directory and not RETAIL_SIX_DIGIT_DATE.fullmatch(number)):
                        width = "five" if len(number) == 5 else "six"
                        return f"generated-retail:{width}-digit-dictionary-route"
        if self.coded_merchandise_leaves and not address.query:
            if ((leaf_path := address.path.rstrip("/")).endswith((".cgi", ".do", ".htm", ".ja", ".jsp", ".page"))
                    and CODED_MERCHANDISE_LEAF.fullmatch(leaf_path)):
                return "generated-retail:coded-merchandise-leaf"
        if self.encoded_location_doorways and not address.query and "_" in address.path:
            location_path = address.path.rstrip("/")
            if (("/entry" in location_path and ENCODED_LOCATION_DOORWAY.fullmatch(location_path))
                    or ("77yI" in location_path and ENCODED_LOCATION_DIRECTORY.fullmatch(location_path))):
                return "location-affiliate:encoded-location-doorway"
        if self.retail_coded_folders and not address.query and address.path.count("/") >= 2:
            coded_path = address.path.rstrip("/")
            bare = CODED_RETAIL_BARE.fullmatch(coded_path) if coded_path[-1:].isdigit() else None
            if ((coded_path.endswith(".htm") and CODED_RETAIL_FOLDER.fullmatch(coded_path))
                    or (coded_path.endswith(".html") and CODED_RETAIL_HTML.fullmatch(coded_path))
                    or (bare and (len(bare[1]) == 5 or 6 <= len(bare[2]) <= 9 or is_ean13(bare[2])))):
                return "generated-retail:coded-merchant-directory"
        if (self.retail_coded_item_routes and not address.query
                and ("-" in address.path or address.path[1:2].isdigit())
                and CODED_RETAIL_ITEM_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:coded-merchant-item-route"
        if (self.compound_directory_retail and not address.query and "/item" in address.path
                and COMPOUND_DIRECTORY_RETAIL_ITEM.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:compound-directory-item-route"
        if (self.compound_directory_retail_cgi and not address.query
                and address.path.endswith((".cgi", ".cgi/"))
                and COMPOUND_DIRECTORY_RETAIL_CGI.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:compound-directory-coded-cgi"
        if (self.hosted_retail_items and not address.query and "/item" in address.path
                and HOSTED_RETAIL_ACCOUNT.fullmatch(host) and HOSTED_RETAIL_ITEM.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:hosted-account-item-route"
        if self.stitched_exam_adverts and address.path.startswith("/test-"):
            exam = STITCHED_EXAM_ADVERT_ROUTE.fullmatch(unquote(address.path).rstrip("/"))
            if exam and JAPANESE_QUERY.search(exam[1]):
                return "search-snippets:stitched-exam-advert-route"
        if self.injected_wordpress_widget and address.path == "/wp-admin/js/widgets/content.php":
            return "generated-retail:injected-wordpress-widget-route"
        if host in self.curation_tree_domains or host.endswith(self.curation_tree_suffixes):
            return "search-snippets:generated-curation-host-tree"
        if address.path in ("", "/", "/search.html") and host.endswith(self.curation_landing_suffixes):
            return "search-snippets:generated-curation-landing"
        if self.retail_pickup:
            if address.path.startswith("/pickup/") and not address.query:
                if RETAIL_PICKUP_ROUTE.fullmatch(address.path.rstrip("/")):
                    return "generated-retail:pickup-product-id"
            if (address.query.startswith("pickup/") and address.path.endswith(".php")
                    and address.path.count("/") == 1):
                if RETAIL_PICKUP_ROUTE.fullmatch("/" + address.query):
                    return "generated-retail:pickup-product-id"
        if (self.categorized_finance_paths and host.endswith((".info", ".xyz")) and not address.query
                and address.path.startswith("/category-") and CATEGORIZED_FINANCE_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:numbered-finance-categories"
        if (self.prefecture_repeat_routes and not address.query and "_" in address.path
                and address.path[1:].partition("/")[0] in REPEATED_LOCALITY_OR_JOB_SLUGS):
            route_path = address.path.rstrip("/")
            if (PREFECTURE_REPEAT_ROUTE.fullmatch(route_path)
                    or PREFECTURE_HYPHEN_AFFILIATE_SUBPAGE.fullmatch(route_path)
                    or PREFECTURE_AFFILIATE_SUBPAGE.fullmatch(route_path)
                    or PREFECTURE_EXTENSIONLESS_AFFILIATE_SUBPAGE.fullmatch(route_path)):
                return "location-affiliate:repeated-prefecture-doorway"
        if self.query_post_routes and not address.query and address.path.startswith("/post/"):
            plus_count = address.path.count("+")
            if plus_count >= (1 if host.endswith(".ru") else 2):
                query_path = unquote(address.path).strip()
                if JAPANESE_QUERY.search(query_path) and QUERY_POST_ROUTE.fullmatch(query_path):
                    return "search-snippets:plus-delimited-query-post"
        if self.spun_automotive_ids and not address.query:
            if (address.path.startswith(("/page_id=", "/post_id=", "/postid", "/kiji_id=", "/article_id="))
                    and SPUN_AUTOMOTIVE_PATH_ID.fullmatch(address.path.rstrip("/"))):
                return "location-affiliate:automotive-id-in-path"
            if address.path.startswith("/id-") and re.fullmatch(r"/id-[0-9]{5}/?", address.path):
                return "location-affiliate:automotive-numbered-id"
        if (self.auto_appraisal_routes and not address.query and address.path.startswith(("/kiji-", "/toukou-"))
                and AUTO_APPRAISAL_DOORWAY.fullmatch(address.path.rstrip("/"))):
            return "location-affiliate:numbered-vehicle-appraisal"
        if (self.loan_machine_routes and not address.query and address.path.startswith(("/loanarea/", "/aifulmap"))
                and LOAN_MACHINE_DOORWAY.fullmatch(address.path.rstrip("/"))):
            return "location-affiliate:numbered-loan-machine-doorway"
        if self.opaque_index_paths and not address.query and address.path.startswith("/index.php/"):
            if (index_path := OPAQUE_INDEX_PATH.fullmatch(address.path.rstrip("/"))):
                if len(OPAQUE_INDEX_DIGITS.findall(index_path[1])) >= 3:
                    return "generated-retail:opaque-index-path"
        if (self.retail_php_routes
                and (address.path in RETAIL_PHP_PATHS
                     or (address.path.startswith("/wp-content/") and WORDPRESS_RETAIL_WRAPPER.fullmatch(address.path)))
                and RETAIL_PHP_QUERY.fullmatch(address.query)):
            return "generated-retail:opaque-php-query"
        if (self.code_directory_retail and address.query.endswith(".html") and address.path.endswith(".php")
                and CODE_DIRECTORY_RETAIL.fullmatch("/" + address.query)):
            return "generated-retail:product-directory-in-php-query"
        if (self.retail_template_query and address.path == "/index.php"
                and RETAIL_TEMPLATE_QUERY.fullmatch(address.query)):
            return "generated-retail:template-query"
        if self.retail_encoded_shoes and "xn-----" in address.path and not address.query:
            if RETAIL_ENCODED_SHOE_LEAF.fullmatch(address.path.rstrip("/").rsplit("/", 1)[-1]):
                return "generated-retail:encoded-shoe-leaf"
        if self.retail_item_slots and not address.query:
            if (address.path.startswith("/getid") and RETAIL_ITEM_SLOT.fullmatch(address.path.rstrip("/"))
                    or "tidm" in address.path and RETAIL_ITEM_SUFFIX.fullmatch(address.path.rstrip("/"))
                    or "/eti" in address.path and RETAIL_INVERTED_ITEM_SLOT.fullmatch(address.path.rstrip("/"))):
                return "generated-retail:coded-item-slot"
        if self.rakuten_affiliate_catalogues and not address.query and "/category" in address.path:
            if RAKUTEN_AFFILIATE_CATALOGUE.fullmatch(address.path.rstrip("/")):
                return "generated-retail:replicated-rakuten-affiliate-catalogue"
        if (self.repeated_php_directories and address.query.endswith((".htm", ".html", "item"))
                and REPEATED_PHP_DIRECTORY.fullmatch(address.path)
                and (RETAIL_PHP_QUERY.fullmatch(address.query) or REPEATED_PHP_ITEM_QUERY.fullmatch(address.query))):
            return "generated-retail:repeated-php-directory"
        if (self.coded_search_ids and address.query.startswith("id=") and "&" not in address.query
                and CODED_ROOT_PHP.fullmatch(address.path) and JAPANESE_QUERY.search(unquote(address.query[3:]))):
            return "search-snippets:coded-filename-and-text-id"
        if (self.number_led_search_routes and address.path[1:2].isdigit()
                and NUMBER_LED_SEARCH_PHP.fullmatch(address.path) and NUMBER_LED_SEARCH_ARGS.fullmatch(address.query)
                and JAPANESE_QUERY.search(unquote(address.query))):
            return "search-snippets:number-led-php-query"
        if (self.xrea_recruitment_routes and host.endswith(".xrea.com") and address.path in ("", "/")
                and XREA_RECRUITMENT_HOST.fullmatch(host) and XREA_RECRUITMENT_QUERY.fullmatch(address.query)):
            return "location-affiliate:xrea-generated-recruitment-project"
        if (self.usefulgoods_routes and host.endswith(".usefulgoods.ru") and not address.query
                and USEFULGOODS_HOST.fullmatch(host) and USEFULGOODS_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:usefulgoods-numbered-network"
        if self.ru_hashed_result_routes and host.endswith(".ru") and not address.query:
            result_path = address.path.rstrip("/")
            if result_path.count("/") >= 2 and RU_HASHED_RESULTS.fullmatch(result_path):
                return "search-snippets:ru-hex-directory-and-number"
            if "-" in result_path and RU_DASHED_HASHED_RESULTS.fullmatch(result_path):
                return "search-snippets:ru-hex-leaf-and-number"
        if (self.ru_number_and_hash and host.endswith(".ru") and not address.query
                and address.path[1:2].isdigit() and "-" in address.path
                and RU_NUMBER_AND_HASH.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:ru-number-and-hex-leaf"
        if (host.endswith(".ru") and not address.query and address.path.startswith("/1")
                and RU_TIMESTAMP_LEAF.fullmatch(address.path)):
            if self.ru_hashed_timestamps and host[10:11] == "." and RU_HASHED_TIMESTAMP_HOST.match(host):
                return "search-snippets:hashed-subdomain-and-timestamp"
            if address.path.startswith(self.ru_timestamp_batches):
                return "search-snippets:repeated-timestamp-batch"
        if (self.ru_negative_snippet_leaves and host.endswith(".ru") and "/-" in address.path
                and RU_NEGATIVE_SNIPPET_LEAF.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:ru-negative-numbered-leaf"
        if (self.marketplace_page_ids and address.path in ("", "/")
                and MARKETPLACE_PAGE_QUERY.fullmatch(address.query)):
            return "generated-retail:product-code-in-page-id"
        if (self.casino_site_routes and host.endswith(".site") and not address.query
                and address.path[1:2].isdigit() and CASINO_SITE_HOST.fullmatch(host)
                and CASINO_SITE_NUMBERED_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:casino-site-numbered-route"
        if (self.opaque_xyz_leaves and host.endswith(".xyz") and host.count(".") == 1 and not address.query
                and XYZ_OPAQUE_NUMBERED_LEAF.fullmatch(address.path.rstrip("/"))):
            return "location-affiliate:xyz-opaque-numbered-entry"
        if (self.waken_retail_routes and address.path == "/waken/page.php"
                and WAKEN_RETAIL_QUERY.fullmatch(address.query)):
            return "generated-retail:bare-waken-product-query"
        if (self.toy_catalogue_routes and address.path.startswith("/jimu/") and not address.query
                and KEYWORD_TOY_CATALOGUE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:coded-toy-keyword-catalogue"
        if (self.desertful_retail_routes and address.path.startswith(("/desertful/", "/spermophyta/"))
                and not address.query and NUMBERED_DICTIONARY_CATALOGUE.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:numbered-dictionary-catalogue"
        if (self.numbered_catalogue_directories and len(host) in (9, 10, 12) and not address.query
                and address.path.endswith((".html", ".html/")) and NUMBERED_CATALOGUE_HOST.fullmatch(host)):
            route = NUMBERED_CATALOGUE_PATH.fullmatch(address.path.rstrip("/"))
            if route and route[1] in self.numbered_catalogue_directories:
                return "generated-retail:reused-numbered-catalogue-directory"
            if (route and self.numbered_catalogue_storefronts and host.endswith((".tw", ".tokyo"))
                    and address.hostname.startswith("www.") and route[1] not in RETAIL_STANDARD_DIRECTORIES):
                return "generated-retail:numbered-catalogue-storefront"
        if self.numbered_question_sites and not address.query and host.endswith(".wang"):
            question_path = unquote(address.path).rstrip("/")
            if (NUMBERED_QUESTION_HOST.fullmatch(host) and question_path.count("/") == 1
                    and JAPANESE_QUERY.search(question_path)):
                return "word-salad:numbered-question-site"
        if (self.spun_category_articles and address.path.startswith("/cat") and not address.query
                and host.endswith((".com", ".net", ".org"))
                and SPUN_CATEGORY_ARTICLE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:five-digit-category-affiliate"
        if (self.spun_fx_affiliate_routes and not address.query and address.path.startswith(("/fx", "/titanfx"))
                and SPUN_FX_AFFILIATE_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:spun-fx-affiliate-route"
        if (self.brand_snippet_asp_routes and address.path.endswith(".asp")
                and BRAND_SNIPPET_ASP.fullmatch(address.path)):
            key, _, item = address.query.partition("=")
            if not address.query or key.lower() == address.path[1:-4].lower() + "id" and item.isdecimal():
                return "search-snippets:branded-asp-montage"
        if self.lookalike_wp_routes and address.path == "/wp-conflg.php":
            return "generated-retail:lookalike-wordpress-catalogue"
        if (self.numbered_co_snippets and len(host) in (8, 9) and host.endswith(".co") and not address.query
                and address.path[1:2].isdigit() and address.path.endswith((".html", ".html/"))
                and SHORT_CO_SNIPPET_HOST.fullmatch(host)):
            numbered_path = unquote(address.path).rstrip("/")
            if NUMBERED_JAPANESE_HTML.fullmatch(numbered_path) and JAPANESE_QUERY.search(numbered_path):
                return "search-snippets:numbered-co-keyword-page"
        if (self.coded_dictionary_retail_leaves and not address.query and "-" in address.path
                and CODED_DICTIONARY_RETAIL_LEAF.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:double-code-dictionary-leaf"
        if (self.generated_fashion_item_routes and not address.query and address.path.startswith("/fashion/fashion_")
                and GENERATED_FASHION_ITEM.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:repeated-fashion-item-directory"
        if (self.two_hash_php_routes and address.query.startswith("/") and address.path.startswith("/el")
                and TWO_HASH_PHP_PATH.fullmatch(address.path) and TWO_HASH_PHP_QUERY.fullmatch(address.query)
                and len(QUERY_HEX_TOKEN.findall(address.query)) >= 2):
            return "generated-retail:two-hash-php-query"
        if host in self.loan_affiliate_host_trees or host.endswith(self.loan_affiliate_host_suffixes):
            return "location-affiliate:nested-loan-host-tree"
        if (self.marketplace_mirror_routes and not address.query and address.path.startswith("/g")
                and MARKETPLACE_MIRROR_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:marketplace-mirror-product"
        if host.endswith(".xyz"):
            if self.xyz_station_city_routes and XYZ_STATION_HOST.fullmatch(host):
                return "location-affiliate:xyz-station-affiliate-host"
            if self.xyz_numbered_affiliate and host.startswith("pna") and XYZ_NUMBERED_AFFILIATE_HOST.fullmatch(host):
                return "location-affiliate:xyz-numbered-affiliate-network"
            if not address.query:
                if (self.xyz_short_feed_posts and XYZ_SHORT_FEED_HOST.fullmatch(host)
                        and XYZ_SHORT_FEED_POST.fullmatch(address.path.rstrip("/"))):
                    return "search-snippets:xyz-short-numbered-feed"
                if (self.xyz_numbered_keywords and address.path[3:4] == "/"
                        and XYZ_SHORT_KEYWORD_HOST.fullmatch(host)):
                    keyword_path = unquote(address.path).rstrip("/")
                    if XYZ_NUMBERED_KEYWORD.fullmatch(keyword_path) and JAPANESE_QUERY.search(keyword_path):
                        return "search-snippets:xyz-numbered-keyword-section"
                if (self.xyz_station_city_routes and host.endswith(("-city.xyz", "-station.xyz"))
                        and XYZ_NUMBERED_LOCALITY.fullmatch(address.path.rstrip("/"))):
                    if host.endswith("-city.xyz") and XYZ_CITY_HOST.fullmatch(host):
                        return "location-affiliate:xyz-city-numbered-entry"
                    if host.endswith("-station.xyz"):
                        return "location-affiliate:xyz-station-numbered-entry"
        if host.endswith(".work") and not address.query and WORK_KEYWORD_HOST.fullmatch(host):
            if address.path.endswith((".html", ".html/")):
                doorway = unquote(address.path).rstrip("/")
                if self.postal_screening_doorways and POSTAL_SCREENING_DOORWAY.fullmatch(doorway):
                    return "location-affiliate:station-postal-screening-doorway"
                if self.childcare_job_doorways and CHILDCARE_JOB_DOORWAY.fullmatch(doorway):
                    return "location-affiliate:station-childcare-job-doorway"
        if (self.locality_offer_routes and not address.query
                and ("にお住" in address.path or address.path.startswith("/%") and ENCODED_LOCALITY_OFFER.search(address.path))
                and LOCALITY_OFFER_HEADING.fullmatch(unquote(address.path).rstrip("/"))):
            return "location-affiliate:repeated-offer-heading"
        if (self.coded_keyword_subdirectories and not address.query
                and address.path.startswith(("/forum/", "/journal/", "/blog/", "/docs/"))):
            keyword_path = unquote(address.path).rstrip("/")
            if CODED_KEYWORD_SUBDIRECTORY.fullmatch(keyword_path) and JAPANESE_QUERY.search(keyword_path):
                return "search-snippets:keyword-subdirectory-with-campaign-code"
        if self.coded_nested_keyword_routes and not address.query and "-" in address.path:
            if prefix := CODED_NESTED_KEYWORD_PREFIX.match(address.path):
                slug = unquote(address.path[prefix.end():]).rstrip("/")
                if 4 <= len(slug) <= 150 and "/" not in slug and JAPANESE_QUERY.search(slug):
                    return "search-snippets:nested-keyword-with-campaign-code"
        if (self.section_finance_routes and host.endswith(".space") and address.path.startswith("/section-")
                and not address.query and SECTION_FINANCE_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:numbered-finance-sections"
        if (self.travel_template_routes and "/post_" in address.path and not address.query
                and TRAVEL_TEMPLATE_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "location-affiliate:travel-keyword-collage"
        if (self.regional_numbered_collages and address.path.startswith(("/kanto/", "/kinki/"))
                and not address.query and REGIONAL_NUMBERED_COLLAGE.fullmatch(address.path.rstrip("/"))):
            return "location-affiliate:regional-numbered-collage"
        if (self.bank_template_routes and address.path.startswith(("/kinri/", "/ginkokinri/"))
                and not address.query and BANK_TEMPLATE_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "location-affiliate:bank-keyword-collage"
        if (self.slotted_keyword_pages and address.path.startswith("/pos201_k") and not address.query
                and SLOTTED_KEYWORD_PAGE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:slotted-keyword-page"
        if (self.numbered_php_articles and address.path.startswith("/article") and address.path.endswith(".php")
                and NUMBERED_PHP_ARTICLE.fullmatch(address.path) and NUMBERED_PHP_ACCOUNT.fullmatch(host)):
            return "search-snippets:hosted-numbered-php-article"
        if (self.paginated_keyword_catalogues and not address.query
                and host.endswith((".geo.jp", ".coresv.com")) and "s2p" in address.path
                and PAGINATED_KEYWORD_CATALOGUE.fullmatch(unquote(address.path).rstrip("/"))):
            return "search-snippets:paginated-retail-keyword-catalogue"
        if (self.forum_query_collages and address.path.endswith(("/page.php", "/viewtopic.php", "/article.php", "/archive.php"))
                and address.query.count("-") >= 3 and CODED_ARCHIVE_SUFFIX_QUERY.fullmatch(address.query)
                and JAPANESE_QUERY.search(unquote(address.query))):
            return "search-snippets:archive-query-with-coded-suffix"
        if self.forum_query_collages and address.path.endswith(("/article.php", "/archive.php")):
            if CODED_ARCHIVE_NAMED_QUERY.fullmatch(address.query) or (
                    CODED_SITE_QUERY.match(address.query) and "&" not in address.query
                    and JAPANESE_QUERY.search(unquote(address.query))):
                return "search-snippets:coded-article-or-archive-query"
        if self.forum_query_collages and address.path.endswith("/viewtopic.php"):
            if CODED_SITE_QUERY.match(address.query) or CODED_ARCHIVE_NAMED_QUERY.fullmatch(address.query):
                return "search-snippets:coded-forum-query"
            if (address.query.startswith("id=") and "&" not in address.query
                    and JAPANESE_QUERY.search(unquote(address.query[3:]))):
                return "search-snippets:text-in-forum-id"
        if (self.forum_query_collages and address.path.endswith(".php") and address.query.count("-") >= 2
                and CODED_ARCHIVE_NAMED_QUERY.fullmatch(address.query)
                and JAPANESE_QUERY.search(unquote(address.query))):
            return "search-snippets:php-with-prefixed-keyword-query"
        if (self.host_mirrored_retail_paths and not address.query
                and len(address.path) > 1 and address.path[1].isdigit()):
            mirrored_path = address.path.rstrip("/")
            if (mirrored := HOST_MIRRORED_RETAIL_PATH.fullmatch(mirrored_path)):
                if host.startswith(mirrored[1]):
                    return "generated-retail:host-mirrored-numbered-directory"
            if (leaf := HOST_MIRRORED_RETAIL_LEAF.fullmatch(mirrored_path)):
                prefix_length = 3 if host.find(".") == 3 else 4
                if host.startswith(leaf[2][:prefix_length]) and not YEAR_MONTH_URL_NUMBER.fullmatch(leaf[1]):
                    return "generated-retail:host-mirrored-numbered-leaf"
            if mirrored_path.count("-") >= 2 and (leaf := HOST_MIRRORED_DASHED_LEAF.fullmatch(mirrored_path)):
                if host.startswith(leaf[2]) and not YEAR_MONTH_URL_NUMBER.fullmatch(leaf[1]):
                    return "generated-retail:host-mirrored-numbered-leaf"
        if (self.screen_recorder_routes and not address.query
                and address.path.startswith(("/cam-recorder/", "/screen-recorder"))
                and SCREEN_RECORDER_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:repeated-screen-recorder-keywords"
        if self.coded_site_php and CODED_SITE_QUERY.match(address.query):
            if CODED_SITE_PHP.fullmatch(address.path) or CODED_SEARCH_DIRECTORY_PHP.fullmatch(address.path):
                return "search-snippets:coded-site-php"
            if ("&" not in address.query and address.path.endswith(".php")
                    and (address.query.count("-") >= 2 or CODED_ROOT_PHP.fullmatch(address.path))
                    and JAPANESE_QUERY.search(unquote(address.query))):
                return "search-snippets:coded-site-php"
        if (self.numbered_casino_routes and address.path.startswith("/onlinecasino/")
                and not address.query and NUMBERED_ONLINE_CASINO_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:numbered-casino-game-injections"
        if (self.nested_keyword_routes and not address.query and address.path.count("_") >= 2
                and address.path.endswith((".html", ".html/")) and address.path[11:12] == "/"):
            keyword_path = unquote(address.path).rstrip("/")
            if NESTED_KEYWORD_ROUTE.fullmatch(keyword_path) and JAPANESE_QUERY.search(keyword_path):
                return "search-snippets:nested-underscore-keywords"
        if (self.generated_keyword_code_routes and not address.query and address.path[11:12] == "/"
                and address.path.endswith((".html", ".html/"))):
            keyword_path = unquote(address.path).rstrip("/")
            if GENERATED_KEYWORD_CODE_ROUTE.fullmatch(keyword_path) and JAPANESE_QUERY.search(keyword_path):
                return "word-salad:encoded-keyword-article"
        if (self.casino_headline_routes and "k8-" in address.path
                and CASINO_HEADLINE_ROUTE.fullmatch(unquote(address.path).rstrip("/"))):
            return "search-snippets:casino-brand-inserted-in-headlines"
        if (self.xyz_split_municipalities and host.endswith(".xyz") and host.count(".") == 1
                and not address.query
                and address.path.strip("/").count("/") == 1 and municipality_route(url)):
            return "location-affiliate:xyz-prefecture-and-municipality"
        if (self.xyz_doorways and host.endswith(".xyz") and XYZ_DOORWAY_HOST.fullmatch(host)
                and not address.query and address.path.endswith((".html", ".html/"))
                and XYZ_DOORWAY_ROUTE.fullmatch(unquote(address.path).rstrip("/"))):
            return "location-affiliate:xyz-municipality-or-station-doorway"
        if (self.numbered_dating_php and host.endswith((".com", ".org", ".net")) and not address.query
                and address.path.endswith(".php") and NUMBERED_DATING_PHP.fullmatch(address.path)):
            return "affiliate-dating:numbered-php-leaf"
        if (self.generated_forum_topics and address.path.startswith(("/forum/general-discussion", "/forum/welcome-to-the-forum/"))
                and not address.query and GENERATED_FORUM_TOPIC.fullmatch(address.path.rstrip("/"))
                and any(c in address.path for c in ("kazino", "casino", "bonasu", "bitutokoin", "bitokoin", "surotuto", "teburu", "buratukuziyatuku"))):
            return "search-snippets:injected-general-discussion-topic"
        if (self.injected_forum_categories and not address.query and address.path.startswith("/forum/")
                and INJECTED_FORUM_TOPIC.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:injected-forum-category-topic"
        if (self.four_part_retail_routes and not address.query and address.path[5:6] == "/"
                and address.path.count("_") == 3 and FOUR_PART_RETAIL_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:four-part-coded-product-route"
        if (self.nested_coded_retail and not address.query and address.path.count("_") == 2
                and NESTED_CODED_RETAIL_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:nested-coded-product-route"
        if (self.regional_profile_boards and not address.query and address.path.startswith("/girls/")
                and REGIONAL_PROFILE_BOARD.fullmatch(unquote(address.path).rstrip("/"))):
            return "location-affiliate:regional-profile-board"
        if (self.opaque_casino_leaf and address.path.startswith(("/archives/", "/casino/"))
                and not address.query):
            casino_path = unquote(address.path).rstrip("/")
            if OPAQUE_CASINO_LEAF.fullmatch(casino_path) and JAPANESE_QUERY.search(casino_path):
                return "search-snippets:casino-opaque-filename-extension"
        if (self.work_locality_routes and host.endswith(".work") and WORK_KEYWORD_HOST.fullmatch(host)
                and not address.query and address.path.endswith((".html", ".html/"))
                and WORK_LOCALITY_ROUTE.fullmatch(unquote(address.path).rstrip("/"))):
            return "location-affiliate:work-prefecture-and-municipality"
        if (self.host_mirrored_php and address.path.endswith(".php") and "_" in address.path
                and not address.query):
            mirrored_php = HOST_MIRRORED_PHP.fullmatch(address.path)
            if mirrored_php and host.startswith(mirrored_php[1] + "."):
                return "affiliate-dating:host-mirrored-php-leaf"
        if (self.xyz_keyword_routes and host.endswith(".xyz") and XYZ_KEYWORD_HOST.fullmatch(host)
                and not address.query and address.path.count("-") >= 2
                and (len(host) == 10 or address.path.endswith((".html", ".html/")))):
            keyword_path = unquote(address.path).rstrip("/")
            if DASHED_KEYWORD_ROUTE.fullmatch(keyword_path) and JAPANESE_QUERY.search(keyword_path):
                return "search-snippets:xyz-dash-delimited-keywords"
        if (self.co_keyword_routes and host.endswith(".co") and SHORT_CO_SNIPPET_HOST.fullmatch(host)
                and not address.query and address.path.count("-") >= 2):
            keyword_path = unquote(address.path).rstrip("/")
            if DASHED_KEYWORD_ROUTE.fullmatch(keyword_path) and JAPANESE_QUERY.search(keyword_path):
                return "search-snippets:co-dash-delimited-keywords"
        if (self.regional_job_routes and host.startswith("xn--") and not address.query
                and REGIONAL_JOB_HOST.fullmatch(host)):
            job_route = REGIONAL_JOB_ROUTE.fullmatch(address.path.rstrip("/"))
            if job_route and job_route[1] in REGIONAL_JOB_CATEGORIES:
                return "affiliate-jobs:regional-punycode-doorway"
        if (self.work_keyword_routes and host.endswith(".work") and WORK_KEYWORD_HOST.fullmatch(host)
                and not address.query and address.path.count("_") >= 2):
            keyword_path = unquote(address.path).rstrip("/")
            if WORK_KEYWORD_ROUTE.fullmatch(keyword_path) and JAPANESE_QUERY.search(keyword_path):
                return "search-snippets:work-underscore-keyword-route"
        if (self.root_underscore_keywords and not address.query and address.path.count("_") >= 2
                and address.path.endswith((".htm", ".html", ".htm/", ".html/"))):
            keyword_path = unquote(address.path).rstrip("/")
            if ROOT_UNDERSCORE_KEYWORDS.fullmatch(keyword_path) and JAPANESE_QUERY.search(keyword_path):
                return "search-snippets:root-underscore-keyword-route"
        if (self.golf_prefecture_posts and "golf" in host and host.endswith((".com", ".net"))
                and not address.query and GOLF_PREFECTURE_POST.fullmatch(unquote(address.path).rstrip("/"))):
            return "location-affiliate:prefecture-golf-keyword-directory"
        if self.ru_numeric_subdomains and host[0:1].isdigit() and RU_NUMERIC_SUBDOMAIN.fullmatch(host):
            return "search-snippets:ru-numeric-subdomain"
        if (self.ru_numeric_roots and host.endswith(".ru") and host.count(".") == 1
                and not address.query and RU_NUMERIC_ROOT.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:ru-numeric-root"
        if (self.regional_beauty_doorways and host.startswith("buy") and host.endswith(".xyz")
                and not address.query and REGIONAL_BEAUTY_HOST.fullmatch(host)
                and REGIONAL_BEAUTY_SLUG.fullmatch(unquote(address.path).rstrip("/"))):
            return "location-affiliate:regional-beauty-doorway"
        if (self.sideline_campaign_routes and host.startswith("sideline-") and host.endswith(".info")
                and SIDELINE_CAMPAIGN_HOST.fullmatch(host)
                and address.path.startswith("/catalog/")):
            return "affiliate-jobs:sideline-generated-catalogue"
        if self.injected_work_routes and address.path.startswith("/naishokushi-ruh") and not address.query:
            job_path = unquote(address.path).rstrip("/")
            if INJECTED_WORK_SLUG.fullmatch(job_path) and JAPANESE_QUERY.search(job_path):
                return "affiliate-jobs:injected-piecework-slug"
        if (self.beauty_affiliate_leaf and host.startswith("buy-") and BEAUTY_AFFILIATE_HOST.fullmatch(host)
                and not address.query and BEAUTY_AFFILIATE_LEAF.fullmatch(unquote(address.path).rstrip("/"))):
            return "beauty-affiliate:body-part-pipe-slug"
        if (self.affiliate_job_paths and address.path.startswith("/cate_") and host.endswith(".info")
                and not address.query
                and AFFILIATE_JOB_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "affiliate-jobs:coded-category-and-content"
        if self.coded_id_leaves and address.path.startswith("/id-") and not address.query:
            id_leaf = unquote(address.path).rstrip("/")
            if CODED_ID_LEAF.fullmatch(id_leaf) and JAPANESE_QUERY.search(id_leaf):
                return "search-snippets:coded-japanese-id-leaf"
        if (self.regional_health_job_routes and host.startswith("xn--") and host.count(".") == 1
                and not address.query and "_" in address.path):
            job_path = PREFECTURE_REPEAT_ROUTE.fullmatch(address.path.rstrip("/"))
            if job_path and (job_path[1] == "helper" or job_path[1].endswith("kyujin")):
                return "affiliate-jobs:regional-health-job-slots"
            if "_b/" in address.path and (locality := ENCODED_LOCALITY_AFFILIATE_ROUTE.fullmatch(address.path.rstrip("/"))):
                if locality[1] in ROMANIZED_PREFECTURES:
                    return "location-affiliate:encoded-prefecture-and-municipality"
        if (self.coded_manga_routes and "/details/manga-b" in address.path and not address.query
                and CODED_MANGA_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:coded-manga-catalogue-route"
        if (self.netgamers_doorways and host.endswith(".netgamers.xyz")
                and NETGAMERS_DOORWAY_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "netgamers.xyz:generated-video-doorways"
        if host in self.snippet_project_namespaces and not address.query:
            root_path = address.path.rstrip("/")
            if root_path and SHORT_SNIPPET_PROJECT_ROUTE.fullmatch(root_path):
                return f"{host}:generated-snippet-projects"
        if self.snippet_project_namespaces and host.find(".") == 4 and host[5:] in self.snippet_project_namespaces:
            project = host[:4]
            if project.isascii() and project.isalpha():
                return f"{host[5:]}:generated-snippet-projects"
        if (self.somee_dated_snippets and host.endswith(".somee.com") and not address.query
                and SOMEE_DATED_SNIPPET_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:somee-dated-listing"
        if (self.somee_snippet_routes and host.endswith(".somee.com") and SOMEE_SNIPPET_HOST.fullmatch(host)
                and not address.query and SOMEE_SNIPPET_ROUTE.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:somee-coded-japanese-route"
        if self.short_snippet_routes and host.find(".") == 4 and not address.query and host.endswith((".ru", ".site")):
            project = SHORT_SNIPPET_PROJECT_HOST.fullmatch(host)
            if (project and project[1] not in STANDARD_SUBDOMAINS
                    and SHORT_SNIPPET_PROJECT_ROUTE.fullmatch(address.path.rstrip("/") or "/")):
                return "search-snippets:short-project-and-opaque-path"
        if (self.ru_hashed_result_routes and host.endswith(".ru") and not address.query
                and address.path[1:2].isdigit() and RU_NUMBERED_HASH.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:ru-number-and-hex-leaf"
        if (self.ru_root_hash_routes and host.endswith(".ru") and not address.query
                and 10 <= len(address.path) <= 16 and RU_ROOT_HASH.fullmatch(address.path.rstrip("/"))):
            return "search-snippets:ru-root-hex-leaf"
        if (self.ru_numbered_merchant_routes and host.endswith(".ru") and not address.query
                and RU_NUMBERED_MERCHANT_LEAF.fullmatch(address.path.rstrip("/"))):
            return "generated-retail:ru-numbered-merchant-leaf"
        if (self.firebase_project_stems or self.firebase_cbd_routes or self.firebase_numbered_routes) and host.endswith((".web.app", ".firebaseapp.com")):
            project, _, suffix = host.partition(".")
            if suffix in {"web.app", "firebaseapp.com"}:
                if project not in self.firebase_project_stems:
                    for width in (4, 3, 5):
                        stem, ending = project[:-width], project[-width:]
                        if stem in self.firebase_project_stems and ending.isascii() and ending.isalpha():
                            return f"firebase:{stem}-snippet-network"
                if not address.query:
                    path = address.path.rstrip("/")
                    if self.firebase_numbered_routes and (
                            FIREBASE_NUMBERED_ROUTE.fullmatch(path) or FIREBASE_NUMERIC_LEAF.fullmatch(path)):
                        return "firebase:numbered-snippet-route"
                    if self.firebase_numbered_routes and FIREBASE_CODED_DIRECTORY_ROUTE.fullmatch(path):
                        return "firebase:coded-directory-and-snippet-path"
                    if (self.firebase_numbered_routes and len(project) == 6 and project.startswith("jp")
                            and project.isascii() and project.isalpha() and FIREBASE_SHORT_JP_ROUTE.fullmatch(path)):
                        return "firebase:jp-project-and-download-path"
                    if self.firebase_cbd_routes and not self.firebase_numbered_routes and FIREBASE_CBD_ROUTE.fullmatch(path):
                        return "firebase:cbd-scraped-snippet-route"
        return None

    def receipt(self):
        files = ("spam_publisher_blocklist.py", "regional_rewrite.py", "template_index.py",
                 "locality_templates.py", "jp_municipalities.txt")
        return {"registry_sha256": self.sha256, "evidence_revision": self.revision,
                "files_sha256": {name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                 for name in files}}
