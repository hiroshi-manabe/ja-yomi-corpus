import gzip
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from audit_spam_specialists import overlaps
from draw_spam_precision_audit import draw
from spam_specialists import lexical_template_findings, page_findings, specialist_overlays


class SpamSpecialistTests(unittest.TestCase):
    def test_property_lead_generation_requires_sales_or_referral_language(self):
        cue = "property-article-with-brokerage-lead-generation"
        url = "https://example.org/column/42"
        advice = "住宅ローンを申し込む前に、残債と毎月の返済額を確認してください。"
        sales = "不動産を売却したい方は、まず無料査定から。弊社にお任せ下さい。無料査定はこちら。"
        article = "マンションの耐用年数は建物の構造で変わります。簡易査定にお申し込みください。"
        article += "コンシェルジュにお気軽にご相談ください。フォームよりお申し込みください。"
        appraisal = "不動産を売却したい方はお気軽にご相談ください。当社では現況のまま買取可能です。"
        appraisal += "お悩みの方はお気軽にご相談ください。"
        referral = advice + "お客様に合った金融機関のご提案ができます。お近くの店舗までお越しください。"
        procedure = ("買取の流れ\nSTEP1相談\n不動産の無料査定フォームにご記入ください。"
                     "\nSTEP2調査\n状況を確認します。\nSTEP3契約\n価格をご案内します。")
        for text in (sales, article, appraisal, referral, procedure):
            with self.subTest(text=text):
                self.assertEqual(page_findings(text, url)[cue], [(0, len(text))])
        for text in (
            advice,
            advice + "ご不明な点があればお気軽にご相談ください。",
            "不動産の一括査定には利点と注意点があります。複数の査定価格を比べましょう。",
            procedure.replace("無料査定フォームにご記入ください", "無料査定を依頼する場合もあります"),
        ):
            with self.subTest(text=text):
                self.assertNotIn(cue, page_findings(text, url))

    def test_long_spun_diary_requires_reused_phrases_in_separate_paragraphs(self):
        cue = "long-spun-diary-with-shared-source-paragraphs"
        filler = "夕方に玄関へ行き、小さな明かりを見ながら散歩に出ました。" * 8
        motifs = (
            "うちの母はトリマーの学校に行きたか",
            "やコオロギのように跳ねたりはしない",
            "の聖火台まで、絶やすことなく送られ",
            "、近所の住宅地はゴーストタウン化し",
        )
        url = "https://example.org/notes"
        paragraphs = [filler + motif for motif in motifs] + [filler] * 34
        self.assertIn(cue, page_findings("\n".join(paragraphs), url))
        self.assertNotIn(cue, page_findings("\n".join([filler + "".join(motifs)] + [filler] * 37), url))
        self.assertNotIn(cue, page_findings("\n".join([filler + motifs[0]] * 38), url))

    def test_download_doorway_requires_multiple_clipped_teasers(self):
        cue = "download-doorway-with-clipped-unrelated-game-copy"
        url = "https://example.org/puzzles/game-download/"
        lead = "Download game-download on PC\nゲームダウンロード\nプレイの準備をして！\n"
        paragraph = "この紹介ではステージごとに集めるアイテムとゲームの進め方を説明します。" * 27
        text = lead + "\n".join([paragraph + " […]続きを読む.."] * 4)
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("[…]", "続きを"), url))
        self.assertNotIn(cue, page_findings(text.replace("プレイの準備", "プレイの記録"), url))

    def test_battery_documentation_catches_brand_glued_to_japanese_text(self):
        cue = "event-platform-page-with-relabelled-battery-documentation"
        url = "https://peatix.com/event/104013"
        title = "Toshiba ノート電池の技術について"
        body = "バッテリーの説明です。型番 PA5013U-1BRS対応バッテリー。HPから提供された交換用Samsungバッテリー。"
        text = f"{title}\n{title}\n{body}"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(f"{title}\n{body}", url))
        self.assertNotIn(cue, page_findings(text, "https://example.org/event/104013"))

    def test_packed_php_query_requires_ordinal_and_hash_after_tab(self):
        cue = "php-search-route-with-packed-query-metadata"
        url = "https://example.org/search.php?tag=料理-保存%0915-4600cf"
        self.assertIn(cue, page_findings("料理の保存方法を調べました。", url))
        self.assertIn(cue, page_findings("料理の保存方法を調べました。", url.replace("%09", "\t")))
        self.assertNotIn(cue, page_findings("料理の保存方法を調べました。", url.replace("%09", "+")))
        self.assertNotIn(cue, page_findings("料理の保存方法を調べました。", url.replace("-4600cf", "")))

    def test_retail_doorway_requires_device_list_and_repeated_title(self):
        cue = "retail-doorway-with-device-list-and-repeated-title"
        title = "真鍮製の細長い文房具入れと小さな仕切り"
        text = (f"{title}ケータイ&スマホ・Android・iPhone&PCで欲しいならココ\n入口はこちら\n"
                "発送できる時期と取り扱い上の説明が続きます。見本と現品の色は変わる場合がございます。"
                "同じシリーズの製品を一覧から探すこともできます。"
                "保管するときは直射日光の当たらない棚に置いてください。\n"
                f"{title}")
        url = "https://example.org/1591.php"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("入口はこちら", "商品一覧"), url))
        self.assertNotIn(cue, page_findings(text, "https://example.org/article/"))

    def test_ceramide_rewrite_requires_the_opening_and_vitamin_template(self):
        cue = "rewritten-ceramide-affiliate-pitch"
        opening = "セラミドはことのほか値の高い原料の階級に含まれます。よって、化粧品への配合量については、売価が安ければ微量です。"
        vitamins = "ビタミンＡは皮膚の再生に関係し、ビタミンＣはコラーゲンの合成を促します。"
        self.assertIn(cue, lexical_template_findings(opening + vitamins))
        self.assertNotIn(cue, lexical_template_findings(opening))
        self.assertNotIn(cue, lexical_template_findings("セラミドは保湿剤にも使われます。" + vitamins))

    def test_scraped_book_catalogue_requires_the_edition_and_publisher_slots(self):
        cue = "scraped-book-catalogue-with-edition-slots"
        text = "カタログで見つけた近代史入門の5版。\n発行元 近代史編集部 .\nエディションノート\n作品紹介。"
        self.assertIn(cue, lexical_template_findings(text))
        self.assertNotIn(cue, lexical_template_findings(text.replace("の5版。", "を読みました。")))
        self.assertNotIn(cue, lexical_template_findings(text.replace("発行元", "編集")))
        source_first = text.split("\n", 1)[1]
        self.assertIn(cue, page_findings(source_first, "https://example.org/1234567.html"))
        self.assertNotIn(cue, page_findings(source_first, "https://example.org/books/1234567.html"))

    def test_download_listing_requires_the_stock_header_and_same_product_code(self):
        cue = "scraped-download-listing-with-matching-product-code"
        text = "作品紹介\n無料ダウンロード (pdf,rar,zip)\n紹介ページ : RJ01234567\n[画像提供元:DLsite.com]"
        url = "https://example.org/2021/03/rj01234567-example/"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, url.replace("01234567", "01234568")))
        self.assertNotIn(cue, page_findings(text.replace("無料ダウンロード", "公式紹介"), url))

    def test_deodorant_rewrite_requires_both_stock_topics(self):
        cue = "rewritten-deodorant-pitch-with-shared-foot-odor-copy"
        opening = "腋下の体臭とワキガについて「効いた」と腑に落ちた人向けにラポマインを説明します。"
        continuation = "足の臭いの根本である菌は、石鹸だけでは取り除けないそうです。"
        self.assertIn(cue, lexical_template_findings(opening + continuation))
        self.assertNotIn(cue, lexical_template_findings(opening))
        self.assertNotIn(cue, lexical_template_findings(opening.replace("「効いた」", "効果があった") + continuation))

    def test_matchmaking_rewrite_uses_shared_lead_and_closing_frames(self):
        cue = "rewritten-matchmaking-campaign"
        lead = "相手の年収を婚活の重要項目にすると、運命の人を見逃す場合がたくさんあります。"
        middle = "本人自身には見つけられなかったような理想の人と、親密になれる状況だって無理ではありません。"
        closing = "何か知らせたいケースでも、紹介者を通じて話すのが良識にあった行いです。"
        self.assertIn(cue, lexical_template_findings(lead + middle + closing))
        self.assertNotIn(cue, lexical_template_findings(lead + middle))

    def test_repeated_broken_attribution_across_blog_posts(self):
        cue = "spun-blog-text-with-broken-attribution-wrappers"
        url = "https://unknown.hatenablog.com/entry/2017/02/27/013314"
        text = (
            "本日ネットでみてみた情報では、「適度な水分を確保することが大切だとされています。"
            "朝食の前や運動のあとには意識して水分を取りましょう。」な、結論されていらしいです。\n"
            "「コラーゲンは動物の体に広く分布しているタンパク質で、筋肉や皮膚にも含まれています。"
            "年齢と共に変化します。」と、公表されているようです。\n"
            "「別の資料には食事ではさまざまな食材をとり、生活全体で見直したいとありました。"
            "決まった食品だけで毎日を過ごす人は多くありません。」と、提言されているそうです。"
        )
        self.assertIn(cue, page_findings(text, url))
        corrected = text.replace("な、結論されていらしい", "と、結論されているらしい")
        self.assertNotIn(cue, page_findings(corrected, url))

    def test_tv_affiliate_rewrite_requires_header_footer_and_numbered_page(self):
        heading = "番組の再放送 ↓↓動画のリンク↓↓"
        footer = "漫画村より超サクサクで見れるのに感動すべし！"
        reason = "rewritten-tv-streaming-affiliate"
        url = "https://another-site.net/page0331.html"
        self.assertIn(reason, page_findings(heading + "\n" + footer, url))
        self.assertNotIn(reason, page_findings(heading, url))
        self.assertNotIn(reason, page_findings(heading + "\n" + footer, "https://another-site.net/articles/0331"))

    def test_rewritten_hair_loss_keeps_prescription_corroboration(self):
        cue = "rewritten-regional-hair-loss-campaign"
        text = "強引な髪を綺麗にすること、またはこことは逆で、汚い状態でいるのも薄毛につながります。"
        ending = "薬のレシピを渡されるだけです。改善策にやりだそうと決断するけど行動できません。"
        self.assertIn(cue, lexical_template_findings(text + ending))
        self.assertNotIn(cue, lexical_template_findings(text + ending.replace("薬のレシピ", "薬")))

    def test_hair_growth_rewrite_accepts_the_alternate_repeated_opening(self):
        cue = "rewritten-regional-hair-loss-campaign"
        opening = ("いきなりの頭皮を洗うこと、またはこことは逆のことで、"
                   "綺麗な洗髪も適当で汚い頭皮でいるのは脱毛の原因になると言われています。")
        body = ("薬を選ぶときには医師または薬剤師に相談して、使い方を確認しましょう。" * 4
                + "生活習慣をもとに戻して育毛剤を使うと血流が良くなるそうです。")
        self.assertIn(cue, lexical_template_findings(opening + body))
        self.assertNotIn(cue, lexical_template_findings("頭皮を優しく洗うのも大切です。" + body))

    def test_hair_loss_with_rephrased_opening_and_late_treatment_warning(self):
        cue = "rewritten-regional-hair-loss-campaign"
        text = ("無理やりな頭皮を洗うこと、またはそれとはまるっきり逆のことで、薄毛になります。"
                "薬のレシピを渡されるだけといい、専門の医師を探すように促します。"
                "遅くなれば髪の状態が手遅れになることになります。")
        self.assertIn(cue, lexical_template_findings(text))
        self.assertNotIn(cue, lexical_template_findings(text.replace("手遅れ", "改善")))
        self.assertIn(cue, lexical_template_findings(text.replace("髪の状態が手遅れに", "髪の毛のスピードが悪く")))

    def test_rewritten_shopping_ranking_checks_multiple_intro_fields(self):
        cue = "rewritten-shopping-ranking-introduction"
        copy = ("完璧な商品を購入するための専門家のアドバイスを探しているのでしょう。"
                "8799 以上の顧客レビューを調査し、約17 のモデルをテストした。"
                "全然意味はないですよね？")
        self.assertIn(cue, lexical_template_findings(copy))
        self.assertNotIn(cue, lexical_template_findings(copy.replace("顧客レビュー", "口コミ")))

    def test_ebook_affiliate_title_slots_require_the_generated_route(self):
        cue = "ebook-affiliate-title-and-author-slots"
        text = ("BookLiveの作品を無料で読む 電子書籍ブックライブの人気タイトルです。"
                "電子書籍BookLiveの無料試し読みを紹介します。")
        self.assertIn(cue, page_findings(text, "https://example.org/catalog3/catalog3_2/main101.html"))
        self.assertIn(cue, page_findings(text, "https://example.org/store3/store3_1029/e-bookhikaku96.html"))
        self.assertIn(cue, page_findings(text, "https://example.org/ebook_store3/ebook_store3_1/prtimes4.html"))
        self.assertNotIn(cue, page_findings(text, "https://example.org/catalog3/catalog4_2/main101.html"))
        self.assertNotIn(cue, page_findings(text, "https://example.org/books/main101.html"))
        late_offer = text.replace("無料", "") + "ご利用案内です。" * 85 + "無料試し読み。"
        self.assertIn(cue, page_findings(late_offer, "https://example.org/catalog3/catalog3_2/main101.html"))

    def test_dated_snippet_index_requires_rating_route_and_mirrored_host(self):
        cue = "dated-snippet-index-with-fake-rating"
        host = "project.example.org"
        text = f"Rated 4/5 based on 527 customer reviews\n検索で取得した断片を並べます。\n© {host} | SiteMap | RSS"
        url = f"https://{host}/menus/page-255-2019-04-19.html"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, f"https://{host}/menus/page-255.html"))
        self.assertNotIn(cue, page_findings(text.replace(host, "other.example.org"), url))

    def test_timestamp_retail_snippet_stitch_needs_route_and_repeated_joins(self):
        cue = "retail-snippet-stitch-with-long-timestamp-slug"
        text = "旅行について. 銀行の案内. 生命保険の見直し. 電子機器の販売. 春の着こなし. 天気の話"
        url = "https://example.net/wp-admin/example/2015021114280308012.html"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace(". ", "。"), url))
        self.assertNotIn(cue, page_findings(text, url.replace("2015", "2024")))

    def test_numbered_fashion_catalogue_requires_stock_copy(self):
        cue = "fashion-affiliate-catalogue-template"
        text = "商品の情報を検索！ 通販でスナイデルの服を選ぶ。通販ならリズリサも豊富。通販でお選びください。"
        url = "https://example.net/fashion/fashion_26/fashion_26_trend351.html"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, url.replace("fashion_26_trend", "fashion_25_trend")))
        self.assertNotIn(cue, page_findings(text.replace("リズリサ", "別の商品"), url))

    def test_spun_loan_machine_requires_corresponding_rewritten_clauses(self):
        cue = "synonym-spun-loan-machine-paragraph"
        url = "https://example.net/愛知県/名古屋市/"
        text = ("有人ではない約束をするマシンを使用して舗受け付けに行くことなく、申込で頂くという方式です。"
                "専用の機械に個人的な情報を入力して誰にも接見せずに申し込みましょう。"
                "借金をズルズルと利用してキャッシングを借り続けていると困ったことになります。")
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("誰にも接見せずに", "窓口で"), url))
        self.assertNotIn(cue, page_findings(text.replace("ズルズル", "計画的に"), url))

    def test_keyword_collage_uses_repeated_double_divider_heading_frames(self):
        cue = "stitched-keyword-landing-with-repeated-heading-frames"
        url = "https://example.net/brand_appraisal.html"
        divider = "\n-\n-\n"
        filler = "商品の案内とは無関係な言葉を並べています。" * 100
        heading = "ブランド 査定 相場"
        text = heading + divider + filler + "\n知らないと損する！？" + heading + divider + heading * 3
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace(divider, "\n"), url))
        self.assertNotIn(cue, page_findings(text, "https://example.net/articles/about.html"))
        alternate = (heading + divider + filler + "\n気になる" + heading + "について" + divider
                     + "別の原稿\n知らないと損する！？別の商品" + divider + filler
                     + "\n今から始める別の商品" + divider + "最後の原稿")
        self.assertIn(cue, page_findings(alternate, url))
        self.assertNotIn(cue, page_findings(alternate.replace("今から始める別の商品", "今から始める他の話題"), url))
        short = (heading + divider + filler + "\n気になる" + heading + "について" + divider
                 + "\n知らないと損する！？ブランド" + divider + "ブランド" * 6 + filler)
        self.assertIn(cue, page_findings(short, "https://example.net/categories2/brand_appraisal.html"))
        self.assertNotIn(cue, page_findings(short, "https://example.net/categories/brand_appraisal.html"))

    def test_placeholder_offer_accepts_middle_dot_variant(self):
        cue = "retail-rewrite-with-name-placeholder"
        url = "https://example.org/catalog/item"
        copy = "この商品の情報を検索！\n" + "激安！セールス・価格はコチラ！\n%%%name%%%を探す。\n" * 2
        self.assertIn(cue, page_findings(copy, url))
        self.assertNotIn(cue, page_findings(copy.replace("%%%name%%%", "商品"), url))

    def test_beef_offer_needs_unrelated_fashion_terms(self):
        cue = "beef-donation-offer-with-unrelated-fashion-copy"
        url = "https://example.org/archives/1000"
        beef = "【ふるさと納税】国産牛すきやき用モモの楽天ショッピングはこちら！\n"
        middle = "煮込むと柔らかくなります。" * 42
        fashion = "グレイルやスナイデル、リズリサのコーディネートを楽しみましょう。"
        self.assertIn(cue, page_findings(beef + middle + fashion, url))
        self.assertNotIn(cue, page_findings(beef + middle, url))
        self.assertNotIn(cue, page_findings(middle + fashion, url))

    def test_casino_snippet_stitch_needs_route_and_repeated_ascii_joins(self):
        cue = "casino-keywords-with-comma-joined-snippets"
        url = "https://example.org/カジノのボーナス/"
        snippets = "カジノ無料ゲーム。先にファイルを読み込みます, 次は昨日の野球の試合です。\n" * 42
        self.assertIn(cue, page_findings(snippets, url))
        self.assertNotIn(cue, page_findings(snippets.replace(",", "、"), url))
        self.assertNotIn(cue, page_findings(snippets, "https://example.org/article/"))

    def test_truncated_story_montage_preserves_pages_with_a_complete_lead(self):
        url = "https://example.com/content/159370/"
        fragment = "電車に乗って、しばらく経つと丘の向こうに大きな川が見えました。" * 8 + "川を渡ると…"
        snippets = "\n".join(f"2017/01/{day:02d} 14:25\n{fragment}" for day in range(1, 10))
        cue = "numbered-story-page-made-entirely-of-fixed-length-truncated-excerpts"
        self.assertIn(cue, page_findings(snippets, url))
        complete_lead = "2016/12/27 12:00\n" + "前の日は予定より早く職場を出ることができました。" * 35
        self.assertNotIn(cue, page_findings(f"{complete_lead}\n{snippets}", url))
        self.assertNotIn(cue, page_findings(f"記事一覧\n{snippets}", url))

    def test_corrupted_forum_metadata_requires_repeated_distorted_timestamp_rows(self):
        url = "https://example.com/text/20170901001030.html"
        lines = []
        for number in range(1, 13):
            lines.extend([f"{number} ：名無しさん：2017/09/01(金) 11:30:26 ID:123abc",
                          "昔読んだ本について思い出して書いたところ、分からないところをほかの方が教えてくれました。"
                          "その本を借りた書店に久しぶりに訪れてみたいです。"])
        regular = "\n".join(lines)
        distorted = regular.replace("(金)", "(金影)", 1).replace("2 ：名無しさん：2017", "2 ：な舟なしさん：投雲稿日：2017", 1)
        cue = "forum-montage-with-machine-inserted-characters-in-timestamps-and-handles"
        self.assertIn(cue, page_findings(distorted, url))
        self.assertNotIn(cue, page_findings(regular, url))
        self.assertNotIn(cue, page_findings(regular.replace("(金)", "(金影)", 1), url))

    def test_hatena_ranking_montage_requires_inline_review_and_timed_entry(self):
        url = "https://sample.hatenablog.com/entry/2017/04/03/172511"
        header = "早速ご紹介！2017年04月03日 ランキング上位商品↑\n"
        credit = "詳しくはこちら b y 楽 天"
        reviews = ("「よい品に出会えた」と母が申しました。父への贈り物にしたので感想はまだ聞いていません。"
                   "サイズは長年使っているものより小さめです。夫はこの品が使いやすいと言いました。"
                   "手になじんでいいですね。翌日すぐに届いたことに驚きました。") * 3
        cue = "hatena-ranking-page-with-fused-review-montage"
        self.assertIn(cue, page_findings(header + credit + reviews, url))
        self.assertIn(cue, page_findings(header + credit + "2週間後に届きました。" + reviews, url))
        self.assertIn(cue, page_findings(header + credit + "。。" + reviews, url))
        self.assertNotIn(cue, page_findings(header + credit + "2\n購入者の感想\n" + reviews, url))
        self.assertNotIn(cue, page_findings(header + credit + "\n購入者の感想\n" + reviews, url))
        self.assertNotIn(cue, page_findings(header + credit + reviews, "https://sample.net/entry/2017/04/03/172511"))
        stale_notice = "この広告は、90日以上更新していないブログに表示しています。\n"
        prior_review = ("届くのが遅かったため大きめの箱に入ったまま置いておいたことを忘れていました。"
                        "取り出すのが難しいです。近くにある標準サイズとは少し違いますかね。\n")
        self.assertIn(cue, page_findings(stale_notice + prior_review * 2 + header + credit + reviews, url))
        self.assertNotIn(cue, page_findings(prior_review * 2 + header + credit + reviews, url))

    def test_hatena_flattened_ranking_requires_copied_review_on_both_sides(self):
        url = "https://sample.hatenablog.com/entry/2017/03/03/110743"
        cue = "hatena-ranking-page-with-fused-review-montage"
        opening = ("2017-03-03 前に買ったカードと同じ物が届いたので安心しました。"
                   "かなり前から見つからなかったので、近くの店より安く買えてよかったと思いました。"
                   "カードを開封して、中の説明書もきちんと確認しました。")
        ranking = " 今日のおすすめ 2017年03月03日 ランキング上位商品↑古いカメラの商品名"
        credit = "詳しくはこちら b y 楽 天"
        tail = ("１度試しに使ってみましたが、長年使っている物よりたくさん写真が撮れたので良かったです。"
                "昔のカメラにもそのまま入ったので、旅行にも安心して持っていけそうです。")
        body = opening + ranking + credit + tail
        self.assertIn(cue, page_findings(body, url))
        self.assertNotIn(cue, page_findings(body.replace("楽 天", "楽 天\n"), url))
        self.assertNotIn(cue, page_findings(body, url.replace("/03/03/", "/03/04/")))

    def test_short_affiliate_ranking_card_matches_fused_credit_without_labelled_review(self):
        url = "https://example.com/entry/2018/02/17/230304"
        heading = "イマが買い時♪2018年02月17日 ランキング上位商品↑\n"
        card = "持ち運びできる裁縫セット 針・糸・糸切りばさみ一式 ケースの色は赤と青から選べます。\n"
        review = ("服のボタンがとれて困っていたところ素早く届きました。糸の色が多いのでワイシャツの補修にも便利でした。"
                  "小さいので予備のボタンと一緒に保管しておくと使いやすいです。近くの知り合いにも勧めました。"
                  "しっかりした箱に入っているので、このまま棚にしまっておけます。")
        credit = "詳しくはこちら b y 楽 天"
        cue = "short-affiliate-ranking-card-with-fused-shopping-reviews"
        self.assertIn(cue, page_findings(heading + card + credit + review, url))
        self.assertNotIn(cue, page_findings(heading + card + credit + "\n購入者の感想\n" + review, url))
        self.assertNotIn(cue, page_findings(card + credit + review, url))
        clipped = "。安価ですが細工が丁寧で満足しています。またお願いしたいと思います。\n"
        detached = "\nまた利用したいと思います。" + review
        self.assertIn(cue, page_findings(clipped + heading + card + credit + detached, url))
        self.assertNotIn(cue, page_findings(clipped[1:] + heading + card + credit + detached, url))

    def test_dated_hatena_appraisal_requires_both_terms(self):
        cue = "dated-hatena-post-with-car-appraisal-and-dealer-name"
        path = "/entry/2017/06/28/111034"
        url = "https://example.hatenablog.com" + path
        for dealer in ("ガリバー", "ラビット"):
            self.assertIn(cue, page_findings(f"査定を依頼しました。\n{dealer}の話です。", url))
        for text in ("査定を依頼しました。", "ガリバーとラビットの話です。"):
            self.assertNotIn(cue, page_findings(text, url))
        for other_url in ("https://example.com" + path,
                          "https://example.hatenablog.com/entry/appraisal"):
            self.assertNotIn(cue, page_findings("ラビットで査定を依頼しました。", other_url))

    def test_car_appraisal_montage_needs_foreign_fragments_and_a_broken_join(self):
        url = "https://example.com/entry/2017/06/28/111034"
        appraisal = (
            "プリウスを売却する際の買い替えと下取りについて。査定や査定額、事前査定に必要な書類を説明します。"
            "査定では、車検証の情報や走行距離を伝えます。担当者とやり取りした記録を残すことも可能です。"
        )
        inserted = "引越し業者にまとめて見積もり依頼、ラビットのDVD。も含めたサービスです。"
        ending = ("手続きに不明な点があれば、契約前に担当者に確認しましょう。"
                  "見積書に記載されている有効期間や手数料を読み、同じ条件で複数の店舗から提示された金額を比較します。支払方法や引き渡しの時期も店頭で確認しておきます。")
        cue = "car-buyback-copy-with-unrelated-service-and-product-snippets"
        self.assertIn(cue, page_findings(appraisal + inserted + ending, url))
        self.assertNotIn(cue, page_findings(appraisal + inserted.replace("。も含め", "を含め") + ending, url))
        self.assertNotIn(cue, page_findings(appraisal + inserted.replace("DVD", "買取") + ending, url))

    def test_unlabeled_vendor_archive_requires_distinct_pitches_and_date(self):
        url = "https://example.com/sales/?m=20220119"
        housing = ("複数の住宅会社に家づくり計画書を依頼することができます。"
                   "住宅展示場に足を運ばなくても、ネットで間取りや予算を相談できます。"
                   "気になる会社には、検討している土地の広さや希望する引き渡し日を伝えておきましょう。")
        energy = ("毎月の電気代の一部を寄付に充てられます。再生可能エネルギーのプランもご用意しています。"
                  "応援したい団体を選ぶと、その団体の活動についてお知らせが届きます。"
                  "引っ越しの予定がある場合は、お早めに新住所でのご契約についてお問い合わせください。")
        gaming = ("ポーカーやスロットで貯めた仮想通貨を景品と交換できます。お試し無料会員登録はこちら。"
                  "メールアドレス入力欄に入力すると、ご案内と利用規約が届きます。"
                  "ゲームやイベントの日程は、ログイン後に一覧で確認できます。会員登録が完了した方は、受付番号を控えてください。景品の発送時期については、担当部署からご連絡します。")
        body = "\n".join([housing, energy, gaming])
        cue = "dated-archive-joins-independent-housing-energy-and-gaming-pitches"
        self.assertIn(cue, page_findings(body, url))
        self.assertNotIn(cue, page_findings(body, "https://example.com/sales/"))
        self.assertNotIn(cue, page_findings("各店舗からのお知らせ: 1月19日\n" + body, url))
        self.assertNotIn(cue, page_findings(body.replace("仮想通貨", "ポイント"), url))

    def test_affiliate_endorsement_requires_both_stock_review_language_and_promotional_slot(self):
        url = "https://example.com/archives/889"
        headline = "通信講座【上級コース】 における方法の感想で押さえておきたい点♪\n"
        body = ("調べるのは想像以上に大変でした。\n何故認められているのかとても気になりました。\n"
                "総評としてストレートな評価として言わせてもらうと、前に作った講座を思い出すぐらいです。\n"
                "色々な体験談を読みましたが、興味を持った方にとっては手に取る機会が増えたように思います。"
                "結果を楽しみにしている人が多いのも納得できました。")
        pitch = "\n【大事】 期間限定、特別価格で提供中です"
        cue = "slot-filled-affiliate-endorsement-with-rotating-urgency-line"
        self.assertIn(cue, page_findings(headline + body + pitch, url))
        self.assertNotIn(cue, page_findings(headline + body, url))
        self.assertNotIn(cue, page_findings(headline + body + "\n検証条件：課題は三問。" + pitch, url))

    def test_keyword_landing_splice_preserves_articles_with_sources(self):
        url = "https://example.com/keyword/演劇"
        header = "はてなキーワード: 演劇とは\n"
        segments = ("観客の方まで演者の声が聞こえるように小ホールで綿密に打ち合わせをしました。" * 5 + "\n"
                    "大きいけれど、\n少し遠かったが、\n"
                    ">演劇の練習について\nyamadaです。\n"
                    + "作品の背景に関しては書籍も一緒に調べたうえでその時代の習慣を説明します。" * 5 + "\n"
                    + "町の会合で会費の使い方について説明すると大勢の方が資料を取りにきました。" * 5)
        cue = "keyword-landing-splicing-unattributed-posts-and-mid-sentence-replies"
        self.assertIn(cue, page_findings(header + segments, url))
        self.assertNotIn(cue, page_findings(header + "出典：演劇関係の投稿集\n" + segments, url))
        self.assertNotIn(cue, page_findings(header + segments, "https://example.com/articles/theatre"))

    def test_recycled_review_frames_require_repeated_product_name(self):
        url = "https://example.net/archives/889"
        headline = "通信講座【上級コース】 に関する感想で押さえておきたい点♪\n"
        body = ("先週から知名度も上がってきました。\n"
                "使った人の評価は良いものばかりです。\n"
                "人気の秘密はプロならではの方法です。調べるのは想像以上に大変でした。\n"
                "以前同じ方法を試した方の話を集めるだけでも、思っていた以上に時間がかかりました。\n"
                "全体的な感想を書くなら、通信講座【上級コース】 は価格以上の価値があると思います。")
        cue = "slot-filled-affiliate-endorsement-with-recycled-review-frames"
        self.assertIn(cue, page_findings(headline + body, url))
        self.assertNotIn(cue, page_findings(headline + body.replace("通信講座【上級コース】", "この講座"), url))

    def test_assembled_article_repeats_the_spaced_search_query(self):
        url = "https://example.net/architectural-materials"
        topic = "鉄筋 重量 計算"
        intro = f"記事のトピックは{topic}を中心に展開します。\n{topic}について学んでいる場合は、この動画を参照できます。"
        outro = f"画像は{topic}の内容に関連しています。"
        cue = "assembled-article-with-repeated-search-query-introduction"
        self.assertIn(cue, page_findings(intro + "\n" + outro, url))
        self.assertNotIn(cue, page_findings(intro, url))
        self.assertNotIn(cue, page_findings((intro + "\n" + outro).replace(topic, "鉄筋の重量の計算"), url))

    def test_debt_relief_rewrite_requires_redundant_opening_and_solicitation(self):
        url = "https://example.net/consultation"
        first = "銀行で審査され発行されたクレジットカードも任意整理の判定対象になり審査基準になりカード会社に任意整理の通知を出します。"
        later = "不明な点は弁護士にご相談ください。重視すべきは現在までに何件の債務整理を行ったかです。"
        cue = "rewritten-debt-relief-with-repeated-card-review-and-solicitation"
        self.assertIn(cue, page_findings(first + later, url))
        self.assertNotIn(cue, page_findings(first, url))
        self.assertNotIn(cue, page_findings("任意整理でのカードの扱いをご説明します。" + later, url))

    def test_repeated_marketplace_offer_requires_two_offers_and_arrow_marker(self):
        url = "https://example.net/archives/4321"
        offer = "激安！セールス価格はコチラ！"
        opening = "裁縫セットの楽天ショッピングはコチラ☆\n" + offer
        cue = "assembled-catalogue-with-duplicated-marketplace-offer"
        self.assertIn(cue, page_findings(opening + "\n▼▼▼\n新学期用品です。\n" + offer, url))
        self.assertIn(cue, page_findings(opening.replace("はコチラ", "はこちら", 1) + "\n▼▼▼\n" + offer, url))
        self.assertIn(cue, page_findings("裁縫セットの情報を検索！\n" + offer + "\n▼▼▼\n" + offer, url))
        self.assertNotIn(cue, page_findings(opening + "\n新学期用品です。\n" + offer, url))
        self.assertNotIn(cue, page_findings(opening + "\n▼▼▼\n新学期用品です。", url))

    def test_anonymous_keyword_landing_keeps_attributed_and_actual_keyword_entries(self):
        url = "https://anond.hatelabo.jp/keyword/演劇"
        header = "はてなキーワード: 演劇とは\n"
        snippets = "\n".join([
            "今年の新しい教室では、砂を使った工作を試せることになりました。",
            "素材から選んで授業前に買いそろえる必要がありました。",
            "お店が近くにあったので、夏休みのうちに用意できました。",
            "同じ道を歩いたとき、友人の車が雪で動かなくなっていました。",
            "今日は市場へ出かけたところで別の友人と偶然会いました。",
            "無事に連絡を取ることができ、古い電話番号を消すことにしました。",
            "大きくなったような気がしますが、実際には計っていません。",
            "来年になってからもう一度測定できるので、楽しみにしています。",
            "街で何を探しているのかという話を二人ずつ組んで聞きました。",
            "古い歌詞に出てくる言葉というのは日常では意外に使われませんね。",
            "雨が降ると靴を履き替える必要があって遠回りすることがあります。",
            "途中の公園から戻ったときには道路はすっかり乾いていました。",
            "会議の席で聞かれたけれど、急に思い出せなかったんです。",
            "勧められた名前を二つ覚えて帰ってから調べることにしました。",
            "高校の近くに新しく作られた花壇のことを以前先生から聞いた気がします。",
            "先日そこを通ったら昔と違って小さな図書室までできていました。",
            "運動場の角にバスケットゴールも追加されていて、放課後には子供が大勢並んで練習していました。",
            "駅前のパン屋に頼んでいた食パンを受け取ったら、バスが出発するまでしばらく店内で待ちました。",
        ])
        cue = "keyword-landing-with-detached-search-excerpts-missing-the-keyword"
        self.assertIn(cue, page_findings(header + snippets, url))
        self.assertNotIn(cue, page_findings(header + snippets + "\nPermalink | 記事への反応(0) | 16:52", url))
        self.assertNotIn(cue, page_findings(header + "演劇の練習記録。\n" + snippets, url))
        self.assertNotIn(cue, page_findings(snippets, url))

    def test_stitched_catalogue_requires_corruption_in_recommendations_and_body(self):
        url = "https://example.com/fiction/details/012"
        widget = "★ もっと短編集の新作を見る ★"
        cards = (widget + "タイトル:近所の森を散策する物語でした。途中まで読んだ結末は...★ まだ読んでいない方は登録 ★"
                 "こんな短編集も人気ですネットの話 つぶやき夜の森と海の日記[DL版]\n" + widget)
        repeated = "舞台は森に囲まれた小さな村を訪れていく田舎町です。"
        tail = "\n".join([repeated, "赤い装丁に銀色の題字が付いています。", repeated,
                          "季節ごとに章が変わります。", "夜中は雨で月が見えませんでした。", "紙でも発売しています。"])
        intro = ("新しい文庫シリーズの作品を紹介します。今回の巻は絵が美しいです。"
                 "最初の巻では森で道に迷った主人公が海を目指します。続刊では山村へ向かい、"
                 "以前に訪れた街をもう一度通ります。旅の途中で知り合った写真家と再会できるでしょうか。"
                 "本の表紙と同じ青色のイラストを巻頭に収録しています。"
                 "各巻の巻末には旅先で出会った動物の種類を写真と一緒にまとめてあります。中古書店でも取扱中です。")
        text = intro + "\n" + cards + "\n" + tail
        cue = "catalogue-stitched-from-recurring-widgets-and-detached-garbled-copy"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("...★", "。★"), url))
        self.assertNotIn(cue, page_findings(text.replace(tail, "詳しくは奥付をご覧ください。"), url))

    def test_standalone_affiliate_embed_requires_plugin_and_boilerplate(self):
        url = "https://example.com/amazon-auto-links/embed/?embed=amazon-auto-links&uri=product"
        details = ("紙箱入りの画材セットです。長期保存ができるよう蓋をしっかり閉めてください。" * 5)
        text = ("水彩絵の具セット\n¥670\n" + details + "\n商品価格と取扱状況は変動する場合があります。"
                "\nWordPress への埋め込み\nHTML での埋め込み")
        cue = "standalone-automatically-generated-affiliate-catalogue-embed"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, "https://example.com/reviews/watercolors/"))
        self.assertNotIn(cue, page_findings(details * 2, url))

    def test_earnings_splice_requires_pitch_and_short_sentences(self):
        url = "https://example.com/cate_a4lwo1/cont_v5u87y/"
        pitch = ("副業に使えるスマホメール。メール好きの人向けです。"
                 "毎月20万以上稼ぎたい人向けの求人情報です。毎月30万以上稼ぎたい方はこちら。"
                 "男性会員とのメールです。スマートフォンを使用してお仕事をしていただけます。")
        padding = "\n".join(["これから海に行きます。", "電車がなくなりました。", "明日から休みです。",
                             "荷物を預かりました。", "空がすっかり晴れました。", "写真を撮影しました。",
                             "近所の犬が吠えています。", "階段を登ってみました。"])
        cue = "earnings-template-with-unrelated-short-sentence-padding"
        self.assertIn(cue, page_findings(pitch + "\n" + padding, url))
        self.assertNotIn(cue, page_findings(pitch * 3, url))
        self.assertNotIn(cue, page_findings(padding * 2, url))

    def test_cached_headlines_require_mechanical_teaser_repetitions(self):
        url = "https://example.com/cache_text/13102202/0037.html"
        title = "映画を観てきた感想を話すスレ"
        headlines = "\n".join([
            "【天気予報】明日の関東地方は夕方から雨が強くなります",
            "古いゲームを整理していたら意外なアイテムが出てきたwww",
            "【読者投稿】新しい自転車で近所の大きな公園を回った話",
            "音楽室にある古いピアノはなんでまだ調律されてるの！？",
            "【予告】来月から駅前の通りにあった図書館を移転します",
            "北の山に登った写真を三枚ずつ選んで今年のアルバムに入れた",
            "【楽器】ドラムセットを手放す前にバンドの仲間で最後の合奏",
            "家庭菜園で育てたトマトを近所に配ったときのエピソード",
            "おじさんにもらった工具で古い机の脚についた金具を外した",
            "坂道ばかりの町で陸上大会の練習をしたときの思い出を語る",
        ])
        text = f"{title}back\n{title}{title}\n{headlines}\nback"
        cue = "cached-headline-stream-with-mechanically-repeated-lead"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, "https://example.com/blog/38.html"))
        self.assertNotIn(cue, page_findings(f"{title}\n{headlines}\n", url))

    def test_storefront_and_unrelated_news_archive_require_both_components(self):
        url = "https://example.com/index.php?shop=foo&item=23"
        product = ("製品名：レインコート\n製品の材質：ポリエステル\n製品の色：赤、青\n"
                   "製品重量：800g\n商品サイズ：120cm\n商品コード B00Y8NRW33")
        archive = "\n新聞社について\n\n記事データベース\nこの一年の地域の出来事を支局の写真で振り返ります。"
        cue = "product-specifications-spliced-into-newspaper-archive"
        self.assertIn(cue, page_findings(product + archive, url))
        self.assertNotIn(cue, page_findings(product, url))
        self.assertNotIn(cue, page_findings("今年の新聞社の活動をご報告します。" + archive, url))

    def test_spaced_heading_and_clausal_splices_both_required(self):
        url = "https://example.com/hozon-21/"
        header = "お餅 保存 期間 2 日\n"
        body = (
            "密閉して冷蔵しておくことの方が大切です。"
            "密閉して冷蔵しておくことの方に、陳列された質問には答えておきます。"
            "安全第一を考えて、お餅の向きですが火を入れた方がいいです。"
        )
        cue = "spaced-search-query-with-repeated-clause-and-incompatible-joins"
        self.assertIn(cue, page_findings(header + body, url))
        self.assertNotIn(cue, page_findings("餅の保存に関する注意\n" + body, url))
        self.assertNotIn(cue, page_findings(
            header + "冷蔵庫の温度を確認してください。手をきれいに洗いましょう。", url))

    def test_hardware_keyword_stuffing_requires_interjected_marketing(self):
        url = "https://example.com/archives/45.html"
        discuss = (
            "ゲーミングノートPCを買った。ゲーミングPCを購入したい。"
            "ゲーミングノートPCが欲しい。ゲーミングPCが足りない。"
            "ゲーミングPCを買うことを決意した。ゲーミングノートPCは運べる。"
            "ゲーミングPCなら動く。ゲーミングノートPCの価格が気になる。"
        )
        cue = "hardware-query-stuffing-with-interleaved-unrelated-marketing"
        insert = "資生堂の洗顔を紹介します。毛穴すっきり洗顔ポンプ。"
        self.assertIn(cue, page_findings(discuss + insert + discuss, url))
        self.assertNotIn(cue, page_findings(discuss + discuss, url))
        self.assertNotIn(cue, page_findings(insert, url))


    def test_storefront_model_card_inside_copied_prose_requires_all_evidence(self):
        url = "https://example.net/45c1234ab98e4ff04d8d/"
        article = "庭を季節に合わせて整える方法を紹介します。草花の伸び方も日当たりで変わってきます。"
        article = (article + "\n") * 10
        title = "【ふるさと納税】北国の木工職人が組み上げた天然木の書棚をご自宅までお届けします。"
        card = "\n".join((
            title, f"【楽天最安値】 {title} --- example.net",
            "model:GX04HI52", title, "当店通常価格14000.0000円 (税込)",
        ))
        cue = "repeated-product-card-with-decimal-price-inside-copied-prose"
        text = article + card + "\n" + "また次の季節まで庭を育てていきます。" * 8
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("14000.0000円", "14000円"), url))
        self.assertNotIn(cue, page_findings(text.replace("example.net", "other.net"), url))
        self.assertNotIn(cue, page_findings(card, url))

    def test_auction_specs_and_unlabelled_clips_require_both_sources(self):
        url = "https://example.com/auc-aoki/1308tkbv2400502935.htm"
        specs = (
            "仕様：\n色温度：3000K\nパワー：150W\n寸法：330mm\n"
            "明るさ（LUX）：0.5米/5000\n電源：AC\nパッケージリスト：\n拡散フィルター\n"
        )
        clips = (
            "下北沢にはおしゃれなカフェがあります。今回は人気店をランキング形式でご紹介します。\n"
            "軽くて扱いやすいバイクです。中古車相場や中古車購入時に注意したい点を別の記事で...\n"
            "昔のスポーツバイクが進化して高回転まで軽く吹け上がるエンジンの魅力をこのページで..."
        )
        cue = "machine-auction-specs-followed-by-unlabelled-editorial-snippets"
        self.assertIn(cue, page_findings(specs + clips, url))
        self.assertNotIn(cue, page_findings(specs, url))
        self.assertNotIn(cue, page_findings(specs.replace("0.5米", "0.5m") + clips, url))


    def test_unedited_news_localization_requires_evidence_beyond_awkward_japanese(self):
        url = "https://example.net/移籍市場で十二月の試合を振り返る記事/"
        text = (
            "期待を集める選手は今季18回の賃貸に出場しました。"
            "控えの選手にも手にゲームがあり、仕事ができるでしょう。"
            "後半に目標を得たが、ビルドアップには長い時間が必要でした。"
            "•••• [insert pun about the coach here]。 ••••"
        )
        cue = "unedited-localization-with-unexpanded-English-joke-and-broken-sports-senses"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("[insert pun about the coach here]", ""), url))
        self.assertNotIn(cue, page_findings(
            "本日の対戦結果です。 •••• [insert pun here] ••••", url))

    def test_short_feed_with_three_scraped_source_credits(self):
        url = "https://example.net/feed/123456789/"
        credits = "【ゲーム】これは面白い攻略です。\n手芸ちゃんねる\n水族館の速報"
        pieces = (
            "昨日は織り機の調整に時間がかかった\n眠いから帰りたいね\n"
            "今月の新色を確認した？\nあっちのグループはどうだった？\n"
            "え、それで完成なのか!\n駅前の川にカワセミが来たことがある..."
        )
        text = credits + "\n" + "\n".join([pieces] * 5)
        cue = "numeric-feed-with-detached-headlines-and-no-article"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, "https://example.net/posts/123456789/"))
        self.assertNotIn(cue, page_findings(text.splitlines()[0], url))


    def test_station_ad_requires_repeated_location_slots_and_separate_station_data(self):
        url = "https://example.com/shops/53.html"
        title = "最短で融資枠を確認して申し込む場所@青葉駅近辺の"
        text = (
            f"{title}の情報を検索！\n{title}以外にもいろいろあります。\n"
            f"{title}の情報はたくさん。"
            "旭川駅周辺、八王子駅周辺、臨海駅付近で融資やキャッシング、すぐに借入。\n"
            "駅名 青葉駅\n路線名 青葉線\n運営会社名 青葉鉄道株式会社\n"
            "緯度/経度35.12345/139.11717\n地図「即日キャッシング」と検索するといろいろあります。"
        )
        cue = "station-record-inserted-into-repeated-loan-search-pitch"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("のの情報を検索", "の情報を検索"), url))
        self.assertNotIn(cue, page_findings(text.split("駅名 ",1)[0], url))

    def test_station_lookup_in_unrelated_repeated_recruitment_query(self):
        title = "青葉駅周辺菓子工場の臨時募集情報"
        text = (
            f"{title}\n-\nご訪問有難うございます！\n"
            f"{title}の情報と清掃の情報もたくさんあります！"
            f"短期の工事募集など検索すれば、いろいろ出てきます。"
            f"{title}以外も検索してみよう。\n"
            "|駅名||青葉駅|\n|路線名||青葉線|\n|運営会社名||青葉鉄道|\n"
            "|緯度/経度||35.123/138.456|\n検索者が何をしたいのかがわかります。\n"
            "*この記事は関係ありません。"
        )
        cue = "station-record-and-interchangeable-search-keywords"
        self.assertIn(cue, page_findings(text, "https://example.org/aoba-post.html"))
        with_search_heading = text.replace(f"{title}\n", f"{title}の情報を検索！\n", 1)
        self.assertIn(cue, page_findings(with_search_heading, "https://example.org/aoba-post.html"))
        self.assertNotIn(cue, page_findings(text.replace("*この記事は関係ありません。", ""), ""))

    def test_mixed_unlabelled_keyword_snippets(self):
        entry = "本日の手芸展で作家を取材しました。作品を気に入る人も多いそうです。" * 10
        text = (entry + "...more " + entry + "... »続きを読む ") * 2
        url = "https://example.org/pk/手芸"
        cue = "keyword-page-with-unlabelled-clipped-source-paragraphs"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings("「手芸」の検索結果\n" + text, url))
        self.assertNotIn(cue, page_findings(text, "https://example.org/posts/手芸"))

    def test_bilingual_catalogue_requires_a_power_conflict(self):
        text = (
            "电动液压泵\n动 力：220VAC 450W\n工作压力：700kg/cm²\n"
            "储 油 量：3L\n吐出油量：2.5L/min\n重 量：17kg\n"
            "単相100V電源対応なので現場を選びません。"
        )
        cue = "bilingual-catalogue-with-incompatible-power-specs"
        self.assertIn(cue, page_findings(text, "https://example.org/pump.html"))
        self.assertNotIn(cue, page_findings(text.replace("100V", "220V"), ""))
        self.assertNotIn(cue, page_findings(text + "電圧は選択可能です。", ""))

    def test_ebook_download_template_requires_corrupted_metadata_and_copy(self):
        url = "https://example.org/712064-id81236"
        text = (
            "古い街の風景\nブラウザからPDF、TXT、FB2形式の冊の本をダウンロードしてください。\n"
            "情報\n- ファイル名\n- 古い街の風景.pdf\n- ISBN\n- 2040223649263\n関連書籍"
        )
        cue = "ebook-download-template-with-unrelated-host-and-invalid-metadata"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("2040223649263", "9784101010133"), url))

    def test_machine_localized_news_requires_a_repeated_broken_url(self):
        text = (
            "海外の鉄道に関する記事です。\n設備の品質に関する問題を最小限に抑える。"
            "商業的対応は間もなく行われます。\n"
            + "http://www." * 7
            + "新たな情報が判明しました。"
        )
        cue = "machine-localization-with-looped-source-link-in-prose"
        self.assertIn(cue, page_findings(text, "https://example.org/post/5"))
        self.assertNotIn(cue, page_findings("URLの例\n" + text, ""))
        self.assertNotIn(cue, page_findings(text.replace("http://www." * 7, "https://example.net"), ""))

    def test_mixed_short_shop_post_needs_multiple_incompatible_product_types(self):
        url = "https://shop-blog.example/entry/2017/03/29/025534"
        text = (
            "お支払方法の詳細はコチラから。\nサイズ・素材をご覧ください。\n"
            "また、\n!!\n綿、\n※付属品は仕様\n"
            "スポーツウォッチ用の交換金具がそろっています。\n"
            "新作の麻のシャツの袖丈を知りたい方はご連絡ください。\n"
            "旅行先でも楽しめる、サイズはポーカーサイズです。\n"
            "お使いのブラウザはインラインフレームに未対応のようです。\n"
            "今週末はさわやかな青に仕上げた銀細工のペンダントです。\n"
            "この機会に味わってみてください。価格は配送料込みです。お届け先は注文後に指定してください。"
            "本日ご注文いただければ、翌々日に到着いたします。"
        )
        cue = "blog-post-stitches-unrelated-shop-lines-and-dangling-fragments"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings("今週の新商品\n" + text, url))

    def test_video_mirror_detects_an_inserted_same_site_promotion(self):
        url = "https://mirror.example/most/a-different-video/abcdefghijk"
        text = "\n".join(
            ["これぞ良い動画です！"] * 40
            + ["1:26 予想外です", "2:28 好きな場面です", "0:39 また見ます",
               "Lol - reminds me of this video (*trust me*) mirror.example/most/bideo/abcdefghijklmnop"]
        )
        cue = "video-comment-mirror-with-injected-cross-video-promotion"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("mirror.example", "another.example"), url))

    def test_repeated_headlines_must_interrupt_the_thread(self):
        url = "https://example.org/archives/48230.html"
        first = "- 水族館が再開\n- 朝刊の小特集\n- 最近の発表会\n- 公園の掲示板\n- 地元の新しい花屋\n"
        last = first.replace("地元の新しい花屋", "今月のおすすめの本")
        replies = "\n".join(f">>{i} それは自分もそう思います。" for i in range(2, 11)) + "\n"
        cue = "scraped-thread-interrupted-by-duplicated-headline-groups"
        self.assertIn(cue, page_findings(first + replies + last, url))
        self.assertNotIn(cue, page_findings(replies + first + last, url))
        self.assertNotIn(cue, page_findings(first + replies + "関連記事\n" + last, url))

    def test_trading_snippet_montage_requires_glued_search_frequencies(self):
        snippets = ("検索結果から一部抜粋します....(続きを読む)\n" * 5
                    + "初心者でも着実に稼げるシステムトレード。\n")
        counts = "1580システムトレード862株システムトレード715投資ソフト538為替システムトレード302fxシステムトレード"
        cue = "affiliate-trading-post-appended-with-keyword-counts-and-source-snippets"
        self.assertIn(cue, page_findings(snippets + counts, "https://example.org/post/4"))
        self.assertNotIn(cue, page_findings(snippets + counts.replace("システムトレード", " 投資"), ""))
        self.assertNotIn(cue, page_findings(counts, ""))

    def test_cached_excerpt_requires_both_the_duplicate_title_and_headline_stream(self):
        url = "https://example.org/cache_text/180205/0021.html"
        title = "市内の美術展が開かれました"
        lead = f"{title}back ▼\n{title}\n続き・詳細・画像をみる\n展示の感想です。\n続き・詳細・画像をみる\n"
        headlines = "\n".join(f"【速報】今季の新作ゲームのランキング 第{i}位" for i in range(12))
        footer = "\nback ▲ 過去ログ 削除依頼＆連絡先"
        cue = "cached-excerpt-wrapped-in-unlabelled-headline-montage"
        self.assertIn(cue, page_findings(lead + headlines + footer, url))
        self.assertNotIn(cue, page_findings(lead + footer, url))
        self.assertNotIn(cue, page_findings(lead.split("\n", 1)[1] + headlines + footer, url))

    def test_cash_gift_montage_needs_repeated_prompts_in_separate_board_posts(self):
        url = "https://garden.bbs.example.org/"
        text = (
            "連絡してみてください。 - 槙 URL\n2016/01/23 (Sat) 10:00:00\n"
            "記帳して驚きました。お金をもらうことができました。連絡した方がいいですよ。"
            " - 嶋 URL\n2016/01/21 (Thu) 13:00:00\n"
            "遠慮しないでと言われました。税金対策で支援しているらしいです。"
            "連絡してください。 - 岡 URL\n2016/01/19 (Tue) 11:00:00\n"
            "銀行に行ってみると振り込まれていました。"
        )
        cue = "board-with-repeated-fabricated-cash-gift-testimonials"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings("迷惑投稿の例です。\n" + text, url))
        self.assertNotIn(cue, page_findings(text.split(" - 嶋", 1)[0], url))

    def test_local_service_query_requires_same_place_and_clipped_loop(self):
        start = "最近、友人から週末の旅行について"
        text = (start + "聞かれました。静岡 ホテヘルに\n行ってきていいよと言われました。\n"
                + "その街で聞いた話と移動した経路を旅行の記録にまとめます。" * 8
                + "静岡 ホテヘル 求人で\n働いていると聞きました。" + start)
        cue = "local-service-queries-forced-into-repeated-first-person-story"
        self.assertIn(cue, page_findings(text, "https://example.org/blog/39"))
        self.assertNotIn(cue, page_findings(text.replace("静岡 ホテヘル 求人", "長崎 ホテヘル 求人"), ""))
        self.assertNotIn(cue, page_findings(text[:-len(start)], ""))

    def test_single_venue_montage_preserves_a_labelled_neighbourhood_guide(self):
        cue = "single-venue-record-assembled-from-unlabelled-shop-blurbs"
        url = "https://example.org/places/3456"
        text = "\n".join((
            "地元で昔から営業している、手打ちそばのお店です。",
            "目利きの職人が、仕入れたばかりの新鮮な魚でお寿司を握ります。",
            "大通りを見下ろすタイ古式マッサージは、深夜まで営業しています。",
            "家族で手づくりのカクテルを味わえる店にはカウンターもあります。",
            "朝から湯気の立つ本場仕込みのガレットとコーヒーが人気です。",
            "二階の家具売り場では、珍しい輸入品をご覧いただけます。",
            "今週末、スコッチの試飲会と店内見学が無料で開催されます。",
        ))
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings("周辺のお店\n" + text, url))
        self.assertNotIn(cue, page_findings(text, "https://example.org/lists/3456"))

    def test_localized_retail_corruption_needs_repetition_and_multiple_foreign_slots(self):
        cue = "localized-product-card-with-repeated-word-and-foreign-characters"
        text = ("カーテン通販です。サイズ違いにも対応しています。"
                "简易取り付けと伸缩棒。ケースケースケースケースが高さへ。"
                "窓辺に取り付ける布とパッケージをまとめました。取り扱い説明書を同封します。\n"
                "ご注文の前に窓枠の横幅と天井からの長さを測ってください。\n"
                "価格：￥1,002")
        url = "https://example.org/detail/50139.html"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("ケースケースケースケース", "ケース"), url))
        self.assertNotIn(cue, page_findings(text.replace("简", "簡").replace("缩", "縮"), url))

    def test_spam_product_route_requires_category_conflict_and_specifications(self):
        url = "https://example.com/紙おむつ-ak-3_9/アロマ加湿器-b07cmwtn94-wh-14.html"
        text = (
            "商品仕様\n製品：アロマ加湿器\n材質：樹脂\n電圧：5V\n電源：USB\n"
            "電子電流：400mAh\n水使用時間：10時間\nパッケージ内容：\n"
            "空焚き防止機能付き。B07CMWTN94"
        )
        cue = "generated-retail-taxonomy-conflicts-with-item-specifications"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, url.replace("紙おむつ", "寝室用品")))
        self.assertNotIn(cue, page_findings(text.replace("B07CMWTN94", "SA-18"), url))

    def test_person_query_requires_repeated_clipped_grammar_with_other_collisions(self):
        url = "https://example.com/admin-10414/"
        name = "架空太郎"
        text = (
            "架空 太郎 経歴\n"
            "自己PR欄には何をする前に瓶を投げつけられたか掲載した。\n"
            f"地元の有名な芸人の{name}さんとも言われています。"
            f"地元の有名な芸人の{name}さんとも言われている。\n"
            "彼は本来この町ののキャラをしている。"
        )
        cue = "spaced-person-query-with-repeated-and-incompatible-source-clauses"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, url.replace("admin-", "blog-")))
        self.assertNotIn(cue, page_findings(text.replace("ののキャラ", "のキャラ"), url))


    def test_dive_domain_with_seasonal_storefront_under_numeric_post(self):
        url = "https://family-diving.example/200177377/"
        text = ("端午の節句に贈りたい五月人形です。次回窯入れの予定は今月末です。"
                "職人が立派な兜をつくり、発送の目安は来月です。\n"
                "素材：陶器製。無料ラッピングも承ります。")
        cue = "diving-domain-with-unrelated-standalone-product-catalog"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("五月人形", "ダイビング"), url))
        self.assertNotIn(cue, page_findings(text, "https://pottery.example/200177377/"))

    def test_pickup_review_shell_contains_clues_from_unrelated_catalogues(self):
        url = "https://example.com/pickup/A1223155"
        text = (
            "メーカー公式　ローラー\n4.14(177)\nこの製品をおすすめするレビュー\n"
            "abcさん\n予備の交換用ブラシを見つけました。\n￥3011\n"
            "組立て用バンド\n3.22(223)\nxyzさん\n魚探の振動子を取り付けました。\n￥1405\n"
            "ローラー\n3.17(93)\nghtさん\nジュウシマツ用のケージに取り付けられました。\n￥2180"
        )
        cue = "marketplace-review-cards-mix-unrelated-product-categories"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("魚探の振動子", "ケージ"), url))
        self.assertNotIn(cue, page_findings(text, url.replace("/pickup/", "/store/")))

    def test_generated_article_from_question_grid_requires_clipped_snippets(self):
        url = "https://example.com/article_日本語の手芸講座の選び方_手芸.htm"
        text = (
            "手芸講座 転職 選び方 知っていると便利な情報を配信します。\n"
            "手芸講座 転職 選び方\n関連した質問など\n"
            "|洋裁の学び方を聞きたいと思いました...→||パートをどうやって始める？→|\n"
            "|資格を取るべきか迷っています...→||洋服の修理の相談→|\n"
            "|何度も試したのですが...→||講座は何日間ありますか？→|"
        )
        cue = "machine-search-phrase-and-clipped-question-grid"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("...→", "。→"), url))
        self.assertNotIn(cue, page_findings(text.replace("関連した質問など", "著者メモ"), url))

    def test_auction_tool_specs_then_care_prose_are_a_single_synthetic_document(self):
        url = "https://example.test/auc-yamada-kiko/41305ktmc4810077.htm"
        product = ("|特長|\n硬い木に穴を開ける切削工具です。\n|用途|\nドリル用です。\n"
                   "|仕様|\n交換部品。梱包されている二つの部品は消耗品です。\n"
                   "また、精度を維持するために必要な部品を交換できるように設計されています。\n"
                   "取り付けの前には製品の説明書を必ずご確認ください。\n"
                   "|材質／仕上|\n超硬合金\n|生産国|\n日本の委託工場で製作したものです。組み立てと検査もすべて同じ工場で行います。")
        prose = "\nたんぱく質と毛髪について解説します。育毛シャンプーが表皮に浸透する商品です。"
        cue = "machine-auction-specs-followed-by-unrelated-care-copy"
        self.assertIn(cue, page_findings(product + prose, url))
        self.assertNotIn(cue, page_findings(product, url))
        self.assertNotIn(cue, page_findings(product + "\n関連記事：\n" + prose, url))

    def test_original_offsets_and_review_only_cues(self):
        text = "㍻の話です。合計ＸＮＵＭＸ個です。配管に蒸気バリアを使用。ハサミに行きます。"
        url = "https://example.net/article"
        marks = page_findings(text, url)
        (span,) = marks["unexpanded-numeric-placeholder"]
        self.assertEqual(text[slice(*span)], "合計ＸＮＵＭＸ個です。")
        records = {1: {"text": text, "url": url}}
        self.assertIn("instruction-meaning-distortion", specialist_overlays(records, include_review=True)[1])
        self.assertNotIn("instruction-meaning-distortion", specialist_overlays(records)[1])
        self.assertEqual(overlaps({"start": span[1], "end": span[1] + 1}, {
            "unexpanded-numeric-placeholder": [span],
        }), [])

    def test_a_place_name_and_prices_do_not_create_a_spam_match(self):
        text = (
            "高松市のお店です。営業時間は夕方までです。今週のお米は税込三千円です。"
            "高松駅には二つの路線の電車が来ます。駅名と運行会社を表にまとめました。"
        )
        self.assertEqual(page_findings(text, "https://example.com/kagawa/takamatsu/"), {})

    def test_search_heading_requires_evidence_of_broken_rewrites(self):
        url = "https://example.net/admin-1234/"
        cue = "tokenized-search-query-heading-with-repeated-broken-rewrite"
        heading = "古い 地図 ことば\n"
        excerpt = (
            "地図は貴重であるため、他館からも貸出の申し込みが来ています。"
            "地図は貴重である館長と手入れしたが、市の歴史と歴史を残すものであるでした。"
        )
        self.assertIn(cue, page_findings(heading + excerpt, url))
        self.assertNotIn(cue, page_findings(heading + excerpt.replace("であるでした。", "です。"), url))
        self.assertNotIn(cue, page_findings("古い地図を読む\n" + excerpt, url))

    def test_retail_spam_inserts_place_names_in_the_middle_of_japanese_words(self):
        cue = "retail-copy-with-foreign-place-names-injected-inside-words"
        for domain, fragment in (
            ("example.tw", "巻き柳州つけました。うまくでき丹東ました。ゆっく平涼り歩きました。"),
            ("example.net", "あり武漢がとう。しっか通州り包みます。きれ新郷いに並べます。"),
        ):
            url = f"https://{domain}/catalogue/83483.html"
            text = "商品番号: a2c883921 価格: 12795.00\n" + fragment + "\n发布时间:"
            self.assertIn(cue, page_findings(text, url))
            self.assertNotIn(cue, page_findings(text.removesuffix("发布时间:"), url))
            self.assertNotIn(cue, page_findings(text.replace(fragment, "柳州、丹東、平涼に店舗があります。"), url))

    def test_generated_encyclopedia_requires_explicit_automation_and_repeated_counts(self):
        cue = "automatic-encyclopedia-with-search-count-and-mismatched-excerpts"
        for keyword in ("楽譜の校訂", "武家の歴史"):
            url = "https://archive.example/q/article"
            text = "Made from a cash. Now making a new page.\n出典: 全自動百科事典\n" + "".join(
                f"現在インターネット上では{keyword}と{topic}について\n議論されているWebページの数は\n20件です。\n"
                for topic in ("景色", "音響", "鉄道")
            )
            self.assertIn(cue, page_findings(text, url))
            self.assertIn(cue, page_findings(text, url.replace("/q/", "/abst/")))
            self.assertNotIn(cue, page_findings(text.replace("全自動百科事典", "共同編集の用語辞典"), url))

    def test_finance_pitch_requires_a_generated_route_and_broken_unlabelled_tail(self):
        cue = "short-finance-pitch-followed-by-unlabelled-scraped-fragments"
        pitch = ("最近話題の投資商品とネット収入についてまとめました。\n"
                 "在宅でできる仕事とFX初心者の失敗例を紹介します。\n"
                 "当サイトではバイナリーオプションの手数料についても比較したいと思います。\n")
        snippets = ("これは春に咲く花でしょうか。\n遠くは富山からも出演者がありました。\n"
                    "その光景を覚えていることが。\n今度こそ戻りたいと思ったの。\n"
                    "もう一度、空の色を確かめたり。\nテレビに出てくる話の続きです。\n"
                    "山の向こうに空が晴れていました。\nクラスで初めて聞いた話があった…\n"
                    "この天気が夕方まで続いてくれると学校から帰りやすそうです。\n"
                    "朝から机の上に置かれていた小包を思い出して慌てて戻りました。\n"
                    "遠くで暮らしていた友達が鳥の声について面白いことを書きました。")
        route = "https://example.com/cate_kq85199/cont_tx938mn/"
        self.assertIn(cue, page_findings(pitch + snippets, route))
        self.assertNotIn(cue, page_findings(pitch + snippets, "https://example.com/advice/"))
        self.assertNotIn(cue, page_findings(pitch + "関連記事: 出典を明記\n" + snippets, route))

    def test_repeated_affiliate_banner_requires_reposted_social_reply_structure(self):
        cue = "unrelated-affiliate-course-wrapping-reposted-social-replies"
        banner = "受講者数1,200名を超える実績あるアフィリエイト教材\n2商品で150万円稼ぎ出す仕組み"
        replies = "\n".join(
            f"読者{i}\n今日は美術館に行って展示の感想を友人たちと話してきました。"
            for i in range(14)
        )
        route = "https://example.com/t1508702496750858240/"
        self.assertIn(cue, page_findings(f"{banner}\n紹介欄\n{replies}\n{banner}", route))
        self.assertNotIn(cue, page_findings(f"{banner}\n紹介欄\n{replies}", route))
        self.assertNotIn(cue, page_findings(f"{banner}\n普通の記事です。\n{banner}", route))

    def test_empty_contractor_result_with_assembled_locality_and_trade_copy(self):
        cue = "empty-contractor-search-with-repeated-download-and-generic-city-text"
        header = "ダウンロード\nダウンロードダウンロード\n【検索条件】\n業種:屋根工事\n"
        filler = "地元には観光名所や公園があります。屋根工事には職人が携わります。"
        route = "https://example.com/shops/kanto/saitama/example"
        self.assertIn(cue, page_findings(header + "該当企業は見つかりませんでした。\n" + filler, route))
        self.assertNotIn(cue, page_findings(header + "例示建設の住所を掲載しています。\n" + filler, route))

    def test_marketplace_filter_requires_mismatched_product_and_review(self):
        cue = "marketplace-apparel-reviews-grafted-onto-ceramics"
        listing = "小さな御猪口\nこの商品に関連するタグ 美術品"
        footer = "abcdefghijk\n生地がしっかりして履きやすいです。\n発送日時指定不可"
        text = f"{listing}\n{footer}"
        self.assertEqual(lexical_template_findings(text)[cue], [(0, len(text))])
        self.assertNotIn(cue, lexical_template_findings(listing + "\n手に馴染む器です。"))
        self.assertNotIn(cue, lexical_template_findings("ズボン\n" + footer))

    def test_catalog_review_detects_conflicting_titles_across_products(self):
        cue = "catalog-review-with-conflicting-title-and-stitched-links"
        listings = (
            ("https://example.org/83abc251/", "83abc251", "【西洋陶器】青い模様を描いた小さな器", "電動工具と交換バッテリーの長期レビュー"),
            ("https://example.net/12xyz789/", "12xyz789", "【望遠鏡】山の展望台で使える持ち運び用", "厚底の革靴と中敷きの使い心地を試しました"),
        )
        links = "".join(f"-\n投稿された別の商品情報はここから確認できます。{i}\n" for i in range(8))
        for url, code, lead, review in listings:
            with self.subTest(url=url):
                text = f"{lead}\n{links}{review}\n|タイトル||{review}|\n|品番||{code}|\n{lead}"
                self.assertIn(cue, page_findings(text, url))
                self.assertNotIn(cue, page_findings(text.replace(review, lead), url))
                self.assertNotIn(cue, page_findings(text.replace(review, lead.partition("】")[2]), url))
                self.assertNotIn(cue, page_findings(text.replace(links, ""), url))
                self.assertNotIn(cue, page_findings(text, "https://example.org/article/"))

    def test_numbered_sitemap_family_covers_short_and_long_footer_variants(self):
        cue = "scraped-snippet-page-with-numbered-sitemap"
        article = "新型スマートフォンの比較記事。無関係なクーポンの一覧。"
        for length in (3, 8, 14, 19):
            footer = "\n".join(f"sitemap {i}" for i in range(length))
            text = f"{article}\n/\n{footer}"
            for slug in ("article-title", "2020-2019", "x", "articles/6"):
                url = f"https://example.net/{slug}"
                self.assertEqual(lexical_template_findings(text, url)[cue], [(0, len(text))])
            self.assertNotIn(cue, lexical_template_findings(text.replace("sitemap 2", "sitemap 1"), url))
            self.assertNotIn(cue, lexical_template_findings(text.replace("\n/\n", "\n"), url))

    def test_short_sitemap_requires_a_search_query_tail(self):
        cue = "scraped-snippet-page-with-numbered-sitemap"
        article = "それぞれの題材について調べました。"
        queries = ["カメラ おすすめ", "かばん 比較", "ガラス 材料"] * 4
        for sitemap in ("sitemap 0", "sitemap 0\nsitemap 1"):
            text = "\n".join([article, *queries, "/", sitemap])
            self.assertIn(cue, lexical_template_findings(text, "https://example.net/item"))
            self.assertNotIn(cue, lexical_template_findings(text.replace("sitemap 0", "site map")))
            self.assertNotIn(cue, lexical_template_findings(text.replace("\n/", "。\n/").replace("比較", "比較。")
                                                            .replace("おすすめ", "おすすめ。")))
            self.assertNotIn(cue, lexical_template_findings(f"{article}\n/\n{sitemap}"))

    def test_stock_affiliate_footer_requires_promo_and_staged_reaction(self):
        cue = "rewritten-affiliate-endorsement-with-stock-footer"
        text = ("問題を解決できる方法だと思います。o(^▽^)o 【注目】失敗しない方法はこちら。"
                "この記事では、練習方法に関する情報をご紹介しています。"
                "リンク先は公式サイトですので、安心してご覧ください。")
        self.assertIn(cue, lexical_template_findings(text))
        self.assertNotIn(cue, lexical_template_findings(text.replace("【注目】", "")))
        self.assertNotIn(cue, lexical_template_findings(text.replace("o(^▽^)o", "")))
        self.assertIn(cue, lexical_template_findings(text.replace("o(^▽^)o", "(^^♪")))
        warning = ("問題解決に役立つと感じました。(^O^) ★★購入は必ず公式サイト(オフィシャルサイト)で行いましょう。"
                   "★★ オークションや激安サイトで購入された場合、特典や保障の対象外になります。")
        self.assertIn(cue, lexical_template_findings(warning))
        self.assertNotIn(cue, lexical_template_findings(warning.replace("(^O^)", "")))

    def test_stock_affiliate_footer_can_follow_a_formulaic_trend_claim(self):
        cue = "rewritten-affiliate-endorsement-with-stock-footer"
        intro = ("山村先生の独学ギター講座 の良い点を調べてみました。\n"
                 "友人の話から最近急に話題の中心になっているということです。\n"
                 "詳しい内容をチェックしました。\n")
        footer = ("購入は必ず公式サイト（オフィシャルサイト）で行いましょう。"
                  "オークションや激安サイトで購入された場合、特典や保障の対象外になります。")
        result = lexical_template_findings(intro + footer)
        self.assertIn(cue, result)
        ordinary = intro.replace("友人の話から最近急に話題の中心になっているということです。", "私が実際に買った教本です。")
        self.assertNotIn(cue, lexical_template_findings(ordinary + footer))
        self.assertNotIn(cue, lexical_template_findings(intro + footer.split("オークション")[0]))
        other_footer = ("リンク先は全て公式サイトです。"
                        + footer.split("オークション")[0]
                        + "オークションや激安サイトでの購入はおすすめできません。")
        self.assertIn(cue, lexical_template_findings(intro + other_footer))

    def test_keyword_list_requires_text_structure_as_well_as_underscored_slug(self):
        from urllib.parse import quote

        cue = "underscored-keyword-route-with-comma-joined-query-list"
        url = "https://sample.net/" + quote("学校教員の採用_経験者の研修_通勤経路の調査")
        line = ("学校教員新任手続き研修時間割,新規受講勤務先登録方法資格申請方法"
                "助成制度予算公募期間,再発行受付支援制度特例利用契約名")
        keywords = "\n".join(line for _ in range(14))
        self.assertIn(cue, page_findings(keywords, url))
        self.assertNotIn(cue, page_findings(keywords, url + "?category=2"))
        self.assertNotIn(cue, page_findings(keywords, "https://sample.net/announcements"))
        self.assertNotIn(cue, page_findings(keywords.replace("契約名", "契約を更新します。"), url))

    def test_repeated_diary_requires_identical_paragraphs_and_inserted_query(self):
        from urllib.parse import quote

        cue = "search-query-inserted-throughout-repeated-diary"
        phrase = "釣り 道具 最安値"
        opening = f"今日は庭で季節の花が咲きましたが、畑の{phrase}が赤くなりました。" * 5
        body = opening + "\n" + f"カレンダーでは来週が{phrase}です。\n" + opening
        url = "https://sample.net/" + quote("釣り-道具-最安値について") + "/"
        self.assertIn(cue, page_findings(body, url))
        self.assertNotIn(cue, page_findings(body[:-4], url))
        self.assertNotIn(cue, page_findings(body, url.replace("sample.net/", "sample.net/blog/")))
        self.assertNotIn(cue, page_findings(body.replace(phrase, "釣り道具の最安値"), url))

    def test_republished_news_wrapper_requires_both_template_lines_and_route(self):
        from urllib.parse import quote

        cue = "unrelated-introduction-in-republished-news-wrapper"
        url = "https://sample.xyz/" + quote("週末に開かれた地域の歴史資料展-392.html")
        opening = ("春夏のファッションには最近いろいろな色が増えています。"
                   "参考になりそうな記事を上げてみたいと思います。\n"
                   "[ 元の記事 ] 出典元：地域の歴史資料展が開かれました。")
        self.assertIn(cue, page_findings(opening, url))
        self.assertIn(cue, page_findings("春夏のファッションの話。" * 42 + opening, url))
        self.assertNotIn(cue, page_findings(opening.replace("出典元", "自分の感想"), url))
        self.assertNotIn(cue, page_findings(opening, url.replace(".xyz/", ".com/")))

    def test_reused_diary_lighting_requires_identical_long_bookends(self):
        cue = "repeated-diary-with-reused-lighting-paragraph"
        opening = "きょうは久しぶりに街の大きな公園を訪れて川の近くを散歩しました。" * 5
        fragment = "夜間は家賃で照らし出すので、普段は見ることのできない表情を楽しめます。"
        middle = "\n".join(f"第{n}段落。{fragment}" + opening for n in range(60))
        body = "\n".join((opening, middle, opening))
        self.assertIn(cue, page_findings(body, "https://sample.net/entry/4"))
        self.assertNotIn(cue, page_findings(body + "最後の一文です。", "https://sample.net/entry/4"))
        self.assertNotIn(cue, page_findings(body.replace("夜間は", "夕方は"), "https://sample.net/entry/4"))

    def test_numbered_sitemap_farm_requires_both_route_and_exact_footer(self):
        cue = "generated-year-slug-with-numbered-sitemap-farm"
        url = "https://example.net/%E6%96%87%E6%9B%B8%202021"
        article = "この記事は2021年に公開しました。"
        sitemap = "\n".join(f"sitemap {i}" for i in range(14))
        text = article + "\n" + sitemap
        self.assertEqual(lexical_template_findings(text, url)[cue], [(0, len(text))])
        self.assertNotIn(cue, lexical_template_findings(text, "https://example.net/articles/2021"))
        self.assertNotIn(cue, lexical_template_findings(article + "\nsitemap 0", url))
        self.assertNotIn(cue, lexical_template_findings(text, "https://example.net/post?q=foo%202021"))

    def test_collage_layout_generalizes_across_sites_and_topics(self):
        reason = "generated-snippet-collage-with-layout-debris"
        bodies = (
            "😃 鍵を拾いました。1\n😝 店で働き始めました。2\n🔎 本を調べました。3\n明日は雨です。4\n",
            "🙏 森に着きました。8\n😎 りんごが落ちました。9\n💖 川で魚を釣りました。10\n部屋に戻りました。11\n",
        )
        for n, body in enumerate(bodies, 1):
            url = f"https://example{n}.net/banomizu1234{n}.html"
            self.assertEqual(lexical_template_findings(body, url)[reason], [(0, len(body))])
            self.assertNotIn(reason, lexical_template_findings(body, "https://example.net/diary/"))
            normal = body.replace("😃 ", "").replace("😝 ", "").replace("🔎 ", "")
            normal = normal.replace("🙏 ", "").replace("😎 ", "").replace("💖 ", "")
            self.assertNotIn(reason, lexical_template_findings(normal, url))

    def test_keyed_fortune_template_across_providers_preserves_authored_article(self):
        cue = "generated-personalized-reading-with-duplicated-answer"
        fragments = (
            ["字画数32画の結果。", "- 仕事運", "- 健康運",
             "|この方の心と体の健康の運気とは?||繊細な心を大切にしながら落ち着いて暮らしましょう。|"],
            ["点画数22画の結果。", "- 家庭運", "- 恋愛運",
             "|この方の若いころのご家族と仕事の運気とは?||家の人と相談しながらゆっくり進んでください。|"],
        )
        for i, lines in enumerate(fragments):
            text = "\n".join(lines)
            url = f"https://provider{i}.example/reading?first_name=m&s=1&last_name=t"
            self.assertEqual(page_findings(text, url)[cue], [(0, len(text))])
            self.assertNotIn(cue, page_findings(text, f"https://provider{i}.example/reading-method"))

    def test_price_tags_need_several_broken_phrases_to_flag_imported_copy(self):
        cue = "product-tag-collection-with-broken-imported-promotional-copy"
        layout = "家で使える道具についての記事です。\n3,400円\n10,990円\n3,800円\n"
        versions = [
            "日程にこの器具を加入してください。移動的な道具です。能力を打ち明けるを通して上達します。",
            "日程に講習を加入しましょう。十つの道具がつきます。これは新しいの料理の革命です。",
        ]
        for i, copy in enumerate(versions):
            url = f"https://shop{i}.example/topics/weekly/"
            text = layout + copy
            self.assertEqual(page_findings(text, url)[cue], [(0, len(text))])
            self.assertNotIn(cue, page_findings(layout + "価格は店頭価格です。", url))
            self.assertNotIn(cue, page_findings(text, f"https://shop{i}.example/articles/weekly/"))

    def test_numbered_translation_needs_linguistic_damage(self):
        cue = "translated-countdown-with-damaged-word-senses"
        url = "https://news.example/12-facts-about-the-subject"
        outline = "\n".join(f"{i}番目の項目" for i in range(1, 8)) + "\n"
        body = (
            "この作品は見知らぬ人ではないので、待つ必要はない。"
            "次に筋肉が胃を回転させた。全員を完璧に釘付けにする価値がありました。"
        )
        self.assertEqual(page_findings(outline + body, url)[cue], [(0, len(outline + body))])
        self.assertNotIn(cue, page_findings(outline + "地域の歴史を紹介します。", url))

    def test_facility_template_omits_appendix_and_preserves_listing(self):
        cue = "facility-listing-with-unrelated-repeated-legal-appendix"
        listing = ("|名称||南診療所|\n|都道府県||京都府|\n|所在地||亀岡市|\n"
                   "|電話番号||075-000-0000|\n")
        prose = ("スポンサーリンク\n診療所の責任者は医師です。感染症法の適用と地域保健法について。\n"
                 + "管轄区域外からお越しになる場合は、先にお問い合わせください。" * 16)
        appendix = "郵便等投票証明書は選挙管理委員会で交付できます。郵便投票の締切は来週です。"
        text = listing + prose + appendix
        url = "https://central-clinics.example/clinic/402.php"
        self.assertEqual(page_findings(text, url)[cue], [(len(listing), len(text))])
        self.assertNotIn(cue, page_findings(listing + prose, url))
        self.assertNotIn(cue, page_findings(text, "https://prefecture.example/elections/postal/"))

    def test_news_and_hidden_forum_tail_require_different_text_registers(self):
        cue = "unsourced-wire-copy-with-unlabeled-forum-snippets"
        lead = "4月12日 08時17分\n"
        body = "\n".join(f"第{i}回の記者会見で日程について発表した後、代表者は延べ百人が工房に参加したと述べました。"
                          "今後のイベントも参加者の声を聞きながら順次案内されます。" for i in range(5))
        posts = ["誰が作ったんだよwww", "できるじゃん", "×予定日", "もう終了かね",
                 "まだ試してないけど", "想像通りだわw", "遠いな", "前にもあった", "オススメ記事"]
        article = f"{lead}{body}\n"
        text = article + "\n".join(posts)
        url = "https://townnews.example/post/39120/"
        self.assertEqual(page_findings(text, url)[cue], [(0, len(text))])
        self.assertNotIn(cue, page_findings(article + "読者コメント：\n" + "\n".join(posts), url))
        self.assertNotIn(cue, page_findings(article + "今後の予定はウェブサイトでご覧いただけます。", url))

    def test_empty_listing_with_padded_town_summary_in_two_listing_formats(self):
        cue = "empty-regional-job-results-padded-with-tourism-copy"
        town_summary = (
            "農産品の収穫が盛んで、郊外には歴史的な古墳と遺跡があります。"
            "郷土の特産品を試食できる名所が数多くあり、市営の施設でも展示されています。" * 4
        )
        layouts = [
            ("該当企業は見つかりませんでした。", "https://contractors.example/shops/kansai/kobe/"),
            ("条件に合う求人が見つかりませんでした。", "https://staffing.example/jobs/tohoku/sendai/"),
        ]
        for no_results, url in layouts:
            body = f"{no_results}\n{town_summary}"
            self.assertEqual(lexical_template_findings(body, url)[cue], [(0, len(body))])
            self.assertNotIn(cue, lexical_template_findings(town_summary, url))
            self.assertNotIn(cue, lexical_template_findings(body + "\n募集要項\n電気設備担当", url))

    def test_download_mirror_requires_repeated_blocks_without_distribution_credit(self):
        cue = "download-mirror-with-multiple-source-listing-blocks"
        text = "\n".join(
            f"地域の自然を撮影しました。\nTotal Files: 2\nTotal Size: 50 MB\nDownload (資料):\n"
            f"https://downloads.example/archive/{n}/region.zip" for n in range(3)
        )
        url = "https://collections.example/files/"
        self.assertEqual(page_findings(text, url)[cue], [(0, len(text))])
        self.assertNotIn(cue, page_findings(text + "\nライセンス：CC BY", url))
        self.assertNotIn(cue, page_findings(text.split("Total Files:", 2)[0], url))

    def test_unrelated_review_headlines_drop_tail_only_across_hosts(self):
        cue = "unrelated-short-product-review-headlines-appended-to-one-review"
        lead = "美術展では丁寧な説明が随所につけてあり、長時間いても飽きませんでした。\n"
        header = "その他の感想\n"
        entries = ["防水性能も十分", "スマホを交換しました", "鼻うがいにはこれ", "これを読むべき",
                   "収納に便利", "壁掛け用の金具", "パソコンを買い替える", "購入翌日に充電",
                   "頭痛がなくなった", "学を志す方へ", "筆者の熱心な研究", "色合いがいい",
                   "長持ちする", "満足でした"]
        text = lead + header + "\n".join(entries)
        for url in ("https://books.example/item/231", "https://arts.example/entry/twilight"):
            self.assertEqual(page_findings(text, url)[cue], [(len(lead), len(text))])
            self.assertNotIn(cue, page_findings(lead + header + "\n".join(entries[:4]), url))
            relevant = "\n".join(f"美術展の図録その{i}が読みやすかった" for i in range(14))
            self.assertNotIn(cue, page_findings(lead + header + relevant, url))

    def test_hotel_localization_requires_multiple_unpatched_fields(self):
        cue = "hotel-booking-template-with-unpatched-language-slots"
        layout = ("三つ星の港のホテルです。\n部屋\n窓から海が見えます。\n"
                  "食事\n朝食には焼きたてのパンをご用意しています。\n"
                  "サービス\n町を案内します。\n駐車場\n車で来る方も利用できます。")
        url = "https://hotel-listing.example/orient/"
        self.assertNotIn(cue, page_findings(layout, url))
        corrupt = layout.replace("三つ星の港のホテルです。", "港のホテルは有名なにあります。")
        corrupt = corrupt.replace("窓から海が見えます。", "港の中心からわずかな時間です。")
        corrupt = corrupt.replace("車で来る方も利用できます。", "でEUR 18 1日です。")
        self.assertEqual(page_findings(corrupt, url)[cue], [(0, len(corrupt))])
        self.assertNotIn(cue, page_findings(corrupt.replace("食事\n", "").replace("部屋\n", ""), url))

    def test_short_unattributed_news_assembly_requires_repackaging_signals(self):
        cue = "short-news-copy-with-repackaged-anonymous-reactions"
        article = "工芸の展示会が開かれました。主催者は多くの来場者を見込みます。来週の日曜日まで行われます。"
        reactions = "\n".join(f"この作品への反応その{i}" for i in range(11))
        text = article + "\nニュースへの反応\n" + reactions
        url = "https://event-reactions.example/23045"
        self.assertEqual(page_findings(text, url)[cue], [(0, len(text))])
        self.assertNotIn(cue, page_findings("配信元：地域文化通信\n" + text, url))
        self.assertNotIn(cue, page_findings(text.replace("ニュースへの反応", "読者のコメント"), url))

    def test_directory_conflict_marks_only_the_unsupported_description(self):
        cue = "directory-listing-and-generated-description-disagree"
        listing = "|所在地\n〒780-0000\n高知県高知市\n|交通アクセス\n駅から歩けます。\n"
        description = "青空寺（あおぞらでら）は、静岡県掛川市にある寺院です。"
        url = "https://example.net/otera/shikoku123/"
        text = listing + description
        self.assertEqual(lexical_template_findings(text, url)[cue], [(len(listing), len(text))])
        self.assertNotIn(cue, lexical_template_findings(listing + description.replace("静岡県掛川市", "高知県高知市"), url))

    def test_numeric_feed_requires_headline_layout_on_different_topics(self):
        cue = "numeric-feed-with-detached-headlines-and-no-article"
        for topic, host in (("園芸", "garden.example"), ("ゲーム", "games.example")):
            snippets = "\n".join(f"{topic}の話題その{i}はどうだった？" for i in range(24))
            url = f"https://{host}/feed/123456/"
            self.assertEqual(page_findings(snippets, url)[cue], [(0, len(snippets))])
            self.assertNotIn(cue, page_findings(snippets, f"https://{host}/news/123456/"))
            report = "\n".join(f"{topic}の話題その{i}を取材しました。質問に講師が答えました。"
                               for i in range(24))
            self.assertNotIn(cue, page_findings(report, url))

    def test_explicit_directory_conflict_keeps_a_valid_description(self):
        cue = "directory-listing-and-generated-description-disagree"
        listing = ("青空庵について\n山あいの庵です。\n|所在地\n高知県高知市\n"
                   "|交通アクセス\n駅から歩けます。\n基本情報を見る\n")
        url = "https://example.net/otera/shikoku345/"
        description = "青空庵は、静岡県掛川市にある宿泊施設です。"
        text = listing + description
        self.assertEqual(lexical_template_findings(text, url)[cue], [(len(listing), len(text))])
        self.assertNotIn(cue, lexical_template_findings(text.replace("静岡県掛川市", "高知県高知市"), url))

    def test_distorted_review_burst_requires_both_close_times_and_language_damage(self):
        cue = "distorted-product-review-burst"
        url = "https://example.net/products/890456/"
        ordinary = "価格とデザインを比べて注文しました。配送も丁寧でした。職場で使うので材質も確認しました。"
        broken = "いい実用品だ。彼の家にいました。会社のお礼儀やギフト液を入れます。服を着られます。"
        raw = "\n".join(f"2020-02-03 14:15:{i:02}\n{ordinary}{broken}" for i in range(7))
        self.assertIn(cue, lexical_template_findings(raw, url))
        self.assertNotIn(cue, lexical_template_findings(raw.replace(broken, ordinary), url))
        far_apart = "\n".join(f"2020-02-03 14:{i:02}:00\n{ordinary}{broken}" for i in range(7))
        self.assertNotIn(cue, lexical_template_findings(far_apart, url))

    def test_price_dialogue_collage_requires_the_listing_and_the_unrelated_body(self):
        reason = "corrupted-price-list-grafted-onto-dialogue"
        listing = "__23,000 バッグ\n__8,750 帽子\n__1,450 手袋\n__4,280 財布\n"
        dialogue = (
            "日が暮れて、ようやく商人が宿についてからは誰も外へ出ようとはしなかった。\n"
            "「どうしてそんなに急いで出かけるのだ。」\n"
            "「広場のあたりで大きな音が聞こえたから急いでいる。」\n"
            "「それならば私も近くまでいっしょに行って調べてみよう。」\n"
            "「早く戸を開けてくれ。もう日が暮れるぞ。」\n"
            "「それでも今は馬小屋に立ち寄ってからのほうがよいと思う。」"
        )
        url = "https://example.test/upload/media/1234567898765.html"
        raw = listing + dialogue
        self.assertIn(reason, lexical_template_findings(raw, url))
        self.assertNotIn(reason, lexical_template_findings(dialogue, url))
        self.assertNotIn(reason, lexical_template_findings(raw.replace("__", ""), url))

    def test_locality_template_requires_independent_url_with_different_municipality(self):
        from spam_regional_specialist import LocalityTemplateArchive

        suffix = (
            "おすすめのサービスについては、この記事の最後までお読みいただければ確認できます。"
            "掲載している情報を比較して、申し込みの前に必要な手続きの流れをお確かめください。"
            "条件がまだ決まっていない場合も、利用方法をご案内しますので遠慮なくご相談ください。"
            "無料で利用できる掲示板に登録して、次に進む前にご利用条件をお確かめください。"
            "他のサービスと組み合わせる場合は、それぞれに用意された書類が必要になることがあります。"
            "申込の手順や受付時間は時期によって変わりますので、最新の案内をよくご覧いただければ幸いです。"
            "申込に進む場合は、このあと画面に表示される注意点をお読みのうえで確認をお願いいたします。"
        )
        def prose(city):
            return f"{city}でサービスを探す方に向けて、全国から利用できる受付をご紹介します。" + suffix

        own = {"url": "https://example.net/京都府/宇治市/", "text": prose("宇治市")}
        peer = {"url": "https://example.net/京都府/城陽市/", "text": prose("城陽市")}
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            packet = folder / "scan.json.gz"
            with gzip.open(packet, "wt", encoding="utf-8") as stream:
                json.dump({"pages": [{"row": 2, "record": peer}]}, stream, ensure_ascii=False)
            archive_path = folder / "archive.sqlite"
            with sqlite3.connect(archive_path) as db:
                db.execute("CREATE TABLE pages (host TEXT, row INTEGER, url TEXT, file TEXT)")
                db.execute("INSERT INTO pages VALUES (?, ?, ?, ?)", ("example.net", 2, peer["url"], str(packet)))
            with LocalityTemplateArchive(archive_path) as archive:
                self.assertEqual(archive.overlays({1: own}), {1: [(0, len(own["text"]))]})
                same_place = dict(peer, url=peer["url"] + "guide")
                self.assertEqual(archive.overlays({1: same_place}), {})
                actual_listing = dict(own, text=own["text"] + "所在地：京都府宇治市です。")
                self.assertEqual(archive.overlays({1: actual_listing}), {})

    def test_romanized_place_in_offer_needs_an_archived_place_swap(self):
        from spam_regional_specialist import LocalityTemplateArchive

        prose = (
            "{city}で車を売却する方に、地域の買い取り価格や査定の依頼方法をご紹介しています。"
            "{city}で売る場合は、まず複数の販売店の無料出張を申し込んで比べておくと楽です。"
            "{city}で無料出張の見積もりを受けたら、金額が明記された書類を受け取ってください。"
            "{city}で査定する場合も、登録した内容が契約書の情報と合っているかを確認してください。"
            "初めて手続きする方は、必要な書類と立ち会いの時間を前もって準備しておきましょう。"
            "手続きの進め方が変わることがありますので担当者からの連絡を確認するようにしてください。"
            "確認する項目は店舗によって多少異なりますので、見積書と合わせて利用条件にも目を通してください。"
            "見積もりの期限は記載された日の夕方までなので、翌日になる場合は窓口にご連絡いただければ幸いです。"
        )
        own = {"url": "https://example.net/kyoutofu/ujishi/", "text": prose.format(city="宇治市")}
        peer = {"url": "https://example.net/kyoutofu/joyoshi/", "text": prose.format(city="城陽市")}
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            packet = folder / "scan.json.gz"
            with gzip.open(packet, "wt", encoding="utf-8") as stream:
                json.dump({"pages": [{"row": 2, "record": peer}]}, stream, ensure_ascii=False)
            path = folder / "archive.sqlite"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE pages (host TEXT, row INTEGER, url TEXT, file TEXT)")
                db.execute("INSERT INTO pages VALUES (?, ?, ?, ?)", ("example.net", 2, peer["url"], str(packet)))
            with LocalityTemplateArchive(path) as archive:
                self.assertEqual(archive.overlays({1: own}), {1: [(0, len(own["text"]))]})
                self.assertEqual(archive.overlays({2: peer}), {})

    def test_rewritten_appraisal_requires_several_campaign_clauses(self):
        cue = "rewritten-used-car-appraisal-campaign"
        ordinary = "中古車の査定額をまとめてご案内します。一括査定と店頭査定を比較できます。"
        shared = (
            "ある地区で車を売る際には一括査定サービスをしてから買取相場を調べるのです。"
            "中古車査定をするサイトでの一括査定にカギを握ることになるのです。"
            "それを確認して活用するのが、車査定を成功させる場合の必要不可欠です。"
        )
        url = "https://example.com/car/article"
        self.assertNotIn(cue, page_findings(ordinary + shared.split("。")[0], url))
        self.assertIn(cue, page_findings(shared, url))
        self.assertEqual(specialist_overlays({1: {"text": shared, "url": url}})[1][cue], [(0, len(shared))])

    def test_rewritten_campaigns_require_multiple_campaign_specific_clauses(self):
        cases = (
            ("rewritten-water-delivery-campaign", "家庭用のウォーターサーバーを設置しました。", (
                "水代と電気料金以外の値段が不要なため、はばかることなくガブガブ飲用します。",
                "アクアクララは新機種もあり、電気料金は月350円ということができます。",
                "クリクラを入れても幼児用粉乳の栄養には影響がありません。",
            )),
            ("rewritten-matchmaking-campaign", "結婚紹介所を実際に訪ねてみました。", (
                "月収を気にするあまり、赤い糸で結ばれた相手を取りこぼす場合があります。",
                "結婚紹介所のような所は入るときに身辺調査があります。",
                "「婚活」を赤ちゃんを増加させる1手段として推進します。",
            )),
        )
        for cue, ordinary, clauses in cases:
            with self.subTest(cue=cue):
                url = "https://example.com/article"
                self.assertNotIn(cue, page_findings(ordinary + "".join(clauses[:2]), url))
                self.assertIn(cue, page_findings(ordinary + "".join(clauses), url))

    def test_recruitment_and_painting_doorways_require_distinctive_phrases(self):
        cases = (
            ("municipality-nurse-recruitment-doorway",
             "で看護師の転職をお考えの方、看護師求人情報の基礎知識を紹介します。",
             "看護師求人登録サイト・転職ホームページの紹介でした。"),
            ("municipality-exterior-painting-doorway",
             "で外壁塗装工事・外壁改修を検討している方に外壁塗装・屋根塗装の優良業者紹介サービスを紹介します。",
             "ネットで簡単に概算見積もりが複数の買取会社から取れるので便利です。"),
        )
        for cue, opening, closing in cases:
            with self.subTest(cue=cue):
                url = "https://example.com/aomori/"
                self.assertNotIn(cue, page_findings("青森市" + opening + "店舗の連絡先はこちらです。", url))
                self.assertIn(cue, page_findings("青森市" + opening + "\n" + closing, url))

    def test_attribution_boilerplate_preserves_the_review_and_original_offsets(self):
        cue = "review-platform-attribution-boilerplate"
        review = "㍻に建てられた会場です。試着した衣装には小さな刺繍がありました。\n"
        footer = "口コミの内容は、好意的・否定的なものも含めて投稿者さんの主観的なご感想です。"
        tail = "\n別の衣装についてはこちら。"
        url = "https://example.com/reviews/current"
        raw = review + footer + tail
        self.assertEqual(page_findings(raw, url)[cue], [(len(review), len(review + footer))])
        self.assertNotIn(cue, page_findings(review + "「" + footer + "」", url))
        self.assertNotIn(cue, page_findings("口コミの内容は、料理を実際に食べた人から集めました。", url))

    def test_review_directory_sorting_is_removed_as_a_span_with_context(self):
        cue = "review-directory-sort-instructions"
        listing = "㍻から営業している店舗を、編集部が実際に足を運んで厳選したものです。\n"
        controls = "こだわりの条件で検索したり、口コミのランキングで並べ替えることもできます。"
        review = "駅から近くて、お昼の定食がおいしかったです。"
        url = "https://example.com/dining"
        self.assertEqual(page_findings(listing + controls + "\n" + review, url)[cue],
                         [(len(listing), len(listing + controls))])
        self.assertNotIn(cue, page_findings(review + controls, url))

    def test_unrelated_news_and_loan_offer_can_coexist_as_evidence(self):
        text = (
            "速報。新しく撮影した動画をシェアしました。"
            "海の映像が撮れました。"
            "ヤミ金のブラック融資とは何か。即日融資を受けられます。"
            "カードローン、キャッシング、消費者金融をご案内します。ヤミ金が融資を専門に扱います。"
        )
        self.assertIn("unrelated-topic-montage", page_findings(text, "https://example.org/news/1"))

    def test_genuine_publisher_and_translation_do_not_trigger(self):
        text = (
            "フランス語から翻訳しました。作中に出てくる蒸気バリアは工業用の部品です。"
            "電子書籍でも購入できます。試し読みはこちら。"
        )
        self.assertEqual(page_findings(text, "https://example.jp/books/translated"), {})

    def test_targeted_review_cues_require_context(self):
        url = "https://example.org/article"
        cases = (
            (
                "regional-search-doorway-with-pasted-office",
                "会社設立を案内します。会社設立に関する会社設立の手続き。会社設立の相談。\n"
                "動画を見ます。詳細について。\n当事務所がご相談を承ります。事務所所在地 〒900-0000",
                "動画を見ます",
            ),
            (
                "trading-signal-pitch-on-translated-article",
                "失効した患者が来院します。" + "調査結果を発表します。" * 45
                + "TelegramチャネルのVIP向けトレーディングシグナルです。"
                "トレーディングシグナルで5%から45%の利益を得られます。",
                "失効した患者",
            ),
            (
                "repeated-sale-title-inside-pasted-clinic-article",
                "当サイトは歯科クリニックが運営しています。診療時間。関連記事。\n"
                + "【特別送料無料！】 新作の防水カメラと関連するアクセサリー\n" * 3,
                "当サイトは",
            ),
        )
        for cue, text, required in cases:
            with self.subTest(cue=cue):
                self.assertIn(cue, page_findings(text, url))
                self.assertNotIn(cue, page_findings(text.replace(required, ""), url))
                record = {1: {"text": text, "url": url}}
                self.assertNotIn(cue, specialist_overlays(record).get(1, {}))

    def test_broadcast_transcript_needs_video_markup_and_third_party_host(self):
        cue = "broadcast-transcript-with-preserved-video-markup"
        transcript = ("0\n※「前日の値」はテレビ東京がまとめたものです。\n"
                      "※「人口」は前年の資料を参照しました。\n#公開資料#週間集計#地域情報")
        self.assertIn(cue, page_findings(transcript, "https://mirror.example/post/1"))
        self.assertNotIn(cue, page_findings(transcript, "https://www.tv-tokyo.co.jp/news/1"))
        self.assertNotIn(cue, page_findings(transcript.removeprefix("0\n"), "https://mirror.example/post/1"))

    def test_unanswered_query_needs_immediate_unrelated_offer(self):
        cue = "unanswered-query-before-unrelated-clickthrough"
        text = ("閉店はいつ? どの店舗? 一覧はどこ?\nこの記事を読むとわかります！\n"
                "それでは早速、詳しく見ていきましょう。\nマスクが1枚36円で発売中！クリックしてね")
        url = "https://example.org/stores"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("マスク", "店舗").replace("発売中", "値下げ"), url))

    def test_rotating_review_requires_repeated_bait_markers(self):
        cue = "rotating-review-bait-with-scam-objection"
        text = ("今、売れているっていう青いペン。試してみたくなっちゃった。私、単純かな？\n"
                "インチキ、詐欺だったら評判にならない。詳しいレビューはあるのかな。絶対に試してみたい。")
        url = "https://example.org/entry/123"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("詳しいレビューはあるのかな", "色を試しました"), url))

    def test_headline_montage_requires_long_alternating_archive_list(self):
        cue = "alternating-headline-and-source-montage"
        text = "\n".join(f"【話題】展覧会その{i % 6}！\nニュースまとめ{i % 4}" for i in range(45))
        self.assertIn(cue, page_findings(text, "https://example.org/archives/45957521.html"))
        self.assertNotIn(cue, page_findings(text, "https://example.org/page/45957521.html"))

    def test_technical_catalog_requires_repeated_cards_and_numbered_sections(self):
        cue = "repeated-catalog-cards-inside-technical-article"
        item = "使いやすい特別なフライパン 同梱不可 代引不可 送料無料\n"
        text = ("2-1 基礎知識\n2-2 原因\n2-3 手順\n" + "紙を挿入します。" * 12
                + "\n" + item * 2)
        url = "https://example.org/article"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("2-", "第"), url))

    def test_bibliography_montage_requires_broken_references_and_path(self):
        cue = "empty-bibliography-and-spliced-reference-snippets"
        text = "😃😩🐲😍 映画『』と作品『』と本『』 • • • • • 参考文献 [ ]"
        url = "https://example.org/afandom95963.html"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("『』", "『作品名』"), url))

    def test_local_fitness_graft_requires_unrelated_short_howto(self):
        cue = "local-fitness-pitch-after-unrelated-howto-bait"
        text = ("ANAマイルをスターバックスのカードに移行する方法。使えるようになりました。\n"
                "那覇、豊見城、浦添、宜野湾、南風原、北谷、沖縄市に出張しています。\n"
                "パーソナルトレーニングは体力づくりに役立ちます。")
        url = "https://example.org/article"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("出張しています", "旅行しました"), url))

    def test_third_party_forum_mirror_requires_account_artifact_and_reply(self):
        cue = "bare-forum-replies-on-third-party-site"
        text = "続きです。\n(5ch newer account)\n>>10\n" + "一つずつ返事です。\n" * 12
        self.assertIn(cue, page_findings(text, "https://mirror.example/thread/123"))
        self.assertNotIn(cue, page_findings(text, "https://example.5ch.net/test/read.cgi/1"))
        self.assertNotIn(cue, page_findings(text.replace(">>10", "返事"), "https://mirror.example/thread/123"))

    def test_trading_software_splice_requires_unrelated_diary(self):
        cue = "trading-software-pitch-with-diary-filler"
        text = ("⇒マニュアルの内容をみてみる\n"
                "買いシグナルと売りシグナルが全自動で届き、FX初心者も使えます。\n"
                "昨年、吉峰温泉に行ってきました。")
        url = "https://example.org/entry/150"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("温泉", "取引所"), url))

    def test_thin_diary_requires_unrelated_keyword_list_before_trackbacks(self):
        cue = "stock-diary-with-car-link-keyword-list"
        diary = "家族とバイクのことを話していたのですが、私だけ知らないことでした。\n"
        keys = "フロントテーブル 車検料金 パチンコ 売却廃車 車の値段\n"
        footer = "この記事のトラックバックURL:\n"
        url = "https://example.org/entry/150"
        self.assertIn(cue, page_findings(diary + keys + footer, url))
        self.assertNotIn(cue, page_findings(diary + footer + keys, url))

    def test_tweet_montage_needs_unrelated_same_promotion_at_both_ends(self):
        cue = "tweet-conversation-collage-between-unrelated-marketing-lines"
        opener = "日本人男性専用トレーニング\n"
        content = ("昼食に何を作りますか\n竹中さん\n新幹線に乗って移動します\n駅前の新しいお店\n"
                   "さえ\n返信先:@suzu 天気がよくてよかったね。\n"
                   "いずみ\n返信先:@ame 小降りになったら歩いて買いに行こう。\n"
                   "たろう\n春は夕方も暖かいよ\nけんた\n少し休憩してからにします。\n"
                   "みつき\n今日は洗濯物を取り込んでから、風が強くなってきました。\n"
                   "なつみ\n洗濯物が飛ばないようにしておいて正解でした。\n"
                   "きょうこ\n天気がころころ変わるので、夕方に備えて傘を持っていこうと思っています。\n"
                   "ふみ\n駅に着くまで雨が降らないといいね。帰ったら洗濯物を取り込むつもり。\n")
        url = "https://example.org/t1492679458326990849/"
        self.assertIn(cue, page_findings(opener + content + opener.rstrip(), url))
        self.assertNotIn(cue, page_findings(content, url))

    def test_stock_testimonial_repeats_product_and_uses_scripted_phrases(self):
        cue = "affiliate-opinion-with-reused-product-slots-and-generic-verdict"
        product = "庭木の手入れ入門DVD【剪定講座】"
        review = (f"{product} の口コミで話題の新しい話を見つけました。\n"
                  "以前から話題になっているということです。\n"
                  "私もこれなら大丈夫だと思いました。\n"
                  "聞いた人が興味を持つことも間違いないでしょう。\n"
                  "人気が高い理由は分かりますね。\n"
                  "考え方は人それぞれですが、よく知られているそうです。\n"
                  "試してみない理由が見当たらない、という印象です。\n"
                  "ネットで調べるのは、かなり難しかったのですが、\n"
                  f"{product} は値段以上の価値があります。(^O^)")
        url = "https://example.org/剪定/5381"
        self.assertIn(cue, page_findings(review, url))
        self.assertNotIn(cue, page_findings(review.replace(f"\n{product}", "\nこの商品"), url))

    def test_spun_buyback_requires_multiple_broken_shipping_clauses(self):
        cue = "buyback-landing-with-mechanically-rewritten-packing-instructions"
        heading = "【買取対象 家庭用パソコン】\n"
        normal = ("佐川急便の送り状をお使いください。箱の隙間にプチプチを詰め、緩衝材で包んで発送します。\n"
                  "新聞紙を使っても構いません。着払いでの発送もお選びいただけます。\n") * 4
        broken = ("新聞紙新聞紙に包みます。新聞紙の強度をの商品で調整します。商品や商品、ダンボールを使います。"
                  "お届け先へご送料まで梱包に来てもらえます。ご無料お送り業者への連絡は不要です。\n")
        url = "https://example.org/買取パソコン.html"
        self.assertIn(cue, page_findings(heading + broken + normal, url))
        self.assertNotIn(cue, page_findings(heading + normal, url))

    def test_fabricated_sports_report_requires_unanswered_question_and_no_credit(self):
        cue = "fabricated-baseball-report-repeats-unanswered-player-question"
        article = ("誰もが気にする、今日の捕手は誰だったのでしょうか？野球の試合では、守備の連係が非常に重要です。"
                   "強力な肩を持つ捕手の活躍に注目です。今日の捕手は誰だったのでしょうか？"
                   "名前が明らかにされていませんでした。頑張ってほしいところです。"
                   "走者をアウトにできますから、チームでもそのような選手の出場に期待が高まります。"
                   "次の試合に向けてさらに期待が高まることでしょう。これからの試合にも注目しましょう。")
        url = "https://example.org/doc_AbCdEfGhIjKlMnOpQrStUvWxYz12"
        self.assertIn(cue, page_findings(article, url))
        self.assertNotIn(cue, page_findings(article + "\n出典：野球専門紙", url))

    def test_retail_fiction_requires_price_card_and_internal_punctuation(self):
        cue = "retail-price-card-with-punctured-serialized-fiction"
        product = "商品番号：5dbrv8qrwo\n価格：30500.00\n"
        story = ("「その装備の軽功等。級を上，げることはできない」と言った。\n"
                 "「内功の熟練度がレベルに届かなく。なっ，た」彼女は棺の蓋に手を掛けた。\n"
                 "「もち。ろん私た。ちは任務を続ける」そう言い残して立ち去った。&helli，p;\n") * 4
        url = "https://example.org/retail/90742.html"
        self.assertIn(cue, page_findings(product + story, url))
        self.assertNotIn(cue, page_findings(story, url))
        self.assertNotIn(cue, page_findings(product + story.replace("，", "").replace("。", ""), url))

    def test_item_injection_needs_manufactured_item_route_and_narrative(self):
        cue = "generated-items-route-with-products-inside-prose"
        text = ("わたしは足をくじいたけど、どうしよう。忘れちゃうよ。"
                "あの人だったらどう思う。わからない。疲れた。\n"
                "Brand One - コート\nBrand Two - ブラウス\nBrand Three - スニーカー\n新品未使用の小物")
        url = "https://example.org/get/42611fmutitems.htm"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, "https://example.org/stories/1"))

    def test_syndicated_market_report_needs_matching_offsite_sales_links(self):
        cue = "syndicated-market-report-with-offsite-sales"
        text = ("サンプルのPDFコピーを入手 https://research.example/sample/REPORT1/\n"
                "このレポートを https://research.example/buy/REPORT1/ で購入します。\n"
                "私たちに関しては")
        self.assertIn(cue, page_findings(text, "https://mirror.example/market"))
        self.assertNotIn(cue, page_findings(text, "https://www.research.example/market"))
        self.assertNotIn(cue, page_findings(text.replace("buy/REPORT1", "buy/REPORT2"),
                                          "https://mirror.example/market"))

    def test_sports_reprint_requires_source_wrapper_and_archive_route(self):
        cue = "sports-report-in-source-only-wrapper"
        text = ("出典元：引退試合に臨む内野手\n"
                + "引退会見で球団は今季の本塁打と打点を報告した。" * 7)
        url = "https://example.org/sp/archives/21666"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, "https://example.org/news/21666"))
        self.assertNotIn(cue, page_findings(text.replace("出典元：", "記者："), url))

    def test_retail_heading_requires_copied_story_markup(self):
        cue = "retail-keyword-heading-over-copied-fiction"
        heading = "プラダ財布新作 モールプラダ財布新作 プラダ財布新作製品はどう。\n"
        story = "「旧《ふる》い町家の反《む》こうが参道《さんどう》です。」\n" * 3
        url = "https://example.org/res/file/20150201/1422724970111.html"
        self.assertIn(cue, page_findings(heading + story, url))
        self.assertNotIn(cue, page_findings(story, url))
        self.assertNotIn(cue, page_findings(heading + story, "https://example.org/entry/1"))

    def test_racing_signup_requires_copied_source_wrapper(self):
        cue = "copyright-limited-reprint-with-racing-signup"
        text = ("日記をここに掲載します。\n著作権保護のため、記事の一部のみ表示されております。\n"
                "Source: 競走馬の生産日記\n万馬券を狙うなら無料登録をご検討ください。")
        url = "https://example.org/article"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("Source:", "著者:"), url))

    def test_content_splices_need_their_distinctive_context(self):
        cases = (
            ("foreign-gambling-brand-repeated-in-copied-prose",
             "経過報告。春に365bet_365bet体育在线投注【唯一授权牌照】が入りました。"
             "活動のお知らせ365bet_365bet体育在线投注【唯一授权牌照】があります。",
             "365bet_365bet体育在线投注【唯一授权牌照】"),
            ("adult-locality-keyword-in-unrelated-opening-hours",
             "感染が広がり夜の横須賀のセフレは8時までと方針が変わりました。"
             "内閣は批判された。横須賀のセフレに電話した。横須賀のセフレは風邪でした。",
             "8時まで"),
            ("dating-testimonial-joined-to-local-news",
             "浜松市の近くに住んでいる僕のセフレの話です。\n"
             + "昨日のことをここにくわしく書きました。\n" * 10
             + "原発事故を想定して周辺住民が避難訓練。\n消防が避難場所を確認。市の職員が説明した。",
             "事故"),
            ("pet-service-definition-in-generated-diary",
             "ペット葬儀とは亡くなったペットのお葬式をしてくれるサービスです。\n"
             "今日はネオペットの勉強。ネオペットの学習には時間が必要です。\nこの記事へのトラックバック一覧",
             "この記事へのトラックバック一覧"),
        )
        url = "https://example.org/blog/post-112.html"
        for cue, text, required in cases:
            with self.subTest(cue=cue):
                self.assertIn(cue, page_findings(text, url))
                self.assertNotIn(cue, page_findings(text.replace(required, ""), url))

    def test_blog_reprint_credit_requires_matching_personal_blog_route(self):
        cue = "full-personal-post-with-reprint-credit"
        text = ("今日もいろんな人に会いました。\n" * 32
                + "掲載元：先ほどの出来事についての詳しい記録\n※各著作権は各ブログ運営者様に帰属します。")
        self.assertIn(cue, page_findings(text, "https://example.org/個人ブログ/entry"))
        self.assertNotIn(cue, page_findings(text, "https://example.org/article/entry"))

    def test_translated_tutorial_needs_both_reversed_dimensions(self):
        cue = "translated-tutorial-with-reversed-dimensions"
        url = "https://example.org/consejos-para-dibujar"
        text = ("垂直線の場合：形状を挿入→プロパティ→「高さ」を「0」に設定。\n"
                "水平線の場合：形状を挿入→プロパティ→「幅」を「0」に設定。")
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("幅", "高さ"), url))

    def test_vehicle_keyword_block_flags_only_the_tail_of_a_news_reprint(self):
        cue = "news-reprint-before-vehicle-search-keyword-block"
        url = "https://example.org/entry/123"
        intro = "朝刊新聞 7月17日 20時配信\n電力についての報道です。\nhttps://headlines.yahoo.co.jp/news/123\n★☆★\n"
        tail = "車の一括見積り、一括登録、下取り、売却査定、買取りといった調べ方があります。"
        self.assertEqual(page_findings(intro + tail, url)[cue], [(len(intro), len(intro + tail))])
        self.assertNotIn(cue, page_findings(tail, url))

    def test_forum_feed_wrapper_requires_both_source_markers(self):
        cue = "anonymous-forum-opening-in-feed-wrapper"
        text = ("小説について話したい。\n1. 匿名＠ガールズちゃんねる\n"
                "最近読んだ小説のことで、皆さんに相談したいです。\n"
                "2020/08/17(月) 15:37:27\n続きを読む\nSource: がーるずレポート\n")
        url = "https://example.org/article"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("続きを読む", ""), url))
        self.assertNotIn(cue, page_findings(text.replace("匿名＠ガールズちゃんねる", "投稿者"), url))

    def test_supplement_pitch_requires_dialogue_and_a_product_link_cue(self):
        cue = "staged-dialogue-leading-to-supplement-pitch"
        text = ("毎日のコラーゲンを考えます。カロリーを気にします。\n"
                + "陽子「これを買うの？」\n恭子「飲みやすいそうだよ」\n" * 4
                + "こちらでおいしいコラーゲンドリンクをご紹介しています。")
        url = "https://example.org/article"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("こちらで", "「では"), url))

    def test_rare_import_offer_requires_an_unrelated_catalog_tail(self):
        cue = "unrelated-catalog-after-rare-import-pitch"
        offering = "国内ではなかなか手にはいらない\n希少なデザイン・未発売品もございます。お取り寄せできます。\n"
        items = ("レンズキャップ、成犬用フード、フライパン。" * 8 + "\n") * 3
        url = "https://example.org/product"
        self.assertIn(cue, page_findings(offering + items, url))
        self.assertNotIn(cue, page_findings(offering, url))
        self.assertNotIn(cue, page_findings(items, url))

    def test_keyword_replacement_requires_repeated_place_as_verb(self):
        cue = "place-used-as-verb-in-keyword-spam"
        text = "銀座の出会い。\n" * 10 + "毎日銀座する。夜も銀座する。"
        url = "https://example.org/blog"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("銀座する", "銀座に行く"), url))

    def test_copied_sports_catalog_requires_product_heading_and_table(self):
        cue = "repeated-product-title-in-copied-sports-article"
        text = (
            "経典ブランド W ハンドバッグ ハンドバッグ\nホークスが優勝を目指します。\n" * 4
            + "|広島||ハンドバッグ||日程|\n|中日||タンス||日程|"
        )
        url = "https://example.org/items"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("|", ""), url))

    def test_headline_only_montage_is_scoped_to_feed_and_short_entries(self):
        cue = "headline-only-feed-montage"
        url = "https://example.org/feed/123"
        text = "\n".join(f"本日のゲーム情報その{i}！" for i in range(25))
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, "https://example.org/articles/123"))
        self.assertNotIn(cue, page_findings(text.replace("！", "。"), url))

    def test_external_reprint_requires_copied_paywall_and_overlap(self):
        cue = "external-article-with-copied-paywall"
        repeated = "中国側に対して外交ルートで厳重に抗議したと説明した。"
        text = ("原文 https://source.example/article/55\n"
                + repeated + "この記事は会員限定です。登録すると続きをお読みいただけます。\n"
                "残り260文字です。ログインする。\n" + repeated)
        self.assertIn(cue, page_findings(text, "https://mirror.example/article"))
        self.assertNotIn(cue, page_findings(text, "https://source.example/article"))
        self.assertNotIn(cue, page_findings(text.removesuffix(repeated), "https://mirror.example/article"))

    def test_stock_literary_placeholder_only_flags_text_after_footer(self):
        cue = "literary-placeholder-after-site-footer"
        footer = "お買い上げありがとうございます。\nCopyright @ 店 All Rights Reserved.\n"
        body = "吾輩は猫である。名前はまだない。どこで生れたか分からない。"
        url = "https://store.example/bedding"
        self.assertEqual(page_findings(footer + body, url)[cue], [(len(footer), len(footer + body))])
        self.assertNotIn(cue, page_findings(body, url))

    def test_reposted_market_news_requires_duplicate_conversion_footer(self):
        cue = "reposted-market-news-with-duplicated-conversion-footer"
        links = "https://social.example/join\nhttps://exchange.example/join\n"
        text = ("暗号通貨の時価総額が下落しました。\n無料でLINE登録できます。\n"
                + links + "メルマガ始めました。\n無料でLINE登録できます。\n"
                + links + "Source: 市場情報")
        url = "https://example.org/markets/123"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace(links, "", 1), url))
        self.assertNotIn(cue, page_findings(text.replace("Source:", "著者:"), url))

    def test_engagement_wall_requires_like_to_reveal(self):
        cue = "engagement-gated-clickbait"
        text = ("驚愕の真相は次のページをご覧ください。\n続きを見るには『いいね！』をクリック\n"
                "いいねを押すと続き見るボタンが表示されます")
        url = "https://example.org/archives/123"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("と続き見るボタンが表示", "と作者を応援"), url))

    def test_local_dating_query_requires_glued_repetition(self):
        cue = "regional-dating-query-in-unrelated-fragments"
        text = ("松山 〜割り切り出会い掲示板【情報】\n"
                "今日も晴れでした松山の割り切り\n"
                "山を越えました松山の出会い\n"
                + "松山の出会い\n" * 5)
        url = "https://example.org/category/2"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("ました松山", "ました。松山"), url))

    def test_diary_republication_requires_matching_title_and_credit(self):
        cue = "full-diary-in-republication-template"
        url = "https://example.org/archives/8940"
        title = "鈴木さんの「今日の公演」"
        text = (
            "2024年2月28日の鈴木さんのブログ\n" + title + "\n"
            "本日次のブログは鈴木さんです。\nブログの概要\n"
            + "公演に来てくださった皆さん、ありがとうございました。\n" * 10
            + "引用元：" + title
        )
        self.assertIn(cue, page_findings(text, url))
        linked = text.partition("引用元：")[0].replace(
            "ブログの概要", "今日の公演\nhttps://source.example/s/official/diary/25\nブログの概要")
        self.assertIn(cue, page_findings(linked, url))
        self.assertNotIn(cue, page_findings(text + "を参考にしました。", url))
        self.assertNotIn(cue, page_findings(text.replace("ブログの概要", "公演の感想"), url))
        self.assertNotIn(cue, specialist_overlays({1: {"text": text, "url": url}}).get(1, {}))

    def test_directory_review_cue_preserves_listing_and_other_sites(self):
        listing = "㍻の案内。\n|所在地\n東京都中野区\n|交通アクセス\n駅から徒歩で10分。\n"
        description = "斎川神社は、東北地方にあります。地元で人気です。ぜひお越しください。"
        text = listing + description
        record = {"text": text, "url": "https://www.kandou10.jp/otera/kanto1000/"}
        cue = "directory-description-after-listing"
        self.assertEqual(specialist_overlays({1: record}, include_review=True)[1][cue],
                         [(len(listing), len(text))])
        self.assertNotIn(1, specialist_overlays({1: record}))
        self.assertNotIn(cue, page_findings(text, "https://example.jp/otera/kanto1000/"))

    def test_numbered_montage_requires_route_and_repeated_artifacts(self):
        url = "https://example.net/rexora35121.html"
        text = "送信機の話です。3\n機体は登場しません。8\n無線で聞きました。6\n伸び切りました。11\n"
        cue = "sentence-numbered-snippet-montage"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text + "\n参考文献\n", url))
        self.assertNotIn(cue, page_findings(text, "https://example.com/articles/7"))

    def test_retail_name_placeholder_needs_repeated_template_markers(self):
        url = "https://example.net/stock/92"
        text = ("商品を検索する方法です。消耗品の情報を検索！\n激安！セールス価格はコチラ！\n"
                "%%%name%%%をご案内します。%%%name%%%についてお知らせします。\n"
                "激安！セールス価格はコチラ！")
        cue = "retail-rewrite-with-name-placeholder"
        record = {"text": text, "url": url}
        self.assertIn(cue, specialist_overlays({1: record})[1])
        self.assertNotIn(cue, page_findings(text.replace("%%%name%%%", "文具"), url))

    def test_affiliate_editor_note_preserves_synopsis_and_following_sections(self):
        synopsis = "㍻の発売です。ジャンルとメーカーをくわしく紹介します。\n"
        note = "管理人より一言\n" + "別々の作品のあらすじを寄せ集めた紹介文です。" * 5 + "\n"
        next_section = "安心・安全に美少女ゲームを楽しむために\n遊び方について説明します。"
        text = synopsis + note + next_section
        url = "https://example.net/dmmbgame-01234/"
        cue = "unrelated-plots-in-affiliate-editor-note"
        self.assertEqual(page_findings(text, url)[cue],
                         [(len(synopsis), len(synopsis) + len(note))])
        self.assertNotIn(cue, page_findings(text, "https://example.jp/ordinary-review/"))

    def test_location_card_alone_is_not_a_spam_signal(self):
        card = ("|地名||松原町|\n|ユウビンバンゴウ||100-1234|\n"
                "|住所など||青川市松原町|\n|読み方||アオカワシマツバラチョウ|")
        url = "https://example.jp/archives/12345"
        cue = "location-card-in-generic-commerce-copy"
        genuine = "松原町の読み方は次の通りです。松原町には古い鉄道の駅があります。\n"
        pitch = "松原町で買取をご検討ですか。松原町のお客様は無料相談と査定ができます。\n"
        self.assertNotIn(cue, page_findings(genuine + card, url))
        self.assertIn(cue, page_findings(pitch + card, url))

    def test_download_template_requires_unexpanded_slot_and_bulk_instructions(self):
        url = "https://example.org/software/241"
        text = (
            "ピアノ曲集を購入したでしょうか。無料体験のフリーソフトをご案内します。\n"
            "体験版のダウンローダーは<%audio-guide-kw%>をご覧ください。\n"
            + "".join(f"Step{i}: モジュールを選択してください。\n" for i in range(1, 8))
        )
        cue = "unexpanded-topic-slot-in-download-marketing"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("<%audio-guide-kw%>", "手引き"), url))
        self.assertNotIn(cue, page_findings(text.split("Step3")[0], url))

    def test_regional_insertion_requires_glued_fragments_and_dialogue_markers(self):
        text = ("写真を見る博多の割り切り\n"
                "画面が表示されない場合は押してください。\n"
                "プロフィールではありません博多の割り切り\n"
                "コメントを書いた人はブロックされました。\n写真を見る\n"
                "博多の割り切り私が撮った画像です。\n"
                "博多の割り切りについて聞きました。\n")
        url = "https://example.org/hakata/2934"
        cue = "regional-dating-query-stuffed-into-profile-dialogue"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(
            text.replace("見る博", "見る。博").replace("ません博", "ません。博").replace("切り私", "切り。私"),
            url))

    def test_snippet_faq_requires_scrape_markers_and_missing_quoted_term(self):
        url = "https://example.net/35201/"
        faq = "".join(f"用語番号{i}とは何ですか？\n用語の説明です。\n" for i in range(13))
        text = faq + "引用元を表示\n記号は何ですか？\n末尾に「」を付けます。\nキャッシュ\n"
        cue = "scraped-faq-with-duplicated-and-mismatched-answers"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("「」", "「＊」"), url))
        self.assertNotIn(cue, page_findings(faq, url))

    def test_investigation_graft_keeps_previous_diary(self):
        intro = "今日は絵を見に出かけます。とても楽しみです。\n" * 3
        graft = ("さて、夫婦の危機は突然訪れるものです。\nみんなの浮気調査\n"
                 + "浮気調査を検討する方は、プロに依頼するのが安心かもしれません。\n" * 10)
        text = intro + graft
        cue = "affiliate-investigation-pitch-after-unrelated-diary"
        url = "https://example.net/category/trip/page/3/"
        self.assertEqual(page_findings(text, url)[cue], [(len(intro), len(text))])
        self.assertNotIn(cue, page_findings(text.replace("みんなの浮気調査", "後日談"), url))

    def test_import_montage_requires_inserted_product_phrase(self):
        listing = (
            "|型番|\n|商品説明|\n海外取り寄せです。\nTEL : 0120-111-111\n"
            "Parker 新品トートバッグ\n海風シリーズのリュック\n定番旅行用ポーチ\n"
        )
        article = ("私自身は海外旅行に行ったことがありません。\n"
                   "鳥の渡りを観察するなら対岸の沼地です。\n"
                   + "毎年同じ頃に鳥の鳴き声が聞こえてきます。\n" * 8)
        graft = article + "境界まで歩いて行くのは☆収納抜群の旅行用リュック☆です。\n"
        url = "https://example.org/group/b472619n.html"
        cue = "import-catalog-with-empty-fields-and-interleaved-copied-article"
        self.assertIn(cue, page_findings(listing + graft, url))
        self.assertNotIn(cue, page_findings(listing + article, url))
        self.assertNotIn(cue, page_findings(graft, url))

    def test_short_venue_collage_preserves_identified_directory(self):
        text = (
            "伝統の小料理屋がここにあります。価格帯も落ち着いていて、会食に使えるお店です。\n"
            "カクテルを飲みながら夜景が見えます。大きな窓ぎわには小さなテーブルがあります。\n"
            "燻製料理は調味料にまでこだわっています。売店でもお持ち帰りの瓶を買えます。\n"
            "うな重は代々伝わるたれが人気です。テーブル席はいつも家族連れでにぎわっています。\n"
            "昼はせいろそばが人気です。注文を受けてから粉を引くので香りが楽しめるお店です。\n"
            "看板がないので場所は事前に確認しましょう。夏は日差しが強いので帽子があると便利です。\n"
            "席が空いているならぜひ入ってみてください。待つ時は入り口に長椅子が置いてあります。\n"
        )
        url = "https://example.org/spots/8290"
        cue = "short-anonymous-restaurant-collage-on-place-detail"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings("店舗一覧\n" + text, url))
        self.assertNotIn(cue, page_findings(text, "https://example.org/travel/food"))

    def test_spun_diary_requires_multiple_collocation_defects_and_promo_tail(self):
        text = ("勤めが上がってから買い物に行きました。大好きなオンラインをしました。\n"
                "近くの雑貨屋さんは駅から歩いて行けます。新しい柄のタオルを二つ買いました。\n"
                "ショップの形サイトを見ていました。お買得要綱も見つけました。\n"
                "いつかまた来ようと思います。駅では傘を買い、ついでに飲み物も買いました。\n"
                "帰りの電車は空いていました。窓から見た夕暮れが、とてもきれいでした。帰宅すると、近所の公園の向こうから花火の音が聞こえてきました。\n")
        url = "https://example.org/diary/358"
        cue = "short-spun-personal-blog-with-detached-product-keyword"
        self.assertIn(cue, page_findings(text.rstrip() + "育毛剤", url))
        self.assertNotIn(cue, page_findings(text, url))

    def test_empty_travel_landing_preserves_editorial_with_article_links(self):
        intro = "旅行ナビには「水岸町周辺」に関するホテル情報が0件、まとめ記事が1件掲載されています。"
        blurb = (
            "水岸町は昔から漁業が盛んな町です。沖合の景色を楽しめる遊覧船で知られます。"
            "春には多くの鳥が渡ってくるので観察会も開かれてきました。"
            "静かな町を見渡しながら古くからの町並みを散歩できます。展望台は毎月第一日曜に開放します。..."
        )
        users = "\n".join(("たまさん", "kagami", "yurika", "RoadTrip", "はるの風", "ふゆやま"))
        text = f"{intro}\n{blurb}\n{users}\n"
        url = "https://example.org/destination/6273"
        cue = "empty-travel-landing-with-detached-destination-blurb"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text + "https://example.org/guide/11\n", url))
        self.assertNotIn(cue, page_findings(text.replace("情報が0件", "情報が8件"), url))

    def test_repetitive_entity_shells_require_unrelated_placeholder_entities(self):
        endings = ("ということなのだ。", "という指摘があるが、", "にとどまっているのは",
                   "からは馬鹿にされ、", "の受け売りだが、", "でもそうだった。",
                   "から察するに", "をお届けします。")
        text = "".join(
            f"{entity}{endings[i % len(endings)]}\n"
            for i, entity in enumerate(
                [f"人物_{i:02d}_(学者)" for i in range(24)] + [f"諸地方の書庫{i}" for i in range(24)]
            )
        )
        url = "https://example.net/87.html"
        cue = "random-entity-lines-with-repeated-unconnected-predicate-shells"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("_", " ").replace("(学者)", ""), url))

    def test_testimonial_splices_require_repetition_and_page_structure(self):
        text = ("ライブチャットサービスにはチャットレディがいます。\n"
                "無料ポイントを試します。プロフィール更新を続けます。報酬発生の条件を説明します。\n"
                "三番目にお客さんと話すことが習慣になりました。三番目にお客さんと話すことが習慣になりました。\n"
                "現地の夜は一億人になるより少し前に100000000人が参加しました。\n"
                "その時の言葉とアルバム投稿などでもその時の言葉とアルバム投稿などでも確認します。")
        cue = "service-testimonials-with-repeated-clause-splices-and-impossible-count"
        url = "https://example.org/testimonial/march/"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("100000000", "420"), url))
        self.assertNotIn(cue, page_findings(
            text.replace("その時の言葉とアルバム投稿などでも" * 2, "その時の言葉とアルバム投稿などでも"), url))

    def test_board_copy_notice_preserves_user_posts(self):
        intro = "パリの掲示板トップ\n今月から近所に引っ越してきました。\n"
        footer = (
            "このサイトはパリ掲示板ではありません。\n"
            "現在、閲覧しているサイトはパリ掲示板を不正にコピーしています。\n"
            "サイトの安全性については責任を負えません。\n"
            "公式サイトから閲覧していただくことをお勧めします。\n"
        )
        cue = "forum-copy-notice-after-discussion"
        url = "https://example.com/fra/par/thread/job/view/57121/"
        text = intro + footer
        self.assertEqual(page_findings(text, url)[cue], [(len(intro), len(text))])
        self.assertNotIn(cue, page_findings(text.replace("はパリ掲示板を", "は他社掲示板を"), url))

    def test_personalized_result_placeholders_require_a_sales_pitch(self):
        text = ("今日の占い[占い結果テーブル]\n私の名前は「[あなたの名前]」。\n"
                "お相手の生年月日は「[相手の生年月日]」。\n"
                "鑑定結果を最後まで読んでくださり、ありがとうございます。\n"
                "詳しい鑑定を初回無料でプレゼントします。\n今すぐ鑑定結果を受け取ってください。")
        url = "https://example.com/summer-reading-result2/"
        cue = "personalized-reading-result-with-unexpanded-subject-fields"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("初回無料でプレゼント", "後日送付"), url))
        self.assertNotIn(cue, page_findings(text, "https://example.com/example-template/"))

    def test_testimonial_clone_requires_multiple_shared_sentences_in_adjacent_profiles(self):
        labels = [f"年齢：{34+i}歳\n性別：女性\n在住：福岡県\n" for i in range(6)]
        repeated = "新しい型も使いやすくてとても助かっています。以前から台所では欠かせない道具になっています。"
        sequence = [repeated, repeated, "定期購入でお得でした。", "今も毎朝使います。", "よかったです。", "友達も買いました。"]
        text = "\n".join(label + body for label, body in zip(labels, sequence, strict=True))
        cue = "testimonials-with-consecutive-statements-copied-between-customer-identities"
        url = "https://example.com/reviews/another-product/"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace(repeated, "また利用します。", 1), url))

    def test_cached_forum_republication_requires_nested_navigation(self):
        title = "陶芸体験教室に行ったので参加者が質問に答える"
        text = f"{title}back ▼\n{title}\n続き・詳細・画像をみる\n"
        text += "".join(f"{i}：\n窯の温度を先生に聞きました。\n" for i in range(1, 12))
        text += "コメント一覧\n人気サイト更新情報\n人気記事ランキング\n続き・詳細・画像をみる\n"
        url = "https://example.jp/cache_log/201910/4414.html"
        cue = "cached-forum-reprint-with-duplicated-teaser-and-two-comment-structures"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text, "https://forum.example.org/thread/701"))
        self.assertNotIn(cue, page_findings(text.replace("人気記事ランキング", ""), url))

    def test_hotel_template_preserves_fully_written_accommodation_copy(self):
        text = ("ホテル南風では24時間対応の受付とシャトルが使えます。\n"
                "インターネットアクセスは無料です。\n"
                "荷物保管室と無料駐車場は空港までわずかな時間です。\n"
                "売店は近くの辺にあります。\n電車で簡単に行けます。\n"
                "一般的に\n長所\n短所\nから\n60ドル\n")
        url = "https://example.org/"
        cue = "localized-hotel-card-with-empty-opinion-slots-and-malformed-prose"
        self.assertIn(cue, page_findings(text, url))
        edited = text.replace("空港までわずかな時間です", "建物の西側にあります")
        self.assertNotIn(cue, page_findings(edited.replace("近くの辺", "駅の近く"), url))
        self.assertNotIn(cue, page_findings(text.replace("長所\n短所\n", "長所を紹介します。\n"), url))

    def test_mismatched_news_reaction_marker_only_targets_detached_suffix(self):
        article = (
            "パートナーとの結婚式を地域の人たちが祝福しました。\n"
            "〈編集部が取材した写真を後日公開します〉\n"
            "<引用元:https://press.example.org/news/32>\n"
        )
        tail = ("ネットの声\n名前が似ているから嫌だ\n遠目で間違われないかな\n"
                "今更売名する必要はないと思う\n誰だっけ、映画に出てた？\n"
                + "誰が撮った写真なのだろう。\n" * 12)
        cue = "unrelated-reaction-snippets-after-reprinted-news"
        url = "https://example.org/2020/02/26/ordinary-shared-news/"
        self.assertEqual(page_findings(article + tail, url)[cue], [(len(article), len(article + tail))])
        focused = "ネットの声\n" + "おめでとう。いい式ですね。\n" * 18
        self.assertNotIn(cue, page_findings(article + focused, url))

    def test_catalog_rank_archive_requires_empty_product_headers(self):
        description = ("[対象年齢] 十歳以上\n[材質] 紙\n[製造国] 日本\n[セット内容] 短冊\n"
                       "カテゴリ別売り上げランキング情報\n玩具 > カテゴリー別 > 紙製品 > 第2位\n")
        text = "".join(f"|{i}||\n{description}" for i in range(1, 12))
        url = "https://example.jp/catalog/keywords/spring.html"
        cue = "unnamed-ranked-catalog-excerpts-with-repeated-marketplace-taxonomy"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings("|商品名||カード|\n" + text, url))

    def test_archive_keywords_require_repeated_incompatible_appends(self):
        text = (
            "今日は散歩で公園を一周してきました。ミュゼ 腕 回数\n"
            "駅前のパン屋さんが移転しました。カードローン 返済 安い\n"
            "先週鍵の修理をお願いしました。ハイジニーナ 人気 ランキング\n"
        )
        url = "https://example.org/archives/old/"
        cue = "multi-topic-blog-archive-with-detached-search-queries"
        self.assertIn(cue, page_findings(text, url))
        split = text.replace("。ミュ", "。\nミュ").replace("。カード", "。\nカード")
        self.assertNotIn(cue, page_findings(split, url))

    def test_video_transcript_mirror_preserves_original_and_attributed_report(self):
        text = ("沿岸の空港で新しい展望台が公開されました|ANNnewsCH\n"
                "地元の観光協会によると、土曜日の一般公開は初めてです。\n"
                "▼テレビ局の公式サイト\n▼チャンネル登録をお願いします\n"
                "▼映像提供はこちらから\n▼情報提供はこちらへ")
        url = "https://clips.example.com/2018/02/13/post-19/"
        cue = "video-news-transcript-mirror-with-broadcaster-prompts"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text + "\n引用元：元の放送局", url))
        self.assertNotIn(cue, page_findings(text, "https://news.tv-asahi.co.jp/2018/02/13/post-19/"))

    def test_wildlife_translation_checks_conflicting_species_in_two_places(self):
        text = ("目次\n放鳥された海鳥の姿を記録します。くちばしの形や翼を広げたときの幅を測ります。\n"
                "バンクーバーで小さなオオヤマネコが確認されました。\nカワウソのくちばしの色を記録します。\n")
        url = "https://digest.example.org/ja/seabird-report"
        cue = "localized-wildlife-article-with-cross-species-translation-errors"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("カワウソのくちばし", "カワセミのくちばし"), url))

    def test_generic_dog_training_template_allows_local_provider_information(self):
        text = (
            "東久留米市内で初めて通う犬のしつけ教室ならココ！\n"
            "東久留米市の犬のしつけ教室に通うのが難しくても、練習できます。\n"
            "東久留米市の犬のしつけ教室で教わるまでもなく毎日散歩しましょう。\n"
            "東久留米市の犬のしつけ教室のトレーナーがよく言うことです。\n"
            "東久留米市の犬のしつけ教室で教える吠え癖対策を紹介します。\n"
            "東久留米市の犬のしつけ教室からの情報です。"
        )
        cue = "municipality-keyword-in-generic-dog-training-sentences"
        url = "https://example.com/674.html"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text + "\n教室名　ドッグスクール", url))

    def test_reposted_qa_uses_both_empty_age_and_detached_question_previews(self):
        text = ("注目ランキング\n新着記事一覧\n関連するカテゴリー\n暮らしの相談いろいろ-：-歳\n"
                "記事へのコメント\n次回のコメントで使用するためブラウザーに情報を保存する。\n"
                + "家でできることを相談してみても大丈夫でしょうか？\n"
                  "家の外だとできるのですが、家の中では一人だとまだ難しいこともあり…\n" * 3)
        cue = "qa-repost-with-empty-age-and-mismatched-question-excerpts"
        url = "https://example.com/posts/674/"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("-：-歳", "42歳"), url))

    def test_detective_fee_template_leaves_local_description_outside_its_span(self):
        intro = ("小矢部市の探偵事務所案内\n小矢部市メモ\n"
                 "駅の北側には地元の人が利用する図書館があります。\n"
                 "小矢部市の探偵事務所相談窓口\n")
        fees = ("小矢部市の探偵料金について\n依頼料が異なる理由\n"
                "調査を行うスタッフ。車両や機材。調査にかける日数。依頼内容の難易度。\n"
                "料金事例\n調査の難易度・期間によって金額が変わります。\n"
                "料金表ではありませんので見積りをご希望の方はお問い合わせください。\n")
        ending = "探偵事務所について\n小矢部市調査データ\n市の保育所を紹介します。"
        url = "https://example.org/office/tantei-office-oyabe.html"
        cue = "standardized-fee-copy-inside-municipality-detective-guide"
        self.assertEqual(page_findings(intro + fees + ending, url)[cue],
                         [(len(intro), len(intro + fees))])
        self.assertNotIn(cue, page_findings(fees + ending, url))

    def test_corrupt_retail_reviews_require_a_batched_timestamp_sequence(self):
        text = ("価格：￥\n12,000 円(税込)\n"
                "一部の部屋では外観は大気上です。\n2021-06-20 11:22:28\n"
                "社長は大気を直接に送ってくれました。\n2021-06-20 11:22:27\n"
                "別の人は価格は泥棒より高いと言いました。\n2021-06-20 11:22:26")
        cue = "localized-retail-card-with-batched-timestamps-and-corrupted-reviews"
        url = "https://example.org/goods/94618.html"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text.replace("11:22:27", "11:20:10"), url))

    def test_numbered_feed_preserves_explicitly_attributed_comment_lists(self):
        text = ("【大会】話題を集めた模様\n芝居界まとめ速報\n"
                + "これが吉と出るといいんだけれどね\n" * 10)
        url = "https://example.net/rss/8469305/"
        cue = "short-repost-feed-without-article-or-post-boundaries"
        self.assertIn(cue, page_findings(text, url))
        self.assertNotIn(cue, page_findings(text + "出典：イベント掲示板\n", url))
        self.assertNotIn(cue, page_findings(text, "https://example.net/review/8469305/"))

    def test_dated_reactions_leave_article_and_source_link_available(self):
        intro = ("2020年10月17日 12:40\n新版リリースのお知らせ\n"
                 "全国の利用者に新しい機能を提供することが発表されました。"
                 "これまでに寄せられた要望もふまえて、順次対応する予定です。"
                 "運営委員会は来週にも詳細を説明します。\n"
                 "https://press.example.org/story/45\n")
        replies = "ニュースへの反応\n" + "どこから申し込めばいいのかな\n" * 12 + "みんなの声"
        cue = "dated-news-excerpt-with-anonymous-reaction-block"
        url = "https://news.example.org/78652"
        self.assertEqual(page_findings(intro + replies, url)[cue], [(len(intro), len(intro + replies))])
        self.assertNotIn(cue, page_findings(intro + replies.removesuffix("みんなの声"), url))

    def test_coexisting_exam_patterns_keep_separate_labels(self):
        text = ("そう言って彼は名前を呼んだ。MB-230試験問題。話してMB-230試験問題の途中です。"
                "名前でhttps://example.org/acme.htmlす。")
        marks = page_findings(text, "https://example.net/a")
        self.assertTrue({"exam-code-in-word", "link-in-word", "exam-ad-in-story"} <= marks.keys())

    def test_fortune_requires_the_assembled_people_objects_and_places_section(self):
        overview = ("天格20画\n人格15画\n地格6画\n外格11画\n"
                    "以下では年齢ごとの傾向を説明します。\n")
        compatibility = ("- 吉運の相性\n- 凶運の相性\n"
                         "- 人\n- のんびりした人\n- 元気な人\n"
                         "- 物\n- 安価な鉛筆\n- 透明な手袋\n"
                         "- 場所\n- 明るい展望台\n- 古い停留所\n- 名言・格言\n")
        ages = "".join(f"- {age}代から{age + 10}代の吉凶\n"
                       + "この時期は、無理をせずに普段の生活に集中すると良いでしょう。\n" * 9
                       for age in (10, 20, 30))
        url = "https://example.org/event01/?l_name=last&f_name=first"
        cue = "generated-name-fortune-with-unrelated-random-compatibility-objects"
        self.assertIn(cue, page_findings(overview + compatibility + ages, url))
        self.assertNotIn(cue, page_findings(overview + ages, url))

    def test_recruiting_specialist_requires_multiple_distinct_place_slots(self):
        body = ("日払いの仕事と空き状況を案内します。デリヘルの女性パート向けに、"
                "託児所と短時間勤務についても案内しています。\n") * 15
        tags = "検索タグ\n募集,求人,未経験,高級,短期間,高級,短期間,採用\n"
        listings = "".join(f"このサイトは{town}の女性に対する高収入情報\n"
                           for town in ("北町", "南町", "東町", "西町"))
        url = "https://example.org/archives/123461"
        cue = "place-swapped-recruiting-solicitations-with-keyword-padding"
        self.assertIn(cue, page_findings(body + tags + listings, url))
        self.assertNotIn(cue, page_findings(body + tags + listings.replace("北町", "南町"), url))

    def test_keyword_results_with_editorial_material_stay_eligible(self):
        query_page = ("サービスとは？\n仕事の進め方に関する情報を提供します。\n"
                      "「会計 講座」に関する新着セミナー\n"
                      "「会計 講座」に関連するキーワード\n注目キーワード一覧\n")
        query_page += "".join(f"- 入門用のソフトウェア 項目{n}\n" for n in range(8))
        query_page += "サービスとは？\nほかの記事も公開しています。\n"
        url = "https://example.org/kw/accounting/"
        cue = "keyword-results-with-detached-search-term-list-and-no-answer"
        self.assertIn(cue, page_findings(query_page, url))
        self.assertNotIn(cue, page_findings(query_page + "「会計 講座」に関する記事情報\n", url))

    def test_confirmatory_draw_excludes_hosts_and_template_peers_before_capping_groups(self):
        with TemporaryDirectory() as directory:
            frame = Path(directory)

            def save(name, value):
                path = frame / name
                path.write_text(json.dumps(value), encoding="utf-8")
                return path

            frozen = {"revision": "fixed"}
            save("frozen.json", frozen)
            save("receipt.json", {"frozen": frozen})
            save("structural-changes.json", {"affected": {}})
            save("discovery-pairs.json", [{
                "a": {"row": 10, "host": "www.excluded.example"},
                "b": {"row": 1, "host": "peer.example"},
                "witnesses": [],
            }])
            pages = [{"row": row, "entries": [[0, 4]], "record": {
                "url": f"https://{host}/{row}", "text": "一文目。", "dump": "test-dump",
            }} for row, host in enumerate(("peer.example", "first.example", "first.example", "second.example"), 1)]
            save("outcomes.json", {str(page["row"]): {"entries": page["entries"]} for page in pages})
            with gzip.open(frame / "scan-000-0000.json.gz", "wt", encoding="utf-8") as stream:
                json.dump({"pages": pages}, stream)
            reference = save("references.json", {"revision": "fixed", "pages": []})
            scopes = save("scopes.json", {"revision": "fixed", "scopes": []})
            sample = draw(frame, 2, 20, reference, scopes,
                          exclude_hosts={"excluded.example"}, max_per_group=1)
        self.assertNotIn(1, {case["row"] for case in sample["cases"]})
        self.assertIn(4, {case["row"] for case in sample["cases"]})
        self.assertEqual(len({case["group"] for case in sample["cases"]}), 2)


if __name__ == "__main__":
    unittest.main()
