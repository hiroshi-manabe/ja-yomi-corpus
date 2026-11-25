import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import quote

from spam_publisher_blocklist import PublisherBlocklist, SOCIAL_FORM


class PublisherBlocklistTests(unittest.TestCase):
    def test_compound_directory_coded_cgi_and_verified_host_scopes(self):
        screen = PublisherBlocklist()
        self.assertEqual(
            screen.match("https://example.org/homochromouscbcd/bbbcff5462417.cgi"),
            "generated-retail:compound-directory-coded-cgi",
        )
        for path in (
            "/homochromous/bbbcff5462417.cgi",
            "/homochromouscbcd/bbbcff546241.cgi",
            "/homochromouscbcd/bbbcff5462417.cgi?mode=preview",
        ):
            self.assertIsNone(screen.match("https://example.org" + path))
        for host, family in (
            ("nmfabu.xyz", "assembled-search-result-collages"),
            ("iste2010.org", "unrelated-prose-in-keyword-slots"),
        ):
            self.assertEqual(screen.match(f"https://{host}/other/path"), f"{host}:{family}")
            self.assertIsNone(screen.match(f"https://other.{host}/other/path"))

    def test_numbered_snippet_sections_and_short_location_headlines(self):
        screen = PublisherBlocklist()
        snippet = quote("宿泊のキャンセル規定")
        self.assertEqual(screen.match(f"https://laesgh.xyz/12/{snippet}.html"),
                         "search-snippets:xyz-numbered-keyword-section")
        self.assertIsNone(screen.match(f"https://laesgh.xyz/2020/{snippet}.html"))
        self.assertIsNone(screen.match(f"https://laesgh.net/12/{snippet}.html"))
        self.assertIsNone(screen.match("https://laesgh.xyz/12/about.html"))
        for title in ("長崎県対馬市にお住いのあなたに人気の引", "長崎県対馬市にお住いのあなたに、安心して外壁"):
            self.assertEqual(screen.match("https://example.net/" + quote(title)),
                             "location-affiliate:repeated-offer-heading")
        self.assertIsNone(screen.match("https://example.net/" + quote("長崎県対馬市の観光地")))

    def test_hex_search_parameter_and_corroborated_whole_hosts(self):
        screen = PublisherBlocklist()
        search = quote("オイルの交換")
        self.assertEqual(screen.match(f"https://example.org/oy8nv.php?5bc48d={search}"),
                         "search-snippets:coded-site-php")
        self.assertIsNone(screen.match(f"https://example.org/entry.php?5bc48d={search}"))
        topic = quote("学校-制度-仕組み")
        for script in ("page.php", "a0fv2q1.php", "nidpz.php", "docs/fs94kj.php", "site/page.php"):
            self.assertEqual(screen.match(f"https://example.org/{script}?5bc48d={topic}"),
                             "search-snippets:coded-site-php")
        self.assertIsNone(screen.match(f"https://example.org/page.php?5bc48d={topic}&mode=1"))
        self.assertEqual(screen.match("http://www.knieja.home.pl/top.l4eydq3rv.php"),
                         "knieja.home.pl:automated-retail-montages")
        self.assertIsNone(screen.match("http://www.knieja.home.pl/top.php"))
        self.assertEqual(screen.match("https://elewarr.com.pl/about"),
                         "elewarr.com.pl:automated-fashion-montages")
        self.assertIsNone(screen.match("https://example.org/oy8nv.php?5bc48d=739"))
        self.assertEqual(screen.match("https://sibormf.biz/offer"),
                         "sibormf.biz:cloned-shops-with-fashion-text")
        self.assertEqual(screen.match("https://furiesfire.com/about"),
                         "furiesfire.com:location-swapped-loan-affiliate")
        self.assertEqual(screen.match("https://platinum-invest.xyz/about"),
                         "platinum-invest.xyz:location-swapped-spun-hair-care")

    def test_coded_merchandise_leaves_keep_nearby_publisher_routes(self):
        screen = PublisherBlocklist()
        reason = "generated-retail:coded-merchandise-leaf"
        for url in ("http://hagio.ed.jp/electronic/demand.s41cnp3jk.cgi",
                    "http://example.com/may/743fza3kk.jsp",
                    "http://example.com/09/641zlr41y.ja"):
            self.assertEqual(screen.match(url), reason)
        self.assertIsNone(screen.match("http://hagio.ed.jp/school/index.cgi"))
        self.assertIsNone(screen.match("http://example.com/may/743fza3kk.html"))
        self.assertEqual(screen.match("https://tulipanos.net/news"), "tulipanos.net:locally-swapped-moving-spam")
        self.assertEqual(screen.match("https://ugolochek.ru/yboys/title"),
                         "ugolochek.ru:clipped-comic-promo-montages")
        self.assertIsNone(screen.match("https://ugolochek.ru/about"))
        self.assertEqual(screen.match("https://pet-training.info/entry0819/"), "pet-training.info:spun-reviews")
        self.assertIsNone(screen.match("https://pet-training.info/entry819/"))

    def test_numbered_network_and_retail_or_archive_suffix_variants(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://nmh.usefulgoods.ru/219262/26"),
                         "search-snippets:usefulgoods-numbered-network")
        self.assertEqual(screen.match("https://dpf.usefulgoods.ru/357966-74"),
                         "search-snippets:usefulgoods-numbered-network")
        self.assertIsNone(screen.match("https://shop.usefulgoods.ru/357966-74"))
        self.assertIsNone(screen.match("https://nmh.usefulgoods.ru/news/"))
        archive = "https://example.com/archive.php?id=" + quote("豆腐-保管-冷凍-0b698a")
        self.assertEqual(screen.match(archive), "search-snippets:archive-query-with-coded-suffix")
        self.assertIsNone(screen.match(archive.replace("0b698a", "abcdea")))
        self.assertEqual(screen.match("http://example.com/phkd20794getidm.html"),
                         "generated-retail:coded-item-slot")
        self.assertEqual(screen.match("http://example.com/items/fdh2891aesdtidm.html"),
                         "generated-retail:coded-item-slot")
        self.assertEqual(screen.match("http://example.com/161680qvmwetidm64m"), "generated-retail:coded-item-slot")
        self.assertEqual(screen.match("http://example.com/ywoijmf10333betidm69ljb"),
                         "generated-retail:coded-item-slot")
        self.assertIsNone(screen.match("http://example.com/browse/phkd20794getidm.html"))
        self.assertEqual(screen.match("http://jessicakingforsenate.com/2019/12/23/archive"),
                         "jessicakingforsenate.com:dated-locality-keyword-montages")
        self.assertIsNone(screen.match("http://jessicakingforsenate.com/2019/12/24/archive"))

    def test_short_retail_filenames_and_postal_screening_campaign(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("http://example.org/idly1146807.html"),
                         "generated-retail:dictionary-root-filename")
        self.assertIsNone(screen.match("http://example.org/idly114680.html"))
        self.assertIsNone(screen.match("http://example.org/news1146807.html"))
        self.assertEqual(screen.match("http://example.org/condemningcaae/debfdc822068.asp"),
                         "generated-retail:hexadecimal-asp-route")
        self.assertIsNone(screen.match("http://example.org/condemningcaae/debfdc82068.aspx"))
        slug = quote("新芝浦駅のHIV郵送検査.html")
        self.assertEqual(screen.match(f"https://defend-plate.work/{slug}"),
                         "location-affiliate:station-postal-screening-doorway")
        self.assertIsNone(screen.match(f"https://hospital.example.org/{slug}"))
        self.assertIsNone(screen.match("https://defend-plate.work/about"))

    def test_numeric_subdomain_scope_leaves_parent_and_named_subdomains(self):
        screen = PublisherBlocklist()
        reason = "search-snippets:ru-numeric-subdomain"
        self.assertEqual(screen.match("http://545938877.anatoly-zakhvatov.ru/_nafaret.php?category=81"),
                         reason)
        self.assertEqual(screen.match("http://31300921.ottomansteak.ru/about"), reason)
        self.assertIsNone(screen.match("http://anatoly-zakhvatov.ru/about"))
        self.assertIsNone(screen.match("http://press.anatoly-zakhvatov.ru/about"))
        self.assertIsNone(screen.match("http://545938877.anatoly-zakhvatov.com/about"))

    def test_directories_and_php_campaigns_require_codes_and_preserve_dated_prose(self):
        screen = PublisherBlocklist()
        query = quote("影法師-例文")
        self.assertEqual(screen.match(f"https://example.com/docs/nfhb1.php?tag=675607-{query}"),
                         "search-snippets:php-with-prefixed-keyword-query")
        self.assertIsNone(screen.match(f"https://example.com/docs/nfhb1.php?tag={query}"))
        self.assertIsNone(screen.match(f"https://example.com/docs/nfhb1.php?tag=675607-{query}&page=1"))
        self.assertEqual(screen.match("https://example.com/edgy/gorge819859.html"),
                         "generated-retail:six-digit-dictionary-route")
        self.assertIsNone(screen.match("https://example.com/diet/cloudbread160226.html"))
        self.assertIsNone(screen.match("https://example.com/html/easteurope202005.html"))
        self.assertEqual(screen.match("https://example.com/kojitu/26842dfub50346"),
                         "generated-retail:coded-merchant-directory")
        self.assertIsNone(screen.match("https://example.com/kojitu/6842dfub50346"))
        self.assertEqual(screen.match("https://butszo.sakura.ne.jp/about"),
                         "butszo.sakura.ne.jp:cloned-merchant-archive")
        self.assertEqual(screen.match("https://komachan3.m42.coreserver.jp/www.fairoakschickenfestival.com/"),
                         "komachan3.m42.coreserver.jp:injected-reviews-beneath-domain-path")
        self.assertIsNone(screen.match("https://komachan3.m42.coreserver.jp/about"))

    def test_station_childcare_and_numbered_affiliate_scopes(self):
        screen = PublisherBlocklist()
        path = quote("様舞駅の保育園求人.html")
        self.assertEqual(screen.match(f"http://sometime-knee.work/{path}"),
                         "location-affiliate:station-childcare-job-doorway")
        self.assertIsNone(screen.match(f"http://school.example.org/{path}"))
        self.assertIsNone(screen.match("http://sometime-knee.work/about"))
        self.assertEqual(screen.match("https://andyostrowski.com/deaikeisite-8836/"),
                         "andyostrowski.com:location-swapped-dating-affiliate")
        self.assertIsNone(screen.match("https://andyostrowski.com/about"))

    def test_ru_search_networks_match_hashes_and_default_numbered_paths(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("http://axbi.diannka.ru/6/77656aeb4e6"),
                         "search-snippets:ru-number-and-hex-leaf")
        self.assertEqual(screen.match("http://pqww.ruda-runet.ru/b104fad4d086/17"),
                         "search-snippets:ru-hex-directory-and-number")
        self.assertEqual(screen.match("https://other.ru/35b2ec4e-564"),
                         "search-snippets:ru-hex-leaf-and-number")
        self.assertIsNone(screen.match("https://other.ru/20261123-564"))
        self.assertIsNone(screen.match("https://other.org/35b2ec4e-564"))
        self.assertEqual(screen.match("https://other.ru/deposit/-29.html"),
                         "search-snippets:ru-negative-numbered-leaf")
        self.assertEqual(screen.match("https://other.ru/2019/-37.html"),
                         "search-snippets:ru-negative-numbered-leaf")
        self.assertIsNone(screen.match("https://other.ru/deposit/29.html"))
        self.assertIsNone(screen.match("https://other.org/deposit/-29.html"))
        self.assertEqual(screen.match("http://uisv.diannka.ru/134337706"),
                         "search-snippets:short-project-and-opaque-path")
        self.assertIsNone(screen.match("https://blog.example.ru/134337706"))
        self.assertIsNone(screen.match("https://ordinary.ru/241/2026112345678"))
        self.assertIsNone(screen.match("https://ordinary.org/6/77656aeb4e6"))
        self.assertIsNone(screen.match("https://ordinary.ru/news/6/77656aeb4e6"))
        self.assertEqual(screen.match("https://topgames-android.ru/envtry140-5/"),
                         "topgames-android.ru:spun-debt-and-gaming-excerpt-montages")

    def test_cross_host_beauty_and_piecework_routes(self):
        screen = PublisherBlocklist()
        path = quote("京都府宮津市でおすすめのｖライン脱毛おすすめ")
        self.assertEqual(screen.match(f"http://buy-example.xyz/{path}/"),
                         "location-affiliate:regional-beauty-doorway")
        self.assertIsNone(screen.match(f"http://beautyclinic.example.org/{path}/"))
        self.assertEqual(screen.match("https://buybenicar.xyz/about"),
                         "buybenicar.xyz:assembled-location-and-hair-removal-offers")
        self.assertEqual(screen.match("http://sideline-missing.info/catalog/March-strike/"),
                         "affiliate-jobs:sideline-generated-catalogue")
        self.assertIsNone(screen.match("http://sideline-missing.info/blog/"))
        self.assertEqual(screen.match("https://site.example.org/naishokushi-ruha/" + quote("副業として稼げそうだと思ったとき")),
                         "affiliate-jobs:injected-piecework-slug")
        self.assertIsNone(screen.match("https://site.example.org/naishokushi-ruha/about-entry"))
        self.assertEqual(screen.match("https://frogdog.org/world1/world1_12/horse176.html"),
                         "frogdog.org:ebook-affiliate-title-slot-pages")
        self.assertIsNone(screen.match("https://frogdog.org/about"))

    def test_product_directory_in_a_bare_php_query(self):
        screen = PublisherBlocklist()
        reason = "generated-retail:product-directory-in-php-query"
        self.assertEqual(screen.match("https://utemplates.net/jp.php?aplxjetobw/pg-926161.html"), reason)
        self.assertEqual(screen.match("http://sample.example/saiga/saiga.php?szhdcrplzc/ev-805016.html"), reason)
        self.assertIsNone(screen.match("https://sample.example/jp.php?path=aplxjetobw/pg-926161.html"))
        self.assertIsNone(screen.match("https://sample.example/jp.php?collection/pg-926161.html"))
        self.assertIsNone(screen.match("https://sample.example/jp.php?id=926161"))

    def test_reused_numbered_catalogue_directory_on_unseen_hosts(self):
        screen = PublisherBlocklist()
        reason = "generated-retail:reused-numbered-catalogue-directory"
        for url in ("https://www.abcdef.tw/tapperer/127849.html", "https://abcdef.tokyo/rident/93802.html/",
                    "https://abcdef.com/stigmatist/155804.html", "https://abcdef.net/semiliquidity/109470.html"):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), reason)
        for url in ("https://research.com/tapperer/127849.html", "https://abcdef.com/books/127849.html",
                    "https://abcdef.tw/tapperer/index.html", "https://market.abcdef.net/tapperer/127849.html"):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))
        self.assertEqual(screen.match("https://www.abcdef.tokyo/mother/127849.html"),
                         "generated-retail:numbered-catalogue-storefront")
        self.assertIsNone(screen.match("https://www.abcdef.tokyo/news/127849.html"))
        self.assertIsNone(screen.match("https://abcdef.tokyo/mother/127849.html"))

    def test_numbered_question_sites_require_a_japanese_root_path(self):
        screen = PublisherBlocklist()
        slug = quote("駅前でおいしいコーヒーを教えてください")
        self.assertEqual(screen.match(f"https://www.12345.wang/{slug}/"),
                         "word-salad:numbered-question-site")
        for url in (f"https://example.wang/{slug}/", f"https://12345.wang/news/{slug}/",
                    "https://12345.wang/about/"):
            self.assertIsNone(screen.match(url))

    def test_discovered_affiliate_url_shapes_on_unseen_hosts(self):
        screen = PublisherBlocklist()
        for url, reason in (
            ("https://example.com/cat67521/post_11.html", "search-snippets:five-digit-category-affiliate"),
            ("https://example.org/fx-hikaku3014/", "search-snippets:spun-fx-affiliate-route"),
            ("https://example.net/Chanel122-2.asp?Chanel122-2id=901", "search-snippets:branded-asp-montage"),
            ("https://example.net/Moncler1125-12.asp", "search-snippets:branded-asp-montage"),
        ):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), reason)
        for url in ("https://example.jp/cat67521/post_11.html", "https://example.com/cat675/post_11.html",
                    "https://example.org/fx-hikaku/about", "https://example.net/Chanel122-2.asp?preview=2"):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))

    def test_hexadecimal_routes_discovered_on_unseen_hosts(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://example.ru/227e9b3cf7/"),
                         "search-snippets:ru-root-hex-leaf")
        self.assertIsNone(screen.match("https://example.com/227e9b3cf7/"))
        self.assertIsNone(screen.match("https://example.ru/news/227e9b3cf7/"))
        suffix = quote("エレキギター-製作-材料")
        self.assertEqual(screen.match(f"https://example.com/unknown-slug/d128bd-{suffix}"),
                         "search-snippets:nested-keyword-with-campaign-code")
        self.assertIsNone(screen.match(f"https://example.com/unknown-slug/123456-{suffix}"))
        self.assertIsNone(screen.match("https://example.com/unknown-slug/d128bd-music"))

    def test_url_discovery_preserves_reviewed_article_and_menu_routes(self):
        screen = PublisherBlocklist()
        self.assertIsNone(screen.match("https://example.org/bunken/bunken_01.html"))
        self.assertIsNone(screen.match("https://example.com/menu0504.html"))
        self.assertEqual(screen.match("https://example.org/wp-conflg.php?item=91"),
                         "generated-retail:lookalike-wordpress-catalogue")
        self.assertIsNone(screen.match("https://example.org/wp-config.php"))

    def test_numbered_russian_merchant_route_and_whole_host_scope(self):
        screen = PublisherBlocklist()
        path = "/neo-capsule/24389kzwopt1930"
        self.assertEqual(screen.match("https://example.ru" + path), "generated-retail:ru-numbered-merchant-leaf")
        self.assertIsNone(screen.match("https://example.org" + path))
        self.assertIsNone(screen.match("https://example.ru/neo-capsule/20261123"))
        self.assertEqual(screen.match("https://pencil.sakura.ne.jp/jimusho/takahama/index.html"),
                         "pencil.sakura.ne.jp:corroborated-injected-pages")
        self.assertIsNone(screen.match("https://sakura.ne.jp/jimusho/takahama/index.html"))

    def test_discovered_catalogue_route_variants(self):
        screen = PublisherBlocklist()
        suffix = quote("日本語の商品紹介.html")
        for url, reason in (
            (f"https://www.abcdef.co/3638/{suffix}", "search-snippets:numbered-co-keyword-page"),
            (f"https://www.abcde.co/3638/{suffix}", "search-snippets:numbered-co-keyword-page"),
            ("https://unseen.example/marinated/cbde494174-bca13305", "generated-retail:double-code-dictionary-leaf"),
            ("https://unseen.example/marinated/cdbd527669-bed1", "generated-retail:double-code-dictionary-leaf"),
            ("https://unseen.example/fashion/fashion_12/fashion_12_net723.html",
             "generated-retail:repeated-fashion-item-directory"),
        ):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), reason)
        for url in (f"https://www.abcdef.co/articles/3638/{suffix}", f"https://abcd.co/3638/{suffix}",
                    "https://unseen.example/marinated/cbde494174-13305",
                    "https://unseen.example/fashion/fashion_12/fashion_13_net723.html"):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))

    def test_campaign_paths_and_product_page_ids(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://unknown.net/blog/" + quote("1e3c8a-セブンイレブン-履歴書-PDF")),
                         "search-snippets:keyword-subdirectory-with-campaign-code")
        self.assertIsNone(screen.match("https://unknown.net/blog/" + quote("241123-セブンイレブン-履歴書-PDF")))
        article = quote("ハリコシ28シャンプー_解約方法.html")
        self.assertEqual(screen.match(f"https://unseen.example/lxigf51e20/{article}"),
                         "word-salad:encoded-keyword-article")
        self.assertEqual(screen.match(f"https://unseen.example/lxigf51e20/{article}/"),
                         "word-salad:encoded-keyword-article")
        self.assertIsNone(screen.match(f"https://unseen.example/category34/{article}"))
        self.assertIsNone(screen.match("https://unseen.example/lxigf51e20/english_article.html"))
        self.assertEqual(screen.match("https://money-casinos-spin.site/1/105.html"),
                         "search-snippets:casino-site-numbered-route")
        self.assertIsNone(screen.match("https://example.site/1/105.html"))
        self.assertEqual(screen.match("https://maybienap.xyz/ff231.html"),
                         "location-affiliate:xyz-opaque-numbered-entry")
        self.assertIsNone(screen.match("https://maybienap.xyz/news/ff231.html"))
        self.assertEqual(screen.match("https://unknown.net/?page_id=E344024"),
                         "generated-retail:product-code-in-page-id")
        self.assertIsNone(screen.match("https://unknown.net/?page_id=344024"))

    def test_hosted_campaign_and_locality_url_variants(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://example.somee.com/dinners/page-718-2019-06-12.html"),
                         "search-snippets:somee-dated-listing")
        self.assertEqual(screen.match("https://0-pilcz.somee.com/jp/lb3263be263zt71cf.html"),
                         "search-snippets:somee-coded-japanese-route")
        self.assertEqual(screen.match("https://megalruv.web.app/hozy.html"), "firebase:mega-snippet-network")
        self.assertEqual(screen.match("https://jpvycj.web.app/8-sano.html"),
                         "firebase:jp-project-and-download-path")
        self.assertEqual(screen.match("https://example.net/" + quote("長崎県対馬市にお住いのあなたに人気の引越しお")),
                         "location-affiliate:repeated-offer-heading")
        self.assertEqual(screen.match("https://example.org/forum/" + quote("臭い花-日本-f417d5")),
                         "search-snippets:keyword-subdirectory-with-campaign-code")
        self.assertEqual(screen.match("https://example.org/heterogeneous5358830.html"),
                         "generated-retail:dictionary-root-filename")
        self.assertIsNone(screen.match("https://example.org/dinners/page-718-2019-06-12.html"))
        self.assertIsNone(screen.match("https://typecooker-jp.web.app/"))
        self.assertIsNone(screen.match("https://example.org/notes/" + quote("臭い花-日本-f417d5")))

    def test_number_led_coded_directory_preserves_regular_php_queries(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://unknown.net/docs/0hiqwe6.php?9fe62c=" + quote("宿の案内")),
                         "search-snippets:coded-site-php")
        self.assertEqual(screen.match("https://unknown.net/journal/3a93kys.php?3f6955=" + quote("記事の案内")),
                         "search-snippets:coded-site-php")
        self.assertIsNone(screen.match("https://unknown.net/docs/0hiqwe6.php?id=32"))
        self.assertIsNone(screen.match("https://princess-connect.com/event"))
        self.assertEqual(screen.match("https://princess-connect.com/av/a2"),
                         "princess-connect.com:affiliate-video-copy-montages")

    def test_prefecture_repeat_and_named_forum_query_variants(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://unknown.net/chibaken/chibaken_14/chibaken_14_deai261.html"),
                         "location-affiliate:repeated-prefecture-doorway")
        self.assertIsNone(screen.match("https://unknown.net/chibaken/chibaken_14/chibaken_15_deai261.html"))
        self.assertEqual(screen.match("https://unknown.net/forum/viewtopic.php?tag=43e2b0-railway-query"),
                         "search-snippets:coded-forum-query")
        self.assertIsNone(screen.match("https://unknown.net/forum/viewtopic.php?tag=railway-query"))
        self.assertEqual(screen.match("https://unknown.net/page.php?tag=" + quote("桜-紅茶-特産品-825824")),
                         "search-snippets:archive-query-with-coded-suffix")
        self.assertIsNone(screen.match("https://unknown.net/page.php?tag=" + quote("桜-紅茶-825824")))
        self.assertEqual(screen.match("https://unknown.net/spermophyta/140809.html"),
                         "generated-retail:numbered-dictionary-catalogue")

    def test_project_host_and_hashed_directory_require_source_route_structure(self):
        screen = PublisherBlocklist()
        reason = "location-affiliate:xrea-generated-recruitment-project"
        self.assertEqual(screen.match("https://cybysptj.s337.xrea.com/?p=2012"), reason)
        self.assertEqual(screen.match("https://thadquam.s367.xrea.com/?paged=2&m=202205"), reason)
        self.assertEqual(screen.match("https://dobrocentr64.ru/266cf67c0/25556"),
                         "search-snippets:ru-hex-directory-and-number")
        self.assertIsNone(screen.match("https://linkseed.s248.xrea.com/books/9784048934824/show"))
        self.assertIsNone(screen.match("https://cybysptj.s337.xrea.com/books/1234"))
        self.assertIsNone(screen.match("https://ordinary.ru/202611232/25556"))
        self.assertIsNone(screen.match("https://ordinary.net/266cf67c0/25556"))

    def test_ranked_route_extensions_and_ordinary_nearby_paths(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://unknown.net/waken/page.php?74935nvznitems/etidm31"),
                         "generated-retail:bare-waken-product-query")
        self.assertEqual(screen.match("http://unknown.net/jimu/-s662f7d.html"),
                         "search-snippets:coded-toy-keyword-catalogue")
        self.assertEqual(screen.match("https://another.net/jimu/20151204030012309876.html"),
                         "search-snippets:coded-toy-keyword-catalogue")
        self.assertIsNone(screen.match("https://another.net/jimu/20151204.html"))
        self.assertIsNone(screen.match("https://another.net/jimu/20153204030012309876.html"))
        self.assertEqual(screen.match("http://unknown.net/id-17623/"),
                         "location-affiliate:automotive-numbered-id")
        self.assertEqual(screen.match("http://unknown.net/iwateken/iwateken_36/c2.html"),
                         "location-affiliate:repeated-prefecture-doorway")
        self.assertEqual(screen.match("http://unknown.net/ceopvqmbtg/ja-2007963.html"),
                         "generated-retail:coded-directory-with-numbered-product")
        self.assertEqual(screen.match("http://unknown.net/desertful/170150.html"),
                         "generated-retail:numbered-dictionary-catalogue")
        self.assertEqual(screen.match("https://blog.herala.tw/desertful/104393.html"),
                         "generated-retail:numbered-dictionary-catalogue")
        self.assertIsNone(screen.match("https://herala.tw/desertful/1043930.html"))
        self.assertIsNone(screen.match("https://herala.tw/desertful/104393.htm"))
        self.assertIsNone(screen.match("https://herala.tw/news/104393.html"))
        self.assertIsNone(screen.match("https://unknown.net/waken/page.php?item=74935nvznitems"))
        self.assertIsNone(screen.match("https://unknown.net/jimu/staff.html"))
        self.assertIsNone(screen.match("https://unknown.net/travel/iwateken_36/c2.html"))
        self.assertIsNone(screen.match("https://unknown.net/collection/ja-2007963.html"))
        self.assertIsNone(screen.match("https://unknown.net/news/id-17623/"))

    def test_location_campaign_hosts_and_marketplace_root_paths(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://yamagashieki-station.xyz/about"),
                         "location-affiliate:xyz-station-affiliate-host")
        self.assertEqual(screen.match("https://higashiumeda-station.xyz/entry011.html"),
                         "location-affiliate:xyz-station-numbered-entry")
        self.assertIsNone(screen.match("https://higashiumeda-station.xyz/about"))
        self.assertEqual(screen.match("https://anan-city.xyz/entry124.html"),
                         "location-affiliate:xyz-city-numbered-entry")
        self.assertEqual(screen.match("https://papa-katu.xyz/" + quote("滋賀県大津市にお住いのあなたにおすすめのパパ")),
                         "location-affiliate:repeated-offer-heading")
        self.assertEqual(screen.match("https://unknown.net/g2902747.shtml"),
                         "generated-retail:marketplace-mirror-product")
        self.assertIsNone(screen.match("https://station-news.xyz/about"))
        self.assertIsNone(screen.match("https://anan-city.xyz/about"))
        self.assertIsNone(screen.match("https://unknown.net/archives/g2902747.shtml"))

    def test_finance_and_travel_campaigns_preserve_ordinary_archive_paths(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://dorthea.space/section-16/post-570742.html"),
                         "search-snippets:numbered-finance-sections")
        self.assertEqual(screen.match("http://rad.2box.jp/cambodia/cat802/post_201.html"),
                         "location-affiliate:travel-keyword-collage")
        self.assertEqual(screen.match("https://somebody.stadium.jp/germany2/cat344/post_181.html"),
                         "location-affiliate:travel-keyword-collage")
        self.assertEqual(screen.match("https://unknown.net/kinki/1408/"),
                         "location-affiliate:regional-numbered-collage")
        self.assertIsNone(screen.match("https://souzoku-mondai.jp/hokkaido/12564"))
        self.assertEqual(screen.match("https://ordinary.net/kinri/cat192/post_547.html"),
                         "location-affiliate:bank-keyword-collage")
        self.assertEqual(screen.match("https://ordinary.net/pos201_k357/"),
                         "search-snippets:slotted-keyword-page")
        self.assertEqual(screen.match("https://utilitystuff.example.net/article351.php"),
                         "search-snippets:hosted-numbered-php-article")
        self.assertIsNone(screen.match("https://example.net/article351.php"))
        self.assertIsNone(screen.match("https://ordinary.net/section-16/post-570742.html"))
        self.assertIsNone(screen.match("https://www.iiiryou.com/filebox/cat217/post_218.html"))
        self.assertIsNone(screen.match("https://ordinary.space/section-16/new-report.html"))
        self.assertIsNone(screen.match("https://ordinary.net/cambodia/cat802/post_201.html?mode=print"))

    def test_coded_merchant_extensions_and_appraisal_path_ids(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://unknown.net/bucolicallydcda/cbfaad5540337.shtml"),
                         "generated-retail:hexadecimal-shtml-route")
        self.assertEqual(screen.match("https://unknown.net/coxcombyaddd/fddbdf611790.shtml"),
                         "generated-retail:hexadecimal-shtml-route")
        self.assertEqual(screen.match("https://unknown.net/lutemakingcdeb/cbaafa138998.aspx"),
                         "generated-retail:hexadecimal-aspx-route")
        self.assertEqual(screen.match("https://unknown.net/dactylomegaly/fcca1343259-cfc1794338"),
                         "generated-retail:paired-hexadecimal-product-codes")
        self.assertEqual(screen.match("https://unknown.net/kiji_id=20787/"),
                         "location-affiliate:automotive-id-in-path")
        self.assertEqual(screen.match("https://unknown.net/article_id=23358/"),
                         "location-affiliate:automotive-id-in-path")
        self.assertIsNone(screen.match("https://unknown.net/?article_id=23358"))
        self.assertIsNone(screen.match("https://unknown.net/Archives/20241123.shtml"))
        self.assertEqual(screen.match("https://unknown.net/toukou-3356.html"),
                         "location-affiliate:numbered-vehicle-appraisal")
        self.assertIsNone(screen.match("https://unknown.net/toukou-356.html"))
        self.assertEqual(screen.match("https://unknown.net/kiji-17262.html"),
                         "location-affiliate:numbered-vehicle-appraisal")
        self.assertIsNone(screen.match("https://unknown.net/kiji-7262.html"))

    def test_alphanumeric_routes_keep_standard_document_names_eligible(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://example.net/dic12345.html"),
                         "search-snippets:short-alternating-root-filename")
        self.assertEqual(screen.match("https://example.net/amyqwzdujc/du-324613.html"),
                         "generated-retail:coded-directory-with-numbered-product")
        self.assertIsNone(screen.match("https://example.net/sub17302.html"))
        self.assertIsNone(screen.match("https://example.net/iso14001.html"))
        self.assertIsNone(screen.match("https://example.net/faq12345.html"))
        self.assertIsNone(screen.match("https://example.net/products/du-324613.html"))
        self.assertIsNone(screen.match("https://example.net/amyqwzdujc/du-324613.html?edition=2"))
        self.assertEqual(screen.match("http://syndicatedclothing.com/高血圧/5905"),
                         "syndicatedclothing.com:cross-topic-stock-endorsements")
        self.assertEqual(screen.match("https://xn--68j8h1d4a5520d.jpn.org/onanieclub/3049/"),
                         "xn--68j8h1d4a5520d.jpn.org:location-swapped-recruitment")

    def test_merchant_template_variants_and_keyword_pagination(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://unknown.net/Cymric/abrasiometer1762954.html"),
                         "generated-retail:seven-digit-dictionary-route")
        self.assertIsNone(screen.match("https://unknown.net/Articles/Waterloo1762954.html"))
        self.assertEqual(screen.match("https://unknown.net/getidm/tsr24329qspyitems"),
                         "generated-retail:coded-item-slot")
        self.assertEqual(screen.match("https://unknown.net/getidm7074/156423xsxpitems"),
                         "generated-retail:coded-item-slot")
        self.assertEqual(screen.match("https://unknown.net/33174pgqritems/etidm.htm"),
                         "generated-retail:coded-item-slot")
        self.assertEqual(screen.match("https://unknown.net/30876eogkitems/etidm95oev.html"),
                         "generated-retail:coded-item-slot")
        self.assertEqual(screen.match("https://unknown.net/33042acpiitems/eti"),
                         "generated-retail:coded-item-slot")
        self.assertIsNone(screen.match("https://unknown.net/33174pgqritems/about.htm"))
        self.assertIsNone(screen.match("https://unknown.net/getidm/tsr24329qspy"))
        self.assertIsNone(screen.match("https://unknown.net/getidm/156423xsxp.html"))
        self.assertEqual(screen.match("https://polaris.geo.jp/rare/" + quote("キング+ゲームs2p1.html")),
                         "search-snippets:paginated-retail-keyword-catalogue")
        self.assertIsNone(screen.match("https://example.geo.jp/rare/s2p11.html"))

    def test_replicated_affiliate_catalogue_route(self):
        screen = PublisherBlocklist()
        reason = "generated-retail:replicated-rakuten-affiliate-catalogue"
        self.assertEqual(screen.match("https://example.net/category22/gmart-10001762.html"), reason)
        self.assertEqual(screen.match("https://example.net/gyoumu/category1/auc-imafuku-10004480.html"), reason)
        self.assertEqual(screen.match("https://example.net/category_pickups/genky-10003338.html"), reason)
        self.assertIsNone(screen.match("https://example.net/category22/report-2026112318.html"))
        self.assertIsNone(screen.match("https://example.net/category/consumer-products.html"))

    def test_five_digit_dictionary_leaf_preserves_normal_shop_and_date_names(self):
        screen = PublisherBlocklist()
        reason = "generated-retail:five-digit-dictionary-route"
        self.assertEqual(screen.match("https://example.org/domer/enjoiner38706.html"), reason)
        self.assertEqual(screen.match("https://example.org/Kishambala/monoxylon59862.html"), reason)
        self.assertIsNone(screen.match("https://www.baboomama.com/SHOP/tumugutc20215.html"))
        self.assertIsNone(screen.match("https://toujyou.com/keiunkan/yosoku20132.htm"))

    def test_corroborated_tree_includes_parent_and_siblings(self):
        screen = PublisherBlocklist()
        reason = "search-snippets:generated-curation-host-tree"
        self.assertEqual(screen.match("https://mailklik.ru/419701/632"), reason)
        self.assertEqual(screen.match("https://unknown.mailklik.ru/anything"), reason)
        self.assertIsNone(screen.match("https://another-mailklik.ru/about"))
        self.assertIsNone(screen.match("https://gatech.edu/about"))

    def test_confirmed_publisher_scopes_from_template_variants(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://www.icexer.tw/any/path"),
                         "icexer.tw:fiction-and-commerce-injections")
        self.assertEqual(screen.match("https://wasserklinik.com/site/3rkwrgz.php?page=1"),
                         "wasserklinik.com:keyword-archive-montages")
        self.assertIsNone(screen.match("https://wasserklinik.com/site-information"))
        self.assertIsNone(screen.match("https://another.icexer.tw/any/path"))
        self.assertIsNone(screen.match("https://other.hatenablog.com/entry/2015/10/20/203008"))

    def test_additional_casino_and_search_route_variations(self):
        screen = PublisherBlocklist()
        for url, reason, preserved in (
            ("https://unknown.net/onlinecasino/onlinecasino047881", "search-snippets:numbered-casino-game-injections",
             "https://unknown.net/onlinecasino/onlinecasino-guide"),
            ("https://unknown.net/hdno703d4o/" + quote("駅探_乗り換え案内_時刻表.html"),
             "search-snippets:nested-underscore-keywords",
             "https://unknown.net/timetable/" + quote("駅探_乗り換え案内_時刻表.html")),
            ("https://unknown.net/journal/archive.php?id=ba3b9f-soundtrack",
             "search-snippets:coded-article-or-archive-query",
             "https://unknown.net/journal/archive.php?id=soundtrack"),
            ("https://bibliahebraica.com.br/index.php/1d_qmxo4mnc7008118tafly_r",
             "bibliahebraica.com.br:injected-index-retail-routes",
             "https://bibliahebraica.com.br/about"),
        ):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), reason)
                self.assertIsNone(screen.match(preserved))

    def test_generated_retail_shorter_leaf_and_php_wrappers(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("http://unknown.net/shop-angelica/6395phai630224"),
                         "generated-retail:coded-merchant-directory")
        self.assertIsNone(screen.match("http://unknown.net/shop-angelica/6395phai63022"))
        self.assertEqual(screen.match("http://unknown.net/blog.php?26410dphsitems/etidm62uh.htm"),
                         "generated-retail:opaque-php-query")
        self.assertIsNone(screen.match("http://unknown.net/blog.php?post=26410dphsitems/etidm62uh.htm"))
        self.assertEqual(screen.match("http://unknown.net/jp.php?pickup/E782630"),
                         "generated-retail:pickup-product-id")
        self.assertIsNone(screen.match("http://unknown.net/jp.php?post=pickup/E782630"))

    def test_coded_provider_and_php_directory_variants(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("http://01-jfwtpc.somee.com/ja/su43301vk301gx84ed.html"),
                         "search-snippets:somee-coded-japanese-route")
        self.assertIsNone(screen.match("http://01-jfwtpc.somee.com/ja/help.html"))
        self.assertIsNone(screen.match("http://my-project.somee.com/ja/su43301vk301gx84ed.html"))
        self.assertEqual(screen.match("http://unknown.example/journal/sg2vx.php?afa0be=search"),
                         "search-snippets:coded-site-php")
        self.assertIsNone(screen.match("http://unknown.example/journal/sg2vx.php?page=search"))

    def test_corroborated_aspx_and_extensionless_product_routes(self):
        screen = PublisherBlocklist()
        for changed, reason, preserved in (
            ("http://unknown.org/kenaieffe/affdee2127272.aspx", "generated-retail:hexadecimal-aspx-route",
             "http://unknown.org/kenaieffe/laptop2127272.aspx"),
            ("http://unknown.org/dentaro/18507qqbp1530839", "generated-retail:coded-merchant-directory",
             "http://unknown.org/dentaro/1850qqbp15308"),
            ("http://unknown.org/postid-17207/", "location-affiliate:automotive-id-in-path",
             "http://unknown.org/posts/postid-17207/"),
            ("http://unknown.org/postid17207/", "location-affiliate:automotive-id-in-path",
             "http://unknown.org/posts/postid17207/"),
        ):
            with self.subTest(changed=changed):
                self.assertEqual(screen.match(changed), reason)
                self.assertIsNone(screen.match(preserved))

    def test_coded_wordpress_retail_and_corroborated_host_boundaries(self):
        screen = PublisherBlocklist()
        base = "https://other-site.example/wp-content/nest.php"
        self.assertEqual(screen.match(base + "?7189xorcitems/etidm"), "generated-retail:opaque-php-query")
        self.assertIsNone(screen.match(base + "?item=7189xorcitems/etidm"))
        self.assertEqual(screen.match("https://keepcalmqlsr.web.app/byhur/500mg933.html"),
                         "keepcalmqlsr.web.app:generated-download-snippets")
        self.assertIsNone(screen.match("https://keepcalm-other.web.app/byhur/500mg933.html"))

    def test_compiled_forum_and_article_wrapper_variations(self):
        screen = PublisherBlocklist()
        other = "https://other-site.example/"
        casino_forum = "forum/welcome-to-the-forum/buratukuziyatuku-ruru-21"
        self.assertEqual(screen.match(other + casino_forum), "search-snippets:injected-general-discussion-topic")
        self.assertIsNone(screen.match(other + "forum/welcome-to-the-forum/hello-and-welcome"))
        query = quote("意味")
        for page in ("docs/article.php", "forum/archive.php"):
            self.assertEqual(screen.match(f"{other}{page}?9e95d7={query}"),
                             "search-snippets:coded-article-or-archive-query")
            self.assertIsNone(screen.match(f"{other}{page}?category={query}"))

    def test_campaign_variants_in_php_and_six_digit_paths(self):
        screen = PublisherBlocklist()
        cases = (
            ("http://unknown.example/aifulmap236.php", "location-affiliate:numbered-loan-machine-doorway",
             "http://unknown.example/aifulmap.php"),
            ("http://unknown.example/post_id=4046/", "location-affiliate:automotive-id-in-path",
             "http://unknown.example/?post_id=4046"),
            ("http://unknown.example/arrope/melagra186402.html", "generated-retail:six-digit-dictionary-route",
             "http://unknown.example/arrope/melagra180402.html"),
            ("http://unknown.example/94pxz0.php?e4ee78=" + quote("大学"),
             "search-snippets:number-led-php-query", "http://unknown.example/94pxz0.php?e4ee78=123"),
            ("https://arlsic.web.app/1337.html", "firebase:numbered-snippet-route",
             "https://arlsic.web.app/guide.html"),
        )
        for found, reason, preserved in cases:
            with self.subTest(found=found):
                self.assertEqual(screen.match(found), reason)
                self.assertIsNone(screen.match(preserved))

    def test_coded_id_and_regional_jobs_preserve_ordinary_archive_routes(self):
        screen = PublisherBlocklist()
        slug = quote("茶道")
        self.assertEqual(screen.match(f"https://unknown.org/id-{slug}-b90681.html"),
                         "search-snippets:coded-japanese-id-leaf")
        self.assertIsNone(screen.match("https://unknown.org/id-tea-b90681.html"))
        host = "https://xn--gmq36rduad4q0rspjk28fuwg.xyz"
        self.assertEqual(screen.match(host + "/helper/helper_639/"), "affiliate-jobs:regional-health-job-slots")
        self.assertIsNone(screen.match(host + "/event/event_639/"))
        self.assertEqual(screen.match(host + "/kanagawa_b/5qiq6aCI6LOA5biC/entry190.html"),
                         "location-affiliate:encoded-prefecture-and-municipality")
        self.assertEqual(screen.match(host + "/fukui_b/5Li555Sf6YOh/"),
                         "location-affiliate:encoded-prefecture-and-municipality")
        self.assertIsNone(screen.match(host + "/fukui_b/5Li555Sf6YOi/"))
        self.assertIsNone(screen.match(host + "/news_b/5Li555Sf6YOh/"))

    def test_coded_manga_catalogue_route_requires_complete_item_slot(self):
        screen = PublisherBlocklist()
        reason = "search-snippets:coded-manga-catalogue-route"
        self.assertEqual(screen.match("http://unknown.net/details/manga-b750egrzr03122"), reason)
        self.assertEqual(screen.match("http://unknown.net/kyonyuh/details/manga-b064bcmcm00440/"), reason)
        self.assertIsNone(screen.match("http://unknown.net/details/manga-b064"))
        self.assertIsNone(screen.match("http://unknown.net/book/manga-b750egrzr03122"))

    def test_cross_host_item_and_query_wrappers(self):
        screen = PublisherBlocklist()
        for url, expected, preserved in (
            ("https://unknown.net/getid/5970qxositems", "generated-retail:coded-item-slot",
             "https://unknown.net/getid/help"),
            ("https://unknown.net/wander/wander.php?rmkzmny34428xetid.htm",
             "generated-retail:repeated-php-directory",
             "https://unknown.net/wander/wander.php?item=rmkzmny34428xetid.htm"),
            ("https://unknown.net/wander/wander.php?RELEASE/44472ulagitem",
             "generated-retail:repeated-php-directory",
             "https://unknown.net/wander/single.php?RELEASE/44472ulagitem"),
            ("https://unknown.net/21534svqx047.html", "generated-retail:coded-merchant-item-route",
             "https://unknown.net/21534.html"),
            ("https://unknown.net/ecjecs-1262-13975.html", "generated-retail:coded-merchant-item-route",
             "https://unknown.net/ecjecs-1262-139.html"),
            ("https://unknown.net/5762yqjxitem/954q.htm", "generated-retail:coded-merchant-item-route",
             "https://unknown.net/item/954q.htm"),
            ("https://unknown.net/067259222015009.html", "generated-retail:coded-merchant-item-route",
             "https://unknown.net/06725922015009.html"),
            ("https://unknown.net/bitterorangefame/item19.html", "generated-retail:compound-directory-item-route",
             "https://unknown.net/accessories/item19.html"),
            ("https://unknown.net/test-" + quote("学習教材") + "-405051/H13-211_V1.0-exam/",
             "search-snippets:stitched-exam-advert-route",
             "https://unknown.net/test-company-405051/H13-211_V1.0-exam/"),
            ("https://unknown.net/e-connect/14939krbhad-2607-l", "generated-retail:coded-merchant-item-route",
             "https://unknown.net/e-connect/ad-2607-l"),
            ("https://unknown.net/vw9gytm.php?id=" + quote("ゆうパケット"),
             "search-snippets:coded-filename-and-text-id",
             "https://unknown.net/vw9gytm.php?id=127"),
        ):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), expected)
                self.assertIsNone(screen.match(preserved))

    def test_xyz_search_and_employment_routes_preserve_ordinary_posts(self):
        screen = PublisherBlocklist()
        slug = quote("ガルパン-センチュリオン-無双.html")
        self.assertEqual(screen.match("https://otherx.xyz/" + slug), "search-snippets:xyz-dash-delimited-keywords")
        self.assertEqual(screen.match("https://exmplxx.xyz/" + slug), "search-snippets:xyz-dash-delimited-keywords")
        self.assertIsNone(screen.match("https://exmplxx.xyz/" + slug.removesuffix(".html")))
        self.assertIsNone(screen.match("https://exmplxxx.xyz/" + slug))
        self.assertIsNone(screen.match("https://otherx.jp/" + slug))
        self.assertEqual(screen.match("https://otherx.co/" + slug), "search-snippets:co-dash-delimited-keywords")
        self.assertIsNone(screen.match("https://exmplxx.co/" + slug))
        host = "https://xn--eckwal0r.xyz"
        self.assertEqual(screen.match(host + "/sokujitukinmu/33/"), "affiliate-jobs:regional-punycode-doorway")
        self.assertIsNone(screen.match(host + "/archives/33/"))
        self.assertEqual(screen.match("https://xn--eckwal0r.jpn.org/chatgirl/11435/"),
                         "affiliate-jobs:regional-punycode-doorway")
        self.assertIsNone(screen.match("https://unrelated.jpn.org/chatgirl/11435/"))
        self.assertEqual(screen.match("https://abcde.s348.xrea.com/?p=1010"),
                         "location-affiliate:xrea-generated-recruitment-project")
        self.assertIsNone(screen.match("https://namedhost.s348.xrea.com/?p=1010"))

    def test_curation_account_trees_and_shared_widget_route(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://child.whdgame.com/p/1705/sDmnpKhY1.html"),
                         "search-snippets:generated-curation-host-tree")
        self.assertEqual(screen.match("https://child.whdtravel.com/search.html?tag=kyoto"),
                         "search-snippets:generated-curation-landing")
        self.assertIsNone(screen.match("https://child.whdtravel.com/p/1705/sDmnpKhY1.html"))
        self.assertIsNone(screen.match("https://another-whdgame.com/search.html"))
        self.assertEqual(screen.match("https://another.net/wp-admin/js/widgets/content.php"),
                         "generated-retail:injected-wordpress-widget-route")
        self.assertIsNone(screen.match("https://another.net/wp-admin/js/widgets/text-widgets.js"))
        self.assertEqual(screen.match("https://wife.03acom.05kanegaaru.geo.jp/okane15/"),
                         "location-affiliate:nested-loan-host-tree")
        self.assertIsNone(screen.match("https://sibling.geo.jp/okane15/"))
        self.assertEqual(screen.match("http://cutiee.07mobit-sp.06okanemochi.awe.jp/okane1/"),
                         "location-affiliate:nested-loan-host-tree")
        self.assertIsNone(screen.match("https://sibling.awe.jp/okane1/"))
        self.assertEqual(screen.match("https://abcde.s401.xrea.com/?p=1010"),
                         "location-affiliate:xrea-generated-recruitment-project")
        self.assertIsNone(screen.match("https://namedhost.s401.xrea.com/?p=1010"))
        self.assertEqual(screen.match("https://abcdefg.s503.xrea.com/?p=1010"),
                         "location-affiliate:xrea-generated-recruitment-project")
        self.assertIsNone(screen.match("https://abcdefg.s504.xrea.com/?p=1010"))

    def test_url_shapes_for_keyword_collages_and_numbered_feeds(self):
        screen = PublisherBlocklist()
        self.assertIsNone(screen.match("https://abc1123.hosting.example.jp/abode7621/item17.html"))
        self.assertEqual(screen.match("https://abc1123.hosting-example.jp/abode7621/item17.html"),
                         "generated-retail:hosted-account-item-route")
        self.assertEqual(screen.match("https://newexample.net/" + quote("ペアーズ_有料会員_登録できない.html")),
                         "search-snippets:root-underscore-keyword-route")
        self.assertIsNone(screen.match("https://newexample.net/library/" + quote("図書_新刊_一覧.html")))
        self.assertIsNone(screen.match("https://newexample.net/" + quote("図書_一覧.html")))
        self.assertEqual(screen.match("https://asnw67.xyz/6776"), "search-snippets:xyz-short-numbered-feed")
        self.assertIsNone(screen.match("https://ordinary55.xyz/326"))
        self.assertEqual(screen.match("https://lis55.xyz/about"), "lis55.xyz:cloned-product-endorsements")
        self.assertEqual(screen.match("https://pna9988jp0203.xyz/anything"),
                         "location-affiliate:xyz-numbered-affiliate-network")
        self.assertIsNone(screen.match("https://pna9988jp0205.xyz/entry0250.html"))
        self.assertEqual(screen.match("https://rewchv.hatenablog.com/about"),
                         "rewchv.hatenablog.com:spun-blog-attribution-wrappers")
        self.assertIsNone(screen.match("https://some-other.hatenablog.com/about"))
        self.assertEqual(screen.match("https://highgolf.net/" + quote("千葉県") + "/7195/"),
                         "location-affiliate:prefecture-golf-keyword-directory")
        self.assertIsNone(screen.match("https://golf-mania.jp/" + quote("栃木県") + "/90071/"))

    def test_retail_pickup_slot_does_not_apply_to_ordinary_catalogues(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://other-site.org/pickup/C1954942"), "generated-retail:pickup-product-id")
        self.assertIsNone(screen.match("https://www.vecstone.jp/item/B000750/"))
        self.assertIsNone(screen.match("https://other-site.org/pickup/articles/"))
        self.assertEqual(screen.match("https://other-site.org/index.php?pickup/C1954942"),
                         "generated-retail:pickup-product-id")
        self.assertIsNone(screen.match("https://other-site.org/index.php?section=pickup/C1954942"))
        self.assertEqual(screen.match("https://unknown.org/mie/mie_1223.html"),
                         "location-affiliate:repeated-prefecture-doorway")

    def test_location_and_host_based_variations_require_complete_structure(self):
        screen = PublisherBlocklist()
        cases = (
            ("https://unknown.org/fukuoka/fukuoka_1223.html", "location-affiliate:repeated-prefecture-doorway",
             "https://unknown.org/recipe/recipe_1223.html"),
            ("https://other-project.work/" + quote("香川県宇多津町で土地を売る.html"),
             "location-affiliate:work-prefecture-and-municipality",
             "https://other-project.work/" + quote("宇多津町で土地を売る.html")),
            ("https://exampledomain.net/exampledomain_aBCdefG.php",
             "affiliate-dating:host-mirrored-php-leaf", "https://exampledomain.net/anotherdomain_aBCdefG.php"),
        )
        for url, reason, preserved in cases:
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), reason)
                self.assertIsNone(screen.match(preserved))

    def test_beauty_affiliate_slug_and_coded_forum_filename(self):
        screen = PublisherBlocklist()
        leaf = quote("乳輪脱毛｜両脇をツルツルにするワキ脱毛は。")
        self.assertEqual(screen.match("https://buy-unknown.xyz/" + leaf), "beauty-affiliate:body-part-pipe-slug")
        self.assertIsNone(screen.match("https://news.xyz/" + leaf))
        self.assertEqual(screen.match("https://another.example/forum/hn7oo.php?72da16=value"),
                         "search-snippets:coded-site-php")
        self.assertIsNone(screen.match("https://another.example/forum/hn7oo.php?page=value"))

    def test_corroborated_index_and_forum_query_structures(self):
        screen = PublisherBlocklist()
        cases = (
            ("http://unknown.example/index.php?smsite=ybma&smid=123&smtemp=miwa-komatsu.jp",
             "generated-retail:template-query", "http://unknown.example/index.php?smsite=ybma"),
            ("http://unknown.example/index.php/8fvvp163g-m9b929cdadrr4l3r4e3bk",
             "generated-retail:opaque-index-path", "https://jp.waikikitrolley.com/index.php/t-galleria-hawaii/"),
            ("http://unknown.example/other/xn-----j52iou-fv4hjdzm5czhsn6b4260wc7ma.html",
             "generated-retail:encoded-shoe-leaf", "http://unknown.example/other/xn-----j52iou.html"),
            ("http://unknown.example/sub/viewtopic.php?13277d=value",
             "search-snippets:coded-forum-query", "http://unknown.example/sub/viewtopic.php?t=13277"),
            ("http://unknown.example/viewtopic.php?id=" + quote("コバエ-卵-何匹"),
             "search-snippets:text-in-forum-id", "http://unknown.example/viewtopic.php?id=13277"),
        )
        for rejected, reason, preserved in cases:
            with self.subTest(rejected=rejected):
                self.assertEqual(screen.match(rejected), reason)
                self.assertIsNone(screen.match(preserved))

    def test_route_variations_for_numeric_finance_and_retail(self):
        screen = PublisherBlocklist()
        cases = (
            (
                "http://unknown-site.info/category-7/article-608523.html",
                "search-snippets:numbered-finance-categories",
                "http://unknown-site.jp/category-7/article-608523.html",
            ),
            (
                "http://unknown-site.ru/110729",
                "search-snippets:ru-numeric-root",
                "http://unknown-site.ru/110729-news.html",
            ),
            (
                "http://unknown-site.net/auc-designshop/1498cnwu2145000000525",
                "generated-retail:coded-merchant-directory",
                "http://unknown-site.net/auc-designshop/1498cnwu2145000000524",
            ),
            (
                "http://unknown-site.net/blog/rkg6jyp.php?c4a913=value",
                "search-snippets:coded-site-php",
                "http://unknown-site.net/blog/rkg6jyp.php?page=value",
            ),
        )
        self.assertIsNone(screen.match("http://www.keinishikori.info/news/2012paris-draw.html"))
        for rejected, reason, preserved in cases:
            with self.subTest(rejected=rejected):
                self.assertEqual(screen.match(rejected), reason)
                self.assertIsNone(screen.match(preserved))

    def test_cross_site_forum_injection_requires_campaign_slug(self):
        screen = PublisherBlocklist()
        for segment in ("general-discussion", "general-discussions"):
            with self.subTest(segment=segment):
                self.assertEqual(
                    screen.match(f"https://example.org/forum/{segment}/eberesutokazino"),
                    "search-snippets:injected-general-discussion-topic",
                )
                self.assertIsNone(screen.match(f"https://example.org/forum/{segment}/looking-for-a-library"))
        self.assertIsNone(screen.match("https://example.org/news/eberesutokazino"))
        custom = "https://example.org/forum/marketing-essentials/"
        self.assertEqual(screen.match(custom + "kazinodenobitutokoin"),
                         "search-snippets:injected-forum-category-topic")
        self.assertIsNone(screen.match(custom + "bitutokoinkakaku"))
        self.assertIsNone(screen.match(custom + "kazinodenobitutokoin?preview=1"))

    def test_four_part_retail_code_requires_all_four_fields(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://example.org/znbb/2121406_7721_bhxox_0507382701"),
                         "generated-retail:four-part-coded-product-route")
        self.assertEqual(screen.match("https://example.org/axlf/7553332_12397_ijhju_5099377098"),
                         "generated-retail:four-part-coded-product-route")
        self.assertIsNone(screen.match("https://example.org/znbb/2121406_7721_0507382701"))
        self.assertIsNone(screen.match("https://example.org/items/2121406_7721_bhxox_0507382701"))
        route = "https://example.org/t/8154805_99821800/xlsb1114_19.wl"
        self.assertEqual(screen.match(route), "generated-retail:nested-coded-product-route")
        self.assertIsNone(screen.match(route.replace("8154805_99821800", "8154805")))

    def test_verified_collage_host_can_exclude_only_a_subdomain(self):
        screen = PublisherBlocklist()
        parent = "xn--icki3m8b5a5350j.xyz"
        host = "xn--hckbj2ooe130rn1h." + parent
        path = "/details/example"
        self.assertEqual(screen.match("https://" + host + path), host + ":catalogue-with-unrelated-prose-splices")
        self.assertIsNone(screen.match("https://" + parent + path))
        self.assertIsNone(screen.match("https://another." + parent + path))
        self.assertEqual(screen.match("https://www.ambcrypto.co/editorial/"),
                         "ambcrypto.co:assembled-search-result-articles")

    def test_host_tree_matches_the_parent_and_nested_aliases(self):
        screen = PublisherBlocklist()
        reason = "backmaster.info:assembled-chiropractic-articles"
        for host in ("backmaster.info", "tt.backmaster.info", "a.ri.backmaster.info"):
            self.assertEqual(screen.match(f"https://{host}/document?preview=1"), reason)
        self.assertIsNone(screen.match("https://notbackmaster.info/document"))
        self.assertIsNone(screen.match("https://backmaster.info.example.org/document"))
        self.assertIsNone(screen.source_form("https://tt.backmaster.info/document"))

    def test_number_and_hash_retail_route_is_limited_to_ru_domains(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://example.ru/8095-823e4b22a1"),
                         "search-snippets:ru-number-and-hex-leaf")
        self.assertIsNone(screen.match("https://example.jp/8095-823e4b22a1"))
        self.assertIsNone(screen.match("https://example.ru/8095-1234567890"))
        route = "/161885547314632"
        self.assertEqual(screen.match("https://1eec1de4ee.example.ru" + route),
                         "search-snippets:hashed-subdomain-and-timestamp")
        self.assertEqual(screen.match("https://electronics.example.ru" + route),
                         "search-snippets:repeated-timestamp-batch")
        self.assertIsNone(screen.match("https://electronics.example.ru/171235547314632"))
        self.assertIsNone(screen.match("https://1eec1de4ee.example.ru/items" + route))

    def test_regional_profile_boards_keep_other_profile_urls(self):
        screen = PublisherBlocklist()
        host = "https://example.net"
        self.assertEqual(screen.match(host + "/girls/chubu-hokushinestu/" + quote("伊那市")),
                         "location-affiliate:regional-profile-board")
        self.assertIsNone(screen.match(host + "/girls/kanto/profile-345"))
        self.assertIsNone(screen.match(host + "/photos/kanto/" + quote("伊那市")))

    def test_generated_leaf_excludes_conventional_article_extensions(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("http://unrelated.org/dekasehaji-003.php"), "affiliate-dating:numbered-php-leaf")
        self.assertIsNone(screen.match("http://unrelated.org/article/dekasehaji-003.php"))
        self.assertEqual(
            screen.match("https://another.example/archives/" + quote("バカラワイングラス.cqm3")),
            "search-snippets:casino-opaque-filename-extension",
        )
        self.assertIsNone(screen.match("https://another.example/archives/" + quote("紅茶セット.html")))

    def test_independent_domains_with_compiled_search_keyword_paths(self):
        screen = PublisherBlocklist()
        self.assertEqual(
            screen.match("http://other-project.work/" + quote("結婚式_メイク_新婦.html")),
            "search-snippets:work-underscore-keyword-route",
        )
        self.assertIsNone(screen.match("http://other-project.work/" + quote("結婚式_メイク.html")))
        self.assertIsNone(screen.match("https://other-project.work/cleaning_how_to.html"))
        self.assertEqual(screen.match("https://example.ru/7260805384"), "search-snippets:ru-numeric-root")
        self.assertIsNone(screen.match("https://news.example.ru/7260805384"))
        self.assertIsNone(screen.match("https://example.ru/articles/7260805384"))

    def test_directory_campaign_variations_preserve_nearby_routes(self):
        screen = PublisherBlocklist()
        cases = (
            (
                "http://unknown-host.xyz/" + quote("秋田県/藤里町/"),
                "location-affiliate:xyz-prefecture-and-municipality",
                "http://unknown-host.xyz/" + quote("秋田県/藤里町/文化施設/"),
            ),
            (
                "http://unknown-host.biz/wakayama_a/5pyJ55Sw5bed55S677yI5pyJ55Sw6YOh/",
                "location-affiliate:encoded-location-doorway",
                "http://unknown-host.biz/wakayama_b/5pyJ55Sw5bed55S677yI5pyJ55Sw6YOh/",
            ),
            (
                "http://unknown-host.org/kokkado/3878vekz190314001.htm",
                "generated-retail:coded-merchant-directory",
                "http://inubun.okunohosomichi.net/sakuhin/015kyokugen.htm",
            ),
            (
                "https://quangcaodenled.com/rvr9g.php?page=example",
                "quangcaodenled.com:injected-keyword-collages",
                "https://quangcaodenled.com/products/",
            ),
        )
        for rejected, reason, preserved in cases:
            with self.subTest(rejected=rejected):
                self.assertEqual(screen.match(rejected), reason)
                self.assertIsNone(screen.match(preserved))

    def test_corroborated_generated_url_families(self):
        screen = PublisherBlocklist()
        cases = (
            (
                "https://different-words.xyz/" + quote("鎧駅のチャペルウェディング.html"),
                "location-affiliate:xyz-municipality-or-station-doorway",
                "https://different-words.xyz/" + quote("鎧駅からのアクセス.html"),
            ),
            (
                "https://affiliate-example.info/cate_wo6gkxky/cont_gw6ygipd/",
                "affiliate-jobs:coded-category-and-content",
                "https://affiliate-example.info/cate_housing/cont_gw6ygipd/",
            ),
            (
                "https://other-project.netgamers.xyz/cosplayer/details/iphone7cosplayer-d_101755/",
                "netgamers.xyz:generated-video-doorways",
                "https://other-project.netgamers.xyz/cosplayer/details/iphone7camera-d_101755/",
            ),
            (
                "http://kyonyuudoujin.netgamers.xyz/shokushu/details/iphone7syokusyu-d_092076/",
                "netgamers.xyz:generated-video-doorways",
                "http://kyonyuudoujin.netgamers.xyz/shokushu/details/iphone7syokusyu-d_092076/review/",
            ),
            (
                "https://www.seminarium.mx/zh1cc.php?page=example",
                "seminarium.mx:injected-keyword-collages",
                "https://www.seminarium.mx/about/",
            ),
        )
        for rejected, reason, preserved in cases:
            with self.subTest(rejected=rejected):
                self.assertEqual(screen.match(rejected), reason)
                self.assertIsNone(screen.match(preserved))

    def test_document_discovery_widens_corroborated_hosts(self):
        screen = PublisherBlocklist()
        cases = (
            ("allpenispill.com", "cloned-auto-appraisal"),
            ("housedou.tokyo", "municipality-property-doorways"),
            ("infrared-sauna-reference.com", "injected-rotating-keyword-collages"),
            ("upohs-chiba.co.jp", "injected-casino-snippet-collages"),
            ("freemyads.xyz", "compiled-dating-and-fiction-snippets"),
            ("preservingcommunitypharmacy.com", "assembled-side-job-keywords"),
        )
        for host, campaign in cases:
            with self.subTest(host=host):
                self.assertEqual(screen.match(f"https://www.{host}/different/section"),
                                 f"{host}:{campaign}")
                self.assertIsNone(screen.match(f"https://unrelated.{host}/different/section"))

    def test_offline_discovery_scopes_preserve_other_routes(self):
        screen = PublisherBlocklist()
        examples = (
            ("http://fashionandfitnes.com/stylife/18/191346-F67886.html",
             "fashionandfitnes.com:stylife-affiliate-product-slots",
             "http://fashionandfitnes.com/stylife-news/18/191346-F67886.html"),
            ("https://www.kstrbd.com/21631",
             "kstrbd.com:keyword-spliced-sentences", "https://unrelated.kstrbd.com/about"),
            ("http://sejzgr.starfree.jp/?p=2813",
             "sejzgr.starfree.jp:numbered-job-doorways", "http://sejzgr.starfree.jp/category/jobs/?p=2813"),
            ("https://eutormfw.web.app/jp/pdfchromebook-3012.html",
             "eutormfw.web.app:keyword-download-snippets", "https://eutormfw-other.web.app/jp/pdfchromebook-3012.html"),
            ("http://bestgoogletrends.info/fashion/fashion_29/fashion_29_lovely295.html",
             "bestgoogletrends.info:generated-fashion-catalogue",
             "http://bestgoogletrends.info/fashion-news/fashion_29_lovely295.html"),
            ("http://howellbladesmith.com/東京都/千代田区/",
             "howellbladesmith.com:municipality-crab-rewrite", "http://howellbladesmith.com/contact/"),
            ("http://joyahope.com/archives/157",
             "joyahope.com:three-digit-affiliate-endorsements", "http://joyahope.com/about/17"),
            ("http://joyahope.com/archives/4637",
             "joyahope.com:three-digit-affiliate-endorsements", "http://joyahope.com/archive/14637"),
            ("http://cro-code.com/article3/article3_5/bookreader455.html",
             "cro-code.com:bookreader-title-slot", "http://other.cro-code.com/article3/article3_50/bookreader455.html"),
            ("http://my-miki.com/search3/search3_1/ebookstore3129.html",
             "my-miki.com:ebookstore-title-slot", "http://mirror.my-miki.com/search3/search2_1/ebookstore3129.html"),
            ("http://cyberrayaneh.com/entry2332.html",
             "cyberrayaneh.com:keyword-spliced-education", "http://unrelated.cyberrayaneh.com/about.html"),
            ("http://www.maraoonline.com/足助白山町/",
             "maraoonline.com:local-insurance-place-slot", "http://news.maraoonline.com/足助白山町/"),
            ("https://japanesebonus.eu/get/640-free-chip-casino-415561/",
             "japanesebonus.eu:numbered-casino-promotions", "https://japanesebonus.eu/review/lady-lucks/"),
            ("https://bestencbdyzg.web.app/qejak/768.html",
             "bestencbdyzg.web.app:qejak-snippets", "https://bestencbdyzg-other.web.app/docs/768.html"),
            ("https://rapidlibwgtc.web.app/bilkiss20239da/761656.html",
             "rapidlibwgtc.web.app:generated-download-snippets", "https://downloads.rapidlibwgtc.web.app/about/"),
            ("https://paranorman.jp/?p=12793",
             "paranorman.jp:numbered-keyword-splices", "https://paranorman.jp/?p=about"),
            ("https://bestlibwgmi.web.app/chrislip12359pyp/172081.html",
             "bestlibwgmi.web.app:generated-download-snippets", "https://bestlibwgmi-other.web.app/about/"),
            ("https://rapailleinstitute.com/wiki4/wiki4_1/free316.html",
             "rapailleinstitute.com:ebook-title-slot-catalogue",
             "https://mirror.rapailleinstitute.com/wiki4/wiki3_1/free316.html"),
            ("https://www.facileforms.biz/Rv82GSP.html",
             "facileforms.biz:opaque-real-estate-rewrites", "https://www.facileforms.biz/contact.html"),
            ("https://pragsac.org/hemase/aluminiferous2157980.html",
             "pragsac.org:aluminiferous-product-splices", "https://pragsac.org/products/aluminiferous2157980.html"),
            ("http://haipilates.com/腰痛/6506",
             "haipilates.com:numbered-course-reviews", "http://blog.haipilates.com/腰痛/guide/"),
        )
        for url, scope, control in examples:
            with self.subTest(scope=scope):
                self.assertEqual(screen.match(url), scope)
                self.assertIsNone(screen.match(control))

    def test_whole_host_scope_respects_host_boundaries(self):
        screen = PublisherBlocklist()
        reason = "ladyvlife.xyz:unrelated-crab-promotion-rewrites"
        self.assertEqual(screen.match("https://www.ladyvlife.xyz/unknown/path/"), reason)
        self.assertEqual(screen.match("https://ladyvlife.xyz/"), reason)
        self.assertIsNone(screen.match("https://other.ladyvlife.xyz/unknown/path/"))
        self.assertIsNone(screen.match("https://ladyvlife.xyz.example.net/"))

    def test_generated_retail_path_needs_two_word_components_and_an_item_id(self):
        screen = PublisherBlocklist()
        reason = "generated-retail:seven-digit-dictionary-route"
        self.assertEqual(screen.match("https://example.net/embodier/Lemit1234567.html"), reason)
        self.assertEqual(screen.match("https://example.org/ephemera/Animia4145921.htm"), reason)
        self.assertIsNone(screen.match("https://chintai.door.ac/detail/free2380298.htm"))
        self.assertIsNone(screen.match("https://example.org/embodier/Lemit1234.html"))
        self.assertEqual(screen.match("https://example.org/embodier/Lemit123456.html"),
                         "generated-retail:six-digit-dictionary-route")
        self.assertEqual(screen.match("https://example.org/embodier/Lemit643456.html"),
                         "generated-retail:six-digit-dictionary-route")
        self.assertIsNone(screen.match("https://example.org/embodier/Lemit230301.html"))
        self.assertIsNone(screen.match("https://example.org/event/Lemit643456.html"))
        self.assertIsNone(screen.match("https://example.org/embodier/Lemit20261123.html"))
        self.assertIsNone(screen.match("https://example.org/embodier/Lemit1234567.html?product=1"))
        self.assertIsNone(screen.match("https://www.maru-tetsu.jpn.org/maru-tetsu-life/archives/2021/08/post-7818.html"))

    def test_location_affiliate_path_requires_encoded_location_and_numbered_entry(self):
        screen = PublisherBlocklist()
        reason = "location-affiliate:encoded-location-doorway"
        self.assertEqual(screen.match("https://example.org/saitama_1/56ep54i25biC/entry166.html"), reason)
        self.assertIsNone(screen.match("https://example.org/saitama/56ep54i25biC/entry166.html"))
        self.assertIsNone(screen.match("https://example.org/saitama_1/saitamashi/entry166.html"))

    def test_compiled_search_post_has_multiple_separate_japanese_query_terms(self):
        screen = PublisherBlocklist()
        reason = "search-snippets:plus-delimited-query-post"
        self.assertEqual(screen.match("https://example.net/post/応募+者+対応+マニュアル"), reason)
        self.assertEqual(screen.match("https://bhazard.ru/post/シラフ+意味"), reason)
        self.assertIsNone(screen.match("https://example.net/post/シラフ+意味"))
        self.assertIsNone(screen.match("https://example.net/post/C++入門"))
        self.assertIsNone(screen.match("https://example.net/post/応募者対応マニュアル"))
        self.assertIsNone(screen.match("https://example.net/blog/応募+者+対応+マニュアル"))

    def test_alternating_letter_filename_requires_the_generated_five_digit_slug(self):
        screen = PublisherBlocklist()
        reason = "search-snippets:alternating-letter-filename"
        self.assertEqual(screen.match("https://example.org/bybyki72192.html"), reason)
        self.assertIsNone(screen.match("https://example.org/bengoshi58291.html"))
        self.assertIsNone(screen.match("https://example.org/bybyki2024.html"))
        self.assertEqual(screen.match("https://example.org/bybyki1212.html"), reason)
        self.assertEqual(screen.match("https://example.org/rybo59693.html"), reason)
        self.assertEqual(screen.match("https://example.org/mukad7559.html"), reason)
        self.assertIsNone(screen.match("https://example.org/page2355.html"))
        self.assertIsNone(screen.match("https://www.city.shimabara.lg.jp/page18106.html"))

    def test_opaque_index_path_requires_interleaved_numeric_components(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://example.org/index.php/54b3duj431d30a72ud5rb"),
                         "generated-retail:opaque-index-path")
        self.assertIsNone(screen.match("https://example.org/index.php/document1234567"))
        self.assertIsNone(screen.match("https://example.org/index.php/20261123"))

    def test_numbered_retail_subdirectory_repeats_the_host_prefix(self):
        screen = PublisherBlocklist()
        path = "/3304523-imag/logical"
        self.assertEqual(screen.match("https://imag-example.com" + path),
                         "generated-retail:host-mirrored-numbered-directory")
        self.assertIsNone(screen.match("https://example.org" + path))
        self.assertEqual(screen.match("https://imag-e-nation.com/about"),
                         "imag-e-nation.com:product-catalogue-splices")
        self.assertEqual(screen.match("https://buck-example.org/1174144/buck/fielding"),
                         "generated-retail:host-mirrored-numbered-directory")
        self.assertIsNone(screen.match("https://gatech.edu/1174144/buck/fielding"))
        self.assertEqual(screen.match("https://buck-example.org/1517110buckkeypad.html"),
                         "generated-retail:host-mirrored-numbered-leaf")
        self.assertEqual(screen.match("https://buckleylab.gatech.edu/about"),
                         "buckleylab.gatech.edu:merchant-catalogue-splice")
        self.assertEqual(screen.match("https://kct.top/314167/kcttjvc.html"),
                         "generated-retail:host-mirrored-numbered-leaf")
        self.assertEqual(screen.match("https://kcs.top/314167/kcstjvc.html"),
                         "kcs.top:assembled-merchant-collages")
        self.assertIsNone(screen.match("https://www.kabuki-cafe.com/201411-kabukitour/"))
        self.assertIsNone(screen.match("https://www.kabuki-cafe.com/1517110buckkeypad.html"))
        self.assertEqual(screen.match("https://another.net/1234567-anot-rock.html"),
                         "generated-retail:host-mirrored-numbered-leaf")
        self.assertIsNone(screen.match("https://ordinary.net/1234567-anot-rock.html"))

    def test_generated_dictionary_root_filename_preserves_article_names_and_dates(self):
        screen = PublisherBlocklist()
        reason = "generated-retail:dictionary-root-filename"
        self.assertEqual(screen.match("https://example.org/hemodromograph645964.html"), reason)
        self.assertEqual(screen.match("https://example.org/Crinum1324978.html"), reason)
        self.assertIsNone(screen.match("https://fujioka-kickers.com/informationH300930.html"))
        self.assertIsNone(screen.match("https://example.org/article645964.html"))
        self.assertIsNone(screen.match("https://example.org/hemodromograph645964.html?ref=news"))

    def test_generated_retail_filename_targets_an_opaque_id_and_preserves_year_slugs(self):
        screen = PublisherBlocklist()
        reason = "generated-retail:dashed-item-path"
        self.assertEqual(screen.match("https://example.org/fpyz-28308letid.htm"), reason)
        self.assertEqual(screen.match("https://example.org/gluy-52165qvj01br/acf.htm"), reason)
        self.assertIsNone(screen.match("https://example.org/tanken-2020tenjiku.html"))

    def test_affiliate_route_repeats_the_prefecture_component(self):
        screen = PublisherBlocklist()
        reason = "location-affiliate:repeated-prefecture-doorway"
        self.assertEqual(screen.match("https://example.net/hyogoken/hyogoken_190.html"), reason)
        self.assertEqual(screen.match("https://example.net/gummaken/gummaken_7/"), reason)
        self.assertEqual(screen.match("https://example.net/mieken/mieken-12/mieken_12_baito12.html"), reason)
        self.assertIsNone(screen.match("https://example.net/mieken/mieken-12/mieken_13_baito12.html"))
        self.assertEqual(screen.match("https://example.net/hokkaido/hokkaido_15/sim5.html"), reason)
        self.assertEqual(screen.match("https://example.net/hokkaido/hokkaido_9/hokkaido_9_ys5/"), reason)
        self.assertIsNone(screen.match("https://example.net/hokkaido/hokkaido_9/hokkaido_8_ys5/"))
        self.assertIsNone(screen.match("https://example.net/hokkaido/hokkaido_9/railway-history/"))
        self.assertEqual(screen.match("https://example.net/okinawa/okinawa-1/okinawa_1_yado44.html"), reason)
        self.assertIsNone(screen.match("https://example.net/hokkaido/nagano_15/sim5.html"))
        self.assertIsNone(screen.match("https://example.net/hyogoken/hokkaido_190.html"))
        self.assertIsNone(screen.match("https://example.net/hyogoken/hyogoken_20261123.html"))

    def test_short_host_doorway_and_two_digit_php_variants(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://it-blade.xyz/" + quote("茨城県茨城町の絵画買取.html")),
                         "location-affiliate:xyz-municipality-or-station-doorway")
        query = quote("タンス-修理方法")
        self.assertEqual(screen.match(f"https://example.org/docs/fs94kj.php?7b8bde={query}"),
                         "search-snippets:coded-site-php")
        self.assertIsNone(screen.match(f"https://example.org/docs/fs94kj.php?q={query}"))

    def test_nested_loan_host_tree_and_two_hash_query(self):
        screen = PublisherBlocklist()
        reason = "location-affiliate:nested-loan-host-tree"
        self.assertEqual(screen.match("https://01caching.bex.jp/"), reason)
        self.assertEqual(screen.match("https://aeru.01mobit.01caching.bex.jp/other/"), reason)
        self.assertIsNone(screen.match("https://other.bex.jp/other/"))
        self.assertIsNone(screen.match("https://01caching.bex.jp.example.org/"))
        path = "/elw_reelelt_d_pi.php"
        query = "/26bf0dca027e32/label/24a90c1b8c1485/"
        self.assertEqual(screen.match("https://example.org" + path + "?" + query),
                         "generated-retail:two-hash-php-query")
        self.assertIsNone(screen.match("https://example.org" + path + "?path=" + query))
        self.assertIsNone(screen.match("https://example.org/another.php?" + query))

    def test_screen_recorder_rule_identifies_both_keyword_wrappers(self):
        screen = PublisherBlocklist()
        reason = "search-snippets:repeated-screen-recorder-keywords"
        self.assertEqual(screen.match("https://example.org/cam-recorder/camstudio-mp4-camstudio-guide.html"), reason)
        self.assertEqual(screen.match(
            "https://example.org/screen-recorder-windows-7/sukurinrekoda-guide-sukurinrekoda-obs.html"), reason)
        self.assertIsNone(screen.match("https://example.org/cam-recorder/camstudio-guide.html"))

    def test_generated_retail_php_route_requires_bare_numbered_query(self):
        screen = PublisherBlocklist()
        reason = "generated-retail:opaque-php-query"
        self.assertEqual(screen.match("https://example.org/report.php?goods/00932321084.html"), reason)
        self.assertEqual(screen.match("https://example.org/model.php?hbaf-15005u813db.html"), reason)
        self.assertIsNone(screen.match("https://book.xmbs.jp/report.php?ID=example&serial=364587"))
        self.assertIsNone(screen.match("https://example.org/report.php?1234567"))
        self.assertIsNone(screen.match("https://example.org/news.php?hbaf-15005u813db.html"))

    def test_snippet_campaign_accepts_an_unknown_short_project_with_the_same_opaque_route(self):
        screen = PublisherBlocklist()
        reason = "search-snippets:short-project-and-opaque-path"
        self.assertEqual(screen.match("https://aaqk.podarki78.ru/40/d99441817cf9b"), reason)
        self.assertEqual(screen.match("https://zzzx.another-project.site/258964-176"), reason)
        self.assertIsNone(screen.match("https://news.example.ru/258964-176"))
        self.assertIsNone(screen.match("https://aaqk.podarki78.ru/about/"))
        self.assertIsNone(screen.match("https://aaqk.podarki78.ru/40/d99441817cf9b?read=1"))

    def test_generated_snippet_project_scopes_use_the_reviewed_host_shape(self):
        screen = PublisherBlocklist()
        reason = "jelika.ru:generated-snippet-projects"
        self.assertEqual(screen.match("https://kwzy.jelika.ru/69"), reason)
        self.assertEqual(screen.match("https://wxyz.jelika.ru/recent/123"), reason)
        self.assertIsNone(screen.match("https://jelika.ru/about/"))
        self.assertIsNone(screen.match("https://news1.jelika.ru/"))
        self.assertIsNone(screen.match("https://kwzy.jelika.ru.example.org/"))
        self.assertIsNone(screen.match("https://kwzy.example.org/"))

    def test_firebase_snippet_campaign_matches_only_confirmed_naming_families(self):
        screen = PublisherBlocklist()
        scope = "firebase:usenetlibrary-snippet-network"
        self.assertEqual(screen.match("https://studioxqrze.web.app/vumy.html"), "firebase:studio-snippet-network")
        for host in ("usenetlibraryssww.firebaseapp.com", "usenetlibraryyygr.web.app", "usenetlibraryyyg.web.app"):
            self.assertEqual(screen.match(f"https://{host}/"), scope)
            self.assertEqual(screen.match(f"https://{host}/archive/2025/article.html"), scope)
        for host in ("usenetlibrary.web.app", "usenetlibraryss55.firebaseapp.com",
                     "usenetlibraryssww.example.org", "usenetlibraryssswww.web.app",
                     "demo.usenetlibraryssww.web.app", "publiclibraryabcd.web.app"):
            self.assertIsNone(screen.match(f"https://{host}/archive/2025/article.html"))

    def test_firebase_numbered_snippet_route_requires_the_complete_shape(self):
        screen = PublisherBlocklist()
        route = "/dutum/cbd424.html"
        self.assertEqual(screen.match(f"https://independent-example.web.app{route}"), "firebase:numbered-snippet-route")
        self.assertEqual(screen.match("https://unseen-example.firebaseapp.com/gukyg/thccbd31.html"),
                         "firebase:numbered-snippet-route")
        self.assertEqual(screen.match("https://unknown.web.app/kybuk/352.html"), "firebase:numbered-snippet-route")
        self.assertEqual(screen.match("https://jppsvw.web.app/facebookandroid-jynu.html"),
                         "firebase:jp-project-and-download-path")
        self.assertIsNone(screen.match("https://jppsvw.web.app/main.html"))
        self.assertEqual(screen.match("https://binarybmg.web.app/wikoff63467doxe/dmm-fx-tame.html"),
                         "firebase:coded-directory-and-snippet-path")
        self.assertIsNone(screen.match("https://binarybmg.web.app/wiki/dmm-fx-tame.html"))
        for url in ("https://independent-example.web.app/about-cbd/cbd424.html",
                    "https://typecooker-jp.web.app/",
                    f"https://independent-example.web.app{route}?view=full",
                    f"https://independent-example.example.org{route}"):
            self.assertIsNone(screen.match(url))

    def test_firebase_matches_recombined_project_name_parts(self):
        screen = PublisherBlocklist()
        for host in ("netdocsgndb.firebaseapp.com", "netdocszlgh.web.app", "netdocswxyz.web.app"):
            self.assertEqual(screen.match(f"https://{host}/entry"),
                             "firebase:netdocs-snippet-network")
        for host in ("netdocs.web.app", "onetdocsgndb.firebaseapp.com",
                     "netdocs1234.web.app", "netdocsgndb.org"):
            self.assertIsNone(screen.match(f"https://{host}/entry"))

    def test_generated_retail_scopes_require_the_reviewed_host_and_route(self):
        screen = PublisherBlocklist()
        tea = "http://flaregun.io/index.php?concubinary/cabrit1197681.html"
        clothes = "https://www.cafe-studio.jp/s1c9ux7vsa/post.htm"
        self.assertEqual(screen.match(tea), "flaregun.io:dictionary-retail-query")
        self.assertEqual(screen.match(clothes), "cafe-studio.jp:generated-resale-post")
        for url in (tea.replace("flaregun.io", "shop.flaregun.io"), tea + "&view=1",
                    "http://flaregun.io/index.php?category=tea",
                    clothes.replace("www.", "shop."), clothes + "?view=1",
                    "https://www.cafe-studio.jp/about/"):
            self.assertIsNone(screen.match(url))

    def test_exam_archive_restricts_query_shape_and_exact_host(self):
        screen = PublisherBlocklist()
        root = "https://championsgroup.com"
        query = quote("模擬問題集-727373/AD0-E551-exam.html")
        self.assertEqual(screen.match(root + "/?exam=" + query),
                         "championsgroup.com:verified-exam-campaign-exam")
        for url in (root + "/", root + "/?exam=overview",
                    root + "/?exam=" + query + "&view=preview",
                    root + "/?test=" + query, root + "/blog/?exam=" + query,
                    "https://blog.championsgroup.com/?exam=" + query):
            self.assertIsNone(screen.match(url))

    def test_clipped_snippet_scope_preserves_other_routes(self):
        screen = PublisherBlocklist()
        root = "https://stg-origin.aegpresents.com"
        scope = "stg-origin.aegpresents.com:letter-and-number-clipped-snippets"
        self.assertEqual(screen.match(root + "/o-5601.php"), scope)
        self.assertEqual(screen.match(root + "/j-19644.php"), scope)
        for url in (root + "/q-871.php", root + "/events/j-19644.php",
                    root + "/j-19644.php?view=full",
                    "https://aegpresents.com/j-19644.php"):
            self.assertIsNone(screen.match(url))
        newspaper = "https://extra.ostsee-zeitung.de"
        self.assertEqual(screen.match(newspaper + "/i-4414.html"),
                         "extra.ostsee-zeitung.de:four-digit-clipped-snippet-html-route")
        self.assertIsNone(screen.match(newspaper + "/i-441.html"))
        self.assertIsNone(screen.match(newspaper + "/i-4414.php"))
        self.assertIsNone(screen.match("https://nan-paso.com/w-2036.html"))
        self.assertIsNone(screen.match("https://mibon.jp/i-258176.php"))

    def test_localized_catalogue_covers_the_exact_host(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://www.musyuse.net/Dti/Series1/10412/index.html"),
                         "musyuse.net:dti-automatically-localized-detail-pages")
        self.assertEqual(screen.match("https://musyuse.net/Mgs/Mgs0/gallery172/index.html"),
                         "musyuse.net:mgs-automatically-localized-gallery-pages")
        for url in ("https://musyuse.net/Dti/Series1/index.html",
                    "https://musyuse.net/Dti/Series1/10412/index.html?view=full",
                    "https://musyuse.net/Dti/Series1/10412/photo.html",
                    "https://musyuse.net/Mgs/Mgs0/gallery172/photo.html"):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), "musyuse.net:automatically-localized-video-catalogue")
        self.assertIsNone(screen.match("https://mirror.musyuse.net/Dti/Series1/10412/index.html"))

    def test_employment_scopes_match_only_verified_region_and_job_slots(self):
        childcare = "https://kidrockrebelsoul.com"
        regional = "https://xn--3kqxf2a3034b.x0.com"
        live_chat = "https://xn--eckvdwa6181a8r2c.jpn.org"
        screen = PublisherBlocklist()
        self.assertEqual(screen.match(childcare + "/yamanashiken/yamanashiken_3/yamanashiken_3_kyujin50.html"),
                         "kidrockrebelsoul.com:station-slotted-childcare-jobs")
        self.assertEqual(screen.match(childcare + "/yamanashiken/yamanashiken_3/yamanashiken_3_yushi50.html"),
                         "location-affiliate:repeated-prefecture-doorway")
        scope = "xn--3kqxf2a3034b.x0.com:generated-regional-affiliate-doorways"
        for path in ("/seikan/1722/", "/floorlady/1888/", "/seikan/1722/?view=full"):
            self.assertEqual(screen.match(regional + path), scope)
        self.assertEqual(screen.match(live_chat + "/livechat/8928/"), "xn--eckvdwa6181a8r2c.jpn.org:location-swapped-recruitment")
        self.assertEqual(screen.match(live_chat + "/seikan/1722/"),
                         "xn--eckvdwa6181a8r2c.jpn.org:location-swapped-recruitment")
        for url in (childcare + "/yamanashiken/",
                    childcare + "/yamanashiken/yamanashiken_3/yamanashiken_4_kyujin50.html",
                    "https://xn--czro89bz5ie22a.x0.com/shohyo/file/"):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))

    def test_retail_insertion_scope_requires_the_witnessed_bare_query(self):
        screen = PublisherBlocklist()
        root = "https://silencersonline.com"
        scope = "silencersonline.com:wander-retail-insertion-query"
        self.assertEqual(screen.match(root + "/wander.php?abcdefg12345h012345.htm"), scope)
        self.assertEqual(screen.match(root + "/wander.php?abcdefg12345hjk-item/12345.htm"), scope)
        for path in ("/wander.php?id=abcdefg12345h012345.htm",
                     "/wander.php?abcdefg12345h012345.htm&preview=1",
                     "/wander.php?too-short.htm",
                     "/other.php?abcdefg12345h012345.htm"):
            with self.subTest(path=path):
                self.assertIsNone(screen.match(root + path))

    def test_numeric_faq_scopes_keep_other_widths_and_subpaths(self):
        screen = PublisherBlocklist()
        for host, path, scope in (("brickmovie.net", "/123456/", "6-digit-search-faq-collage"),
                                  ("scoopmovie.net", "/12345/", "5-digit-search-faq-collage")):
            with self.subTest(host=host):
                root = f"https://{host}"
                self.assertEqual(screen.match(root + path), f"{host}:{scope}")
                self.assertIsNone(screen.match(root + "/archive" + path))
                self.assertIsNone(screen.match(root + path + "?view=all"))
                self.assertIsNone(screen.match(root + path[:-1] + "7/"))

    def test_literal_prefix_respects_segment_and_host_boundaries(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "blocklist.json"
            path.write_text(json.dumps({"evidence_revision": "snapshot", "scopes": [
                {"id": "confirmed", "host": "shared.example", "scope": "path_prefix",
                 "path": "/user/campaign", "confirmed_rows": [11, 22]},
            ]}))
            screen = PublisherBlocklist(path)
        self.assertEqual(screen.match("https://www.shared.example/user/campaign/item.html"), "confirmed")
        self.assertEqual(screen.match("https://shared.example/user/campaign?q=2"), "confirmed")
        for url in ("", "https://shared.example/user/campaigner/", "https://other.shared.example/user/campaign/",
                    "https://shared.example/unrelated/?q=/user/campaign", "https://[invalid"):
            self.assertIsNone(screen.match(url))

    def test_municipality_scope_precedes_the_whole_host_fallback(self):
        screen = PublisherBlocklist()
        path = quote("/福島県/広野町/")
        self.assertEqual(screen.match("http://Digi-Tsuhan.jp." + path), "digi-tsuhan.jp:municipality")
        for route in ("/東京都/広野町/", path + "staff/", "/福島県/"):
            self.assertEqual(screen.match("https://digi-tsuhan.jp" + route),
                             "digi-tsuhan.jp:location-swapped-water-delivery-affiliate")
        self.assertIsNone(screen.match("https://ja.wikipedia.org" + path))

    def test_sbic_host_scope_includes_single_posts_and_dated_archives(self):
        screen = PublisherBlocklist()
        for path in ("/", "/app3/?m=20220119", "/app3/?p=20220119", "/other/path/"):
            self.assertEqual(screen.match("https://sbic.sub.jp" + path),
                             "sbic.sub.jp:sitewide-promotional-assembly")
        self.assertIsNone(screen.match("https://other.sbic.sub.jp/app3/?m=20220119"))

    def test_keyword_and_attachment_scopes_preserve_primary_articles(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://www.keyman.or.jp/kw/example/"),
                         "keyman.or.jp:assembled-keyword-pages")
        self.assertIsNone(screen.match("https://www.keyman.or.jp/nw/example/"))
        self.assertIsNone(screen.match("https://www.keyman.or.jp/kw2/example/"))
        self.assertEqual(screen.match("https://workfreelife.net/archives/3061/yamashitahiroko"),
                         "workfreelife.net:attachment-headline-collages")
        self.assertIsNone(screen.match("https://workfreelife.net/archives/3061/"))

    def test_numbered_slug_scopes_keep_other_post_and_category_urls(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://afacontgroup.com/t1508702496750858240/"),
                         "afacontgroup.com:affiliate-wrapped-posts")
        self.assertEqual(screen.match("https://nissho-jyouhou.jp/deaikei_yarimoku/sokuhame01469"),
                         "nissho-jyouhou.jp:affiliate-profiles")
        for url in ("https://afacontgroup.com/", "https://afacontgroup.com/t1508702496750858240/about/",
                    "https://afacontgroup.com/t150870249675085824/",
                    "https://afacontgroup.com/t１５０８７０２４９６７５０８５８２４０/"):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), "afacontgroup.com:unrelated-prose-in-affiliate-posts")
        self.assertIsNone(screen.match("https://blog.afacontgroup.com/"))
        self.assertIsNone(screen.match("https://nissho-jyouhou.jp/deaikei_yarimoku/"))
        self.assertIsNone(screen.match("https://nissho-jyouhou.jp/deaikei_sefure/sokuhame01469"))

    def test_generated_path_segments_must_match_the_verified_route_shape(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://yerflb.info/cate_123ab890/cont_456cd123/"),
                         "yerflb.info:padded-earnings-offers")
        self.assertEqual(screen.match("https://infofeeder.info/aomoriken/aomoriken_21/aomoriken_21_yushi8.html"),
                         "infofeeder.info:station-loan-template")
        self.assertEqual(screen.match("https://touch-droid.com/aomoriken/aomoriken_21/aomoriken_21_money8.html"),
                         "touch-droid.com:station-loan-template")
        self.assertEqual(screen.match("https://infofeeder.info/aomoriken/aomoriken_21/aomoriken_21_money8.html"),
                         "location-affiliate:repeated-prefecture-doorway")
        for url in ("https://example.jp/cate_123ab890/cont_456cd123/",
                    "https://yerflb.info/cate_123ab890/",
                    "https://yerflb.info/cate_123ab890/cont_456cd123/?view=all",
                    "https://infofeeder.info/aomoriken/aomoriken_21/aomoriken_26_yushi8.html",
                    "https://infofeeder.info/aomoriken/akitaken_21/akitaken_21_yushi8.html",
                    "https://touch-droid.com/aomoriken/aomoriken_21/station.html"):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))

    def test_auction_scope_preserves_neighboring_routes(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://mac-hadis.com" + quote("/トルクレンチ-rc-76/")),
                         "mac-hadis.com:generated-auction-lot-copy")
        for path in ("/トルクレンチ-rc-761/", "/トルクレンチ-rc-76/buyback/"):
            self.assertIsNone(screen.match("https://mac-hadis.com" + quote(path)))

    def test_two_verified_tweet_roundup_scopes_preserve_the_exact_registered_routes(self):
        screen = PublisherBlocklist()
        path = "/t1509378871681945603/"
        for host, scope, permits_query in (("jazong.com", "nineteen-digit-tweet-search-pages", False),
                                           ("voyalamoda.com", "fragmented-post-montage", True)):
            base = f"https://{host}"
            mark = (SOCIAL_FORM, f"{host}:{scope}")
            self.assertIsNone(screen.match(base + path))
            self.assertIsNone(screen.headline_feed_scope(base + path))
            self.assertEqual(screen.source_form(base + path), mark)
            self.assertEqual(screen.source_form(base + path + "?ref=1"), mark if permits_query else None)
            for url in (base, base + "/t150937887168194560/", base + path + "about/", "https://blog." + host + path):
                self.assertIsNone(screen.source_form(url))
        for url in ("https://ochamaru.net/event02/?f_name=first&l_name=last", "https://other.example" + path):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))
                self.assertIsNone(screen.source_form(url))

    def test_cloned_outlet_category_precedes_the_whole_host_fallback(self):
        screen = PublisherBlocklist()
        base = "https://nchl.wwmp.org.za"
        expected = "nchl.wwmp.org.za:cloned-outlet-items"
        for path in ("/a-price/12345abcd1234567890000/", "/egaos/1234abcdefgh1234"):
            self.assertEqual(screen.match(base + path), expected)
        for url in (base + "/about/", base + "/a-price/1234abcd1234567890000/",
                    base + "/egaos/1234abcdefgh1234?tag=home", base + "/shop/1234abcdefgh1234"):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), "nchl.wwmp.org.za:assembled-merchant-collages")
        self.assertIsNone(screen.match("https://wwmp.org.za/egaos/1234abcdefgh1234"))

    def test_coded_retail_query_leaves_the_school_and_named_queries_eligible(self):
        screen = PublisherBlocklist()
        base = "https://creativewriting.jscc.edu/index.php"
        expected = "creativewriting.jscc.edu:coded-retail-reviews"
        for query in ("abcd-4example9999sample-10966-cq", "abcd/62example2e204968929122905"):
            self.assertEqual(screen.match(base + "?" + query), expected)
        for url in (base, base + "?course=abcd-4example9999sample-10966-cq",
                    base + "?abcd-4example9999sample-10966-cq&ref=main",
                    "https://jscc.edu/index.php?abcd/62example2e204968929122905"):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))

    def test_cached_headline_archive_is_limited_to_the_verified_subdomain_and_path(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://nabe.oroti.net/cache_text/13102202/0087.html"),
                         "nabe.oroti.net:cached-headline-stream")
        for url in ("https://nabe.oroti.net/cache_textual/13102202/0087.html",
                    "https://nabe.oroti.net/about/",
                    "https://other.oroti.net/cache_text/13102202/0087.html"):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))

    def test_snippet_and_rewrite_scopes_preserve_neighboring_routes(self):
        screen = PublisherBlocklist()
        upost = "https://upost.info"
        mahjong = "https://d4ydactu.wordpress.com"
        juice = "https://oshun-france.com"
        self.assertEqual(screen.match(upost + "/tag/fyijika-666973696361"),
                         "upost.info:encoded-tag-snippet-archives")
        self.assertEqual(screen.match(mahjong + quote("/2013/08/09/本町のフリー雀荘での負け方だ！/")),
                         "d4ydactu.wordpress.com:dated-mahjong-snippets")
        self.assertEqual(screen.match(juice + quote("/美味しい青汁マニアの激安情報/")),
                         "oshun-france.com:green-juice-doorway")
        self.assertEqual(screen.match(upost + "/post/31383432353133393330"),
                         "upost.info:assembled-translated-article-fragments")
        for url in (mahjong + quote("/2013/08/09/本町の旅行記/"),
                    juice + quote("/防災用品大好き♪/"),
                    "https://another.wordpress.com" + quote("/2013/08/09/本町のフリー雀荘での負け方だ！/")):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))

    def test_clinic_host_and_board_route_scopes(self):
        screen = PublisherBlocklist()
        clinic = "https://chiro1.hamamatu.org"
        board = "https://fu-point.com"
        self.assertEqual(screen.match(clinic + quote("/2016/10/03/整体-19/")),
                         "chiro1.hamamatu.org:sitewide-clinic-rewrites")
        self.assertEqual(screen.match(board + quote("/line/愛媛lineid交換募集掲示板/宇和島市lineid交換募集掲示板/")),
                         "fu-point.com:location-substituted-board-landing")
        self.assertEqual(screen.match(clinic + quote("/2020/01/01/側彎症/")),
                         "chiro1.hamamatu.org:sitewide-clinic-rewrites")
        self.assertIsNone(screen.match("https://other.chiro1.hamamatu.org/"))
        for url in (board + quote("/line/愛媛lineid交換募集掲示板/"),
                    board + quote("/line/愛媛lineid交換募集掲示板/宇和島市素人掲示板/")):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), "fu-point.com:location-swapped-dating-board-copy")
        self.assertIsNone(screen.match("https://other.fu-point.com/"))

    def test_unsupported_numbered_story_urls_and_query_boundaries_remain_eligible(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("http://panchira.b-sixx.com/5697.html"),
                         "panchira.b-sixx.com:synthetic-numbered-stories")
        self.assertEqual(screen.match("http://ironodata.info/comic/comic.php?color=%E7%A5%9E%E7%AB%A5"),
                         "ironodata.info:comic-search-qa-collage")
        for url in ("http://panchira.b-sixx.com/", "http://panchira.b-sixx.com/10033.html",
                    "http://panchira.b-sixx.com/category/5697.html", "http://panchira.b-sixx.com/5697.php",
                    "http://other.b-sixx.com/5697.html", "http://ironodata.info/comic/comic.php",
                    "http://ironodata.info/comic/comic.php?color=",
                    "http://ironodata.info/comic/comic.php?color=x&color=y",
                    "http://ironodata.info/comic/comic.php?color=x&isbn=1234",
                    "http://ironodata.info/travel/travel.php?color=x"):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))

    def test_headline_navigation_only_marks_verified_numbered_routes(self):
        screen = PublisherBlocklist()
        host = "guragazo.warotamaker2.com"
        for slug in ("12345678", "123456789"):
            with self.subTest(slug=slug):
                self.assertEqual(screen.headline_feed_scope(f"https://{host}/feed/{slug}/"),
                                 f"{host}:numeric-headline-feed-{len(slug)}")
        for url in (f"https://{host}/feed/", f"https://{host}/feed/atom/",
                    f"https://{host}/feed/1234567/", f"https://{host}/feed/1234567890/",
                    f"https://{host}/feedback/123456789/",
                    f"https://{host}/feed/123456789/about/",
                    "https://other.warotamaker2.com/feed/123456789/"):
            with self.subTest(url=url):
                self.assertIsNone(screen.headline_feed_scope(url))

    def test_rewritten_search_covers_other_paths_on_the_exact_host(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("http://msc2011.org/admin-21395/"),
                         "msc2011.org:numbered-rewritten-search-articles")
        for url in ("http://msc2011.org/", "http://msc2011.org/admin-351/",
                    "http://msc2011.org/admin-21395/guide", "http://msc2011.org/article-21395/"):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), "msc2011.org:unrelated-prose-in-keyword-slots")
        self.assertIsNone(screen.match("http://other.msc2011.org/admin-21395/"))

    def test_mixed_review_catalogue_scope_takes_precedence_over_cross_host_pickup_rule(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("http://happyhealthyhorses.be/pickup/S1727328"),
                         "happyhealthyhorses.be:synthetic-retail-reviews")
        for url in ("http://happyhealthyhorses.be/", "http://happyhealthyhorses.be/pickup-points/",
                    "http://blog.happyhealthyhorses.be/news/"):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))
        self.assertEqual(screen.match("http://example.be/pickup/S1727328"),
                         "generated-retail:pickup-product-id")
        self.assertEqual(screen.match("http://blog.happyhealthyhorses.be/pickup/S1727328"),
                         "generated-retail:pickup-product-id")

    def test_keyword_montage_routes_and_host_tree(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("https://www.guideme.jp/pk/%E6%89%8B%E8%8A%B8"),
                         "guideme.jp:keyword-snippet-montage")
        self.assertEqual(screen.match("https://guideme.jp/kwd.php?keyword=手芸"),
                         "guideme.jp:keyword-lookup-snippet-montage")
        for url in ("https://guideme.jp/", "https://guideme.jp/kwd.php?keyword=",
                    "https://guideme.jp/kwd.php?keyword=手芸&mode=article",
                    "https://guideme.jp/pk-results/手芸", "https://news.guideme.jp/?rssid=376",
                    "https://tv.guideme.jp/v5922_2020-11-22.html"):
            with self.subTest(url=url):
                self.assertEqual(screen.match(url), "search-snippets:generated-curation-host-tree")
        self.assertIsNone(screen.match("https://other.example.org/pk/手芸"))

    def test_second_headline_feed_stays_within_the_verified_host_and_route(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.headline_feed_scope("http://sheen.warotamaker.com/feed/931877691/"),
                         "sheen.warotamaker.com:numeric-headline-feed-9")
        self.assertIsNone(screen.headline_feed_scope("http://sheen.warotamaker.com/feed/93187769/"))
        self.assertIsNone(screen.headline_feed_scope("http://blog.warotamaker.com/feed/931877691/"))

    def test_choichoi_feed_scope_requires_nine_digits_and_the_exact_host(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.headline_feed_scope("http://choichoi.warotamaker.com/feed/542518153/"),
                         "choichoi.warotamaker.com:numeric-headline-feed-9")
        for url in ("http://choichoi.warotamaker.com/feed/54251815/",
                    "http://choichoi.warotamaker.com/archives/542518153/",
                    "http://another.warotamaker.com/feed/542518153/"):
            with self.subTest(url=url):
                self.assertIsNone(screen.headline_feed_scope(url))

    def test_recruitment_scope_covers_verified_campaign_host(self):
        screen = PublisherBlocklist()
        host = "https://nightwork-kyujin.sakura.ne.jp"
        for path in ("/floorlady/1200/", "/hostess/1200/", "/snack/1200/", "/about/"):
            self.assertEqual(screen.match(host + path),
                             "nightwork-kyujin.sakura.ne.jp:location-swapped-recruitment")
        self.assertIsNone(screen.match("https://unrelated.sakura.ne.jp/floorlady/1200/"))
        self.assertIsNone(screen.match("https://example.org/floorlady/1200/"))

    def test_automatic_encyclopedia_scope_covers_the_account(self):
        screen = PublisherBlocklist()
        host = "http://autopedia.jpn.org"
        self.assertEqual(screen.match(host + "/q/%C2%E5%B0%CC"),
                         "autopedia.jpn.org:automatic-encyclopedia")
        self.assertEqual(screen.match(host + "/abst/%C2%E5%B0%CC"),
                         "autopedia.jpn.org:automatic-encyclopedia")
        self.assertIsNone(screen.match("http://other.jpn.org/abst/%C2%E5%B0%CC"))

    def test_second_cached_headline_host_keeps_unrelated_paths_eligible(self):
        screen = PublisherBlocklist()
        self.assertEqual(screen.match("http://textlog.oroti.net/cache_text/171215/0065.html"),
                         "textlog.oroti.net:cached-headline-stream")
        self.assertEqual(screen.match("http://textlog.oroti.net/log.php?id=150717"),
                         "textlog.oroti.net:cached-headline-stream")
        self.assertIsNone(screen.match("http://sample.oroti.net/log.php?id=150717"))

    def test_recent_review_and_listing_scopes_respect_archive_boundaries(self):
        screen = PublisherBlocklist()
        for host, path, scope, controls in (
            ("chomatome.warotamaker.com", "/feed/410106943/", "nine-digit-headline-feed",
             ("/feed/4101069430/", "/feed/410106943?source=other", "/about/")),
            ("socialnetworkgame.warotagamer.com", "/feed/274888610/", "nine-digit-forum-feed",
             ("/feed/27488861/", "/feed/274888610?source=other", "/about/")),
            ("2chmatome.warotamaker2.com", "/feed/55394268/", "verified-8-digit-headline-feed",
             ("/feed/5539426/", "/feed/55394268?source=other", "/about/")),
            ("new.warotamaker2.com", "/feed/118449533/", "verified-nine-digit-assembled-headlines",
             ("/feed/11844953/", "/feed/118449533?source=other", "/about/")),
            ("response.co.in", "/lancegay/919170", "lancegay-six-digit-product-reviews",
             ("/lancegay/", "/lancegay/12345", "/help/919170")),
            ("xedcui.wp.xdomain.jp", "/1740.html", "four-digit-affiliate-and-diary-splices",
             ("/176.html", "/1740.htm", "/archive/1740.html")),
            ("pilot-service.ru", "/pornogratuites/blog-entry-13010.html", "mirrored-image-posts",
             ("/pornogratuites/blog-entry-1301.html", "/blog-entry-13010.html", "/about/")),
            ("kingoffighters12.com", "/192897/", "six-digit-faq-assembly",
             ("/8292/", "/192897?source=other", "/category/192897/")),
            ("knowledge-leaf.2-d.jp", "/qa.php?k=sample", "rehosted-keyword-qa-results",
             ("/qa.php", "/qa.php?k=", "/qa.php?k=sample&other=1", "/search.php?k=sample")),
            ("moprcy.com", "/c16h10/144922.html", "fiction-in-numbered-catalogue",
             ("/c16h10/14492.html", "/c16h10/144922.html?source=other", "/other/144922.html")),
            ("mono.flier.jp", "/aws/rev/183658.php", "mixed-review-catalogue",
             ("/aws/rev/1234.php", "/aws/rev/183658.html", "/aws/product/183658.php")),
            ("catbjt.tokyo", "/palpability/91932.html", "injected-products-and-articles", ()),
            ("xn--vusz2dl9el8og0sx4n.xyz", "/山形県/真室川町/", "municipality-hair-loss-copy",
             ("/山形県/", "/山形県/真室川町/会社概要/")),
            ("gagastore.at-ninja.jp", "/買取査定書雛形.html", "spun-buyback-html",
             ("/会社案内.html", "/買取査定書雛形.htm", "/買取査定書雛形.html?print=1")),
            ("korotte.hatenadiary.jp", "/entry/2018/06/07/150035", "dated-renovation-montage",
             ("/entry/2019/06/07/150035", "/archive/2018/06/07", "/entry/2018/06/07/about")),
            ("qlupuhoxeaemegapist.hatenablog.jp", "/entry/2018/08/02/080011", "dated-affiliate-montage",
             ("/entry/2017/08/02/080011", "/archive/2018/08/02", "/entry/2018/08/02/about")),
            ("bzyjww92922c0m.com", "/rrcrrzmfsp/1100.html", "multilingual-keyword-html",
             ("/rrcrrzmfsp/11000.html", "/rrcrrzmfsp/1100.htm", "/about/")),
            ("6scotch.info", "/t1617896931438759939/", "prefixed-reply-montage",
             ("/t161789693143875993/", "/about/", "/t/1617896931438759939/")),
            ("aesarch.com", "/t1609021654738272256/", "verified-prefixed-social-result-splices",
             ("/t160902165473827225/", "/749html", "/t1609021654738272256?view=preview")),
            ("xfgo.s1001.xrea.com", "/archives/92457", "archive-antenna-scrapes",
             ("/archives2/9245", "/news/92457")),
            ("keywords.jp", "/aa1045398708/cc1087858241.html", "coded-merchant-snippet-pages",
             ("/aa104539870/cc1087858241.html", "/aa1045398708/cc1087858241.htm", "/help.html")),
            ("menmedsonline.com", "/date/2018/07/02", "canned-off-topic-question-answer-archives",
             ("/date/2019/07/02", "/date/2018/07/02?view=full", "/date/2018/07/02/about")),
            ("ja.qfojo.net", "/3673-advances-in-electronics-the-new-cell-microchip.html",
             "four-digit-localized-article-scrapes",
             ("/about.html", "/13673-advances-in-electronics-the-new-cell-microchip.html",
              "/news/3673-advances-in-electronics-the-new-cell-microchip.html")),
            ("marue-salon.jp", "/2021/02/26/フリーマネーカジノ2020/", "casino-snippet-date",
             ("/2021/02/27/フリーマネーカジノ2020/", "/2021/02/26/初めてのヘアカラーのご案内/", "/about/")),
            ("mydeals.jp", "/promo/museum.jr-central.co.jp", "merchant-coupon-slugs",
             ("/promo/pelicansoap", "/promo/otakon.jp?ref=help", "/how-to-use/otakon.jp")),
        ):
            with self.subTest(host=host):
                check = screen.headline_feed_scope if path.startswith("/feed/") and "warota" in host else screen.match
                self.assertEqual(check(f"https://{host}{path}"), f"{host}:{scope}")
                self.assertIsNone(check(f"https://blog.{host}{path}"))
                for control in controls:
                    self.assertIsNone(check(f"https://{host}{control}"))

    def test_exam_offer_scope_needs_witnessed_endpoint_parameter_and_slug(self):
        screen = PublisherBlocklist()
        value = quote("C-IBP-2111_日本語対策問題集-840405")
        self.assertEqual(screen.match(f"https://kamtiel.com/feed/?pages={value}"), "kamtiel.com:exam-feed-pages")
        for url in (f"https://other.example/feed/?pages={value}", f"https://kamtiel.com/?pages={value}",
                    f"https://kamtiel.com/feed/?pages={value}&lang=ja", "https://kamtiel.com/feed/?pages=2",
                    "https://trattnergroup.at/?category=news", "https://wechat-hk.com/?demo=welcome"):
            with self.subTest(url=url):
                self.assertIsNone(screen.match(url))

    def test_promotional_assembly_rules_match_only_reviewed_hosts_and_directory(self):
        screen = PublisherBlocklist()
        for host in ("akune.boy.jp", "dendenden.lolipop.jp"):
            for path in ("/", "/car/?p=105149", "/new/path"):
                self.assertEqual(screen.match("https://" + host + path),
                                 host + ":sitewide-promotional-assembly")
            self.assertIsNone(screen.match("https://blog." + host + "/car/"))
        for path in ("/event01", "/event01/?f_name=first&l_name=last"):
            self.assertEqual(screen.match("https://ochamaru.net" + path),
                             "ochamaru.net:generated-name-fortunes")
        for path in ("/", "/event010/", "/event02/"):
            self.assertIsNone(screen.match("https://ochamaru.net" + path))

    def test_archive_discovery_scopes_preserve_other_hosts_and_directories(self):
        screen = PublisherBlocklist()
        for host, path, scope, control in (
            ("jrtours.co.jp", "/keyword/新幹線/", "generated-travel-keyword-landings", "/tokyo_plan/"),
            ("e-himiko.net", "/event01/?l_name=test", "generated-name-fortunes", "/event010/"),
            ("e-miko.net", "/event01/index_01?l_name=test", "generated-name-fortunes", "/event02/"),
            ("hiroshi39jp.php.xdomain.jp", "/?p=123", "manufactured-video-threads", None),
            ("tomo5377.starfree.jp", "/2020/12/09/example/", "manufactured-video-threads", None),
        ):
            with self.subTest(host=host):
                self.assertEqual(screen.match("https://" + host + path), f"{host}:{scope}")
                self.assertIsNone(screen.match("https://other." + host + path))
                if control:
                    self.assertIsNone(screen.match("https://" + host + control))

    def test_fresh_sample_scope_boundaries(self):
        screen = PublisherBlocklist()
        for host, path, scope, allowed in (
            ("e-uranai.net", "/uranai/event03/divination", "generated-name-fortunes", "/uranai/event04/"),
            ("zemibimetsuseme.hatenablog.com", "/entry/2017/02/24/001024",
             "affiliate-ranking-review-montages", "/about/"),
            ("shimizuya.ho-zuki.com", "/test.html", "generated-keyword-word-salad", None),
        ):
            with self.subTest(host=host):
                self.assertEqual(screen.match("https://" + host + path), f"{host}:{scope}")
                self.assertIsNone(screen.match("https://other." + host + path))
                if allowed:
                    self.assertIsNone(screen.match("https://" + host + allowed))
