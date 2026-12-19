from collections import Counter
from contextlib import ExitStack
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import body_length
import body_coherence
import body_selection
import fluency_gate
from passage_methods import source_fragments
import quality_models
import quality_passages
import quality_policy
import semantic_spam_study


def dialogue(center):
    return "先生が笑って答えました。\n「" + center + "」\n僕も笑って答えました。"


def cheap_selector():
    return quality_policy.QualitySelector(SimpleNamespace(matches=lambda *args: False),
                                          SimpleNamespace(flags=lambda *args: False))


class QualityOnlyTest(unittest.TestCase):
    def test_interword_spaces_omit_one_sentence_or_the_entire_document(self):
        clean = "申請するとエラー メッセージが表示されます。"
        split_once = "着用した際のシル エットを確認してください。"
        split_twice = "腰周りにはパッチポケッ トをデザインしました。"
        selector = cheap_selector()
        for sentences, expected, stage in (
            ((clean, split_once), [clean], "interword_space_sentence"),
            ((clean, split_once, split_twice), [], "interword_space_document"),
        ):
            with self.subTest(sentences=sentences):
                text = "\n".join(sentences)
                counts = Counter()
                actual = selector.candidates({"text": text}, 1, counts=counts)
                self.assertEqual([e.recover(text) for e in actual], expected)
                self.assertEqual(counts[stage], len(sentences) - len(expected))

    def test_interword_spaces_use_prepared_b_units(self):
        from interword_space import restores_word

        for sentence in ("売買さ れる商品です。", "交換し　ても同じです。",
                         "誰が持っているかわか るようにします。", "な っています。"):
            with self.subTest(sentence=sentence):
                self.assertTrue(restores_word(sentence))
        for sentence in ("再度自由 に使えます。", "エラー メッセージを確認します。", "Yahoo! JAPANです。"):
            with self.subTest(sentence=sentence):
                self.assertFalse(restores_word(sentence))

    def test_brand_punctuation_preserves_source_fragments_and_offsets(self):
        text = ("Yahoo! JAPANとYahoo! 知恵袋を開きました。Yahoo!のサービスです。\n"
                "Ｙａｈｏｏ！\nモー娘。の新曲です。モーニング娘。が出演しました。\n"
                "出演したのはモー娘。次は別のグループです。Yahoo!! 次へ進みます。")
        fragments = list(source_fragments(text))
        self.assertEqual([part.text for part in fragments], [
            "Yahoo! JAPANとYahoo! 知恵袋を開きました。", "Yahoo!のサービスです。", "Ｙａｈｏｏ！",
            "モー娘。の新曲です。", "モーニング娘。が出演しました。",
            "出演したのはモー娘。", "次は別のグループです。", "Yahoo!!", "次へ進みます。",
        ])
        self.assertTrue(all(text[part.start:part.end] == part.text for part in fragments))

    def test_sustained_classical_grammar_excludes_the_document(self):
        text = "\n".join((
            "その人は海の向こうから現れたりけり。",
            "天にはまだ星も輝かざりし時なり。",
            "長い道を越えて、その人はようやく里に出で來れり。",
            "これを見て人々は嬉しさのあまり喜び給へり。",
            "目の前のことを夢にやあらむと思ひけむ。",
            "庭の外には静かな水の流れがあった。",
        ))
        counts = Counter()
        self.assertEqual(cheap_selector().candidates({"text": text}, 1, counts=counts), [])
        self.assertGreater(counts["literary_document"], 0)
        self.assertEqual(counts["historical_sentence"], 0)
        self.assertEqual(counts["fragments"], sum(counts[stage] for stage in quality_policy.STAGES))

    def test_mixed_page_omits_historical_spelling_and_classical_quotes(self):
        modern = (
            "この地域では昔の記録を集めて新しい資料館を作りました。",
            "担当者によると公開の準備は順調に進んでいます。",
            "ところで、かに星雲はかに座にあらず。",
            "呼吸はずっと一定で、記録を続けても問題はありません。",
            "見学を希望する人は資料館に直接問い合わせてください。",
            "地域出身の國分さんも展示を見に来ていました。",
        )
        quote = "資料に「昔、ここに大きな池ありけり」と書いてありました。"
        old_kana = "この先は元の記録を読んでゐた人の説明です。"
        legal = "変更があつた事項及び変更の年月日を記入してください。"
        modern_quote = "担当者は「待ち時間にはもううんざりしています」と説明しました。"
        text = "\n".join((*modern[:2], quote, old_kana, legal, modern_quote, *modern[2:]))
        counts = Counter()
        entries = cheap_selector().candidates({"text": text}, 1, counts=counts)
        self.assertEqual([e.recover(text) for e in entries], [*modern[:2], modern_quote, *modern[2:]])
        self.assertEqual(counts["historical_sentence"], 3)
        self.assertEqual(counts["literary_document"], 0)

    def test_hangul_and_cyrillic_are_excluded_but_greek_is_eligible(self):
        for value in ("한", "ᄒ", "ﾻ", "Я", "ꙇ", "𞀰"):
            with self.subTest(value=value):
                page = quality_passages.Document(f"ここでは{value}という文字を使います。")
                self.assertFalse(page.candidates())
        self.assertEqual(quality_passages.Document("角度を表す変数にはθを使います。").candidates(), {0})

    def test_borderline_line_needs_two_independent_neighbors(self):
        first, last = "川辺に着きました。", "風が冷たくなってきました。"
        prose = "ここで少し休もうと思います"
        for text, expected in (
            ("\n".join((first, prose, last)), {0, 1, 2}),
            ("\n".join((first, prose, "橋の向こうに行きます", last)), {0, 3}),
            ("\n".join((first, "料金プラン", last)), {0, 2}),
            ("\n".join((first, "", prose, last)), {0, 2}),
        ):
            with self.subTest(text=text):
                self.assertEqual(quality_passages.Document(text).candidates(), expected)

    def test_punctuated_prose_passes_without_a_predicate_or_neighbors(self):
        text = "ネットも持ってきてないのでバレる前にボゴウ抜き!!"
        self.assertEqual(quality_passages.Document(text).candidates(), {0})

    def test_grammatical_laughter_ending_supports_neighboring_prose(self):
        text = "\n".join((
            "普通に新しくて綺麗！",
            "水回りもきれいで清潔です。",
            "エレベーターってヘブライ語でこう書くんだw",
            "エルサレムも写真も飾ってあった。",
            "今回朝食付きにした記憶なかったけど、0630からレストランでどうぞと言われた、よかった！",
            "ではもう日が暮れたけど、エルサレムの街に散策にいきましょう！！",
            "その25へ続く",
        ))
        page = quality_passages.Document(text)
        self.assertIn(page.surfaces.index("エルサレムも写真も飾ってあった。"), page.candidates())
        self.assertFalse(body_coherence._unpunctuated_is_supported(
            ("館内を散歩しました。", "エレベーター情報w", "朝食は広間で食べました。"), 1))

    def test_context_window_does_not_require_shared_vocabulary(self):
        text = "\n".join((
            "子どもの頃から空を眺めるのが好きでした。",
            "理科の先生が望遠鏡を持ってきました。",
            "その晩は土星の輪を初めて見ました。",
            "帰り道で友達とおしゃべりをしました。",
            "翌朝は寝坊して母に叱られました。",
        ))
        page = quality_passages.Document(text)
        self.assertIn(2, page.candidates())

    def test_read_more_marker_is_filtered_at_word_boundaries(self):
        prefix = "庭の草を取ってきれいにしました。\n"
        suffix = "\n庭の花もきれいに咲きました。"
        marker = "庭の手入れを始めることにしました…続きを見る"
        page = quality_passages.Document(prefix + marker + suffix)
        self.assertTrue(body_selection.INTERFACE.search(marker))
        self.assertFalse(any("続きを見る" in page.parts[i].text for i in page.candidates()))
        self.assertFalse(body_selection.INTERFACE.search("帰ったらドラマの続きを見ることにした。"))

    def test_literal_html_entity_filters_only_its_sentence(self):
        selector = cheap_selector()
        for entity in ("&nbsp;", "&#160;", "&#xA0;", "&amp;nbsp;", "&quot;"):
            with self.subTest(entity=entity):
                text = dialogue("今日は" + entity + "気持ちがいいですよね。")
                counts = Counter()
                entries = selector.candidates({"url": "https://example.test/article", "text": text}, 10, counts=counts)
                self.assertEqual(counts["html_entity"], 1)
                self.assertEqual([text[e.start:e.end] for e in entries],
                                 ["先生が笑って答えました。", "僕も笑って答えました。"])
        text = dialogue("研究所でA&Bの資料を読みました。")
        self.assertEqual(len(selector.candidates({"url": "https://example.test/article", "text": text}, 10)), 3)

    def test_javascript_notices_are_sentence_only(self):
        notices = (
            "JavaScriptを有効にしてください。",
            "現在JavaScriptが無効になっています。",
            "JavaScriptが無効です。",
            "すべての機能をご利用いただくためには、JavaScriptの設定を有効にしてください。",
            "javascript を有効にする必要があります。",
            "JavaScriptを有効にするとご利用いただけます。",
            "JavaScriptの設定が無効の場合は、Yahoo!知恵袋のすべての機能を利用することができません。",
            "JavaScriptを有効にする方法については「JavaScriptの設定方法」をご覧ください。",
        )
        for notice in notices:
            with self.subTest(notice=notice):
                self.assertTrue(body_selection.INTERFACE.search(notice))
                prose = ["昨日は新しい計算方法を試しました。", "今日はその結果を確認しました。"]
                doc = quality_passages.Document("\n".join([prose[0], notice, prose[1]]))
                self.assertEqual([doc.parts[i].text for i in sorted(doc.candidates())], prose)
        for text in ("JavaScriptを有効にすると描画が速くなります。",
                     "「JavaScriptを有効にしてください」と表示されました。",
                     "JavaScriptの設定を変更する方法を説明します。"):
            self.assertFalse(body_selection.INTERFACE.search(text))

    def test_page_prompts_leave_adjacent_prose_eligible(self):
        paragraphs = (
            "JavaScriptを有効にしてから、計算結果を比較しました。",
            "次の章ではロボットの制御方法を解説します。",
        )
        prompts = (
            "JavaScript を有効にしてご利用ください。",
            "の記事は有料サービスご契約者様限定記事です。",
            "契約すると続きをお読みいただけます。",
            "契約されている方は、画面右側にある各種ログインからログインください。",
            "Kindle 端末は必要ありません。",
            "無料アプリを入手するには、Eメールアドレスを入力してください。",
            "詳しくは以下のページをご覧ください。",
            "この記事が気に入ったら\nいいね！しよう\n新刊の最新情報をお届けします。\nTwitterでも最新記事をチェック！",
            "この記事の編集者は以下の記事もオススメしています\n地方活性パンダづくし！\n地方活性新しい公園へ！",
        )
        document = quality_passages.Document("\n".join((*paragraphs, *prompts)))
        self.assertEqual([document.parts[i].text for i in sorted(document.candidates())], list(paragraphs))

    def test_clipped_market_opening_leaves_rest_of_article(self):
        fragment = "7995.60ドル、ナスダックは上昇して取引を終えた。"
        complete = "全市場では規模の大きい企業に買いが集まった。"
        document = quality_passages.Document(f"{fragment}\n{complete}")
        self.assertEqual([document.parts[i].text for i in sorted(document.candidates())], [complete])
        self.assertEqual(quality_passages.Document("7995.60ドルを支払った記録が残っている。").candidates(), {0})

    def test_nominal_endings_can_support_body_prose(self):
        for text in (
            "そこで、手を貸してくれたのがＡさんという派遣エンジニア。",
            "32分にグロスのクロスを合わせるも枠外。",
        ):
            with self.subTest(text=text):
                part = next(source_fragments(text))
                self.assertTrue(body_selection._signal(part, (), True, False).body)
        for text in ("プロジェクト管理の基本。", "最新の開発は、AmazonInc。"):
            with self.subTest(text=text):
                part = next(source_fragments(text))
                self.assertFalse(body_selection._signal(part, (), True, False).body)

    def test_trailing_kaomoji_can_preserve_a_complete_supported_sentence(self):
        prefix = "庭の草を取ってきれいにしました。\n"
        suffix = "\n庭の花もきれいに咲きました。"
        center = "おかげで庭の手入れが楽になりました(^^)"
        text = prefix + center + suffix
        entries = cheap_selector().candidates({"text": text}, 1)
        self.assertIn((len(prefix), len(prefix) + len(center)),
                      {(entry.start, entry.end) for entry in entries})
        self.assertFalse(quality_passages.Document(center).candidates())
        for incomplete in ("庭の手入れをするため(^^)", "というのを教えて欲しいです(^^)", "受付時間（午前中）", "(^^)"):
            document = quality_passages.Document(prefix + incomplete + suffix)
            self.assertNotIn(1, document.candidates())

    def test_excluded_domains_are_filtered_in_quality_only_selection(self):
        selector = cheap_selector()
        text = dialogue("今日は気持ちがいいですよね。")
        for domain in (
            "akefallstrom.se", "become.co.jp", "beginner-husband.com", "blackpurlbda.com",
            "cnbloggercon.org", "edu-nv.ru", "ferihaindia.com", "flisolsaopaulo.org",
            "hybea.jp", "isansouzoku.co", "jessieknadler.com", "kerilea.net", "know-are.com",
            "marinelacoste.com", "mate-bulic.com", "passionfitlife.com", "placehub.co",
            "pre-ventfeeders.com", "project-tina.com", "royalty-free-photography.com", "type.jp",
        ):
            with self.subTest(domain=domain):
                counts = Counter()
                self.assertEqual(selector.candidates({"url": f"https://{domain}/article", "text": text},
                                                     10, counts=counts), [])
                self.assertEqual(counts, {"fragments": 3, "corpus_source_exclusion": 3})
                self.assertTrue(selector.candidates({"url": f"https://{domain}.example.org/article",
                                                     "text": text}, 10))
                self.assertFalse(selector.candidates({"url": f"https://archive.{domain}/article",
                                                      "text": text}, 10))

    def test_affiliate_exclusions_are_bounded_to_reviewed_url_scopes(self):
        excluded = (
            "https://動画フル.biz/映画", "http://www.xn--sdk1b204no02a.biz/2016/11",
            "https://www.greenkeiba.info/site/chumoku/", "http://greenkeiba.info/site",
            "https://orientacionemprendedores.com/entry%30012.html?ref=search",
            "https://www.grentoria.jp/1234/", "https://grentoria.jp/1234",
            "https://www.accespourtous.org/senrigan-uranaishi/016.html",
            "https://www.waverunner-fan.com/%E8%A8%B3%E3%81%82%E3%82%8A/?src=archive",
            "https://j2tiae97jxi.hatenadiary.com/entry/2020/01/01",
            "https://rnec6djredyplola37otu.hatenablog.com/entry/2020/01/01",
            "https://vrfqcxpy.seesaa.net/article/483963432.html",
            "https://wsiraga.hatenadiary.jp/entry/2017/07/15/140924",
            "https://msohm.s98.xrea.com/?p=2665",
            "https://tpb3.onlinepokiesoz.com/reviews/メタルカジノ",
            "https://d-age.jp/素股サンプルについて/",
            "http://apbkp.s98.xrea.com/?p=4412",
            "https://staging.jazz.com.pk/h928e95892/",
            "https://asobi-manabi.jp/category/静岡県/",
            "https://crystalcruises-japan.com/cat-public/433.php",
            "https://xn--n8jnxa5yvindwf5mh049ajpsf.humanhairwigsstore.com/articles/test",
            "https://ishii-dental.net/2019/12/25/フィナステリド発毛について/",
            "https://bay.uijin.com/test.html",
            "https://bcvvw.s98.xrea.com/?p=66",
            "https://tokyo-outlaws.org/cat-knowledge/beginner-beginners-bonus-in-macau-147.php",
            "https://es.fiebfoundation.org/rfsjfborium/590/",
            "http://kato-souken.jp/Arthrogastra/aphotic283902.html",
            "http://kaitori-watch.com/p-mie/津市/安濃町大塚.html",
            "https://hk.search.yahoo.com/mobile/s?p=鉄道",
            "https://deliichi.jp/store.php?id=439",
            "https://shingakunet.com/searchList",
            "https://www.shingakunet.com/searchList/ql_kd010/?af=2",
            "https://hokusho-fudousan.jp/story/iwamizawa/sell-the-house-you-live-in-now/",
            "https://www.hokusho-fudousan.jp/story/otaru/example/",
            "https://post.nghiatu.com/ja/post/example/123",
            "https://sites.mixh.jp/post25240",
        )
        eligible = (
            "https://動画フル.biz.example.org/映画", "https://greenkeiba.info/site-map/",
            "https://blog.greenkeiba.info/site/chumoku/", "https://orientacionemprendedores.com/entry12345.html",
            "https://orientacionemprendedores.com/about/entry0012.html", "https://grentoria.jp/category/1234/",
            "https://grentoria.jp/1234/details", "https://accespourtous.org/senrigan-uranaishi-guide/",
            "https://www.waverunner-fan.com/event_infomation/",
            "https://reader.hatenadiary.com/entry/2020/01/01",
            "https://reader.hatenablog.com/entry/2020/01/01",
            "https://reader.seesaa.net/article/483963432.html",
            "https://reader.hatenadiary.jp/entry/2017/07/15/140924",
            "https://reader.s98.xrea.com/?p=2665",
            "https://d-age.jp/archives/events/",
            "https://notonlinepokiesoz.com/reviews/メタルカジノ",
            "https://jazz.com.pk/",
            "https://shop.jazz.com.pk/articles/",
            "https://asobi-manabi.jp/category/研究報告/",
            "https://crystalcruises-japan.com/guide/433.php",
            "https://kanelbread.jp/bread/",
            "https://ishii-dental.net/guide/",
            "https://ordinary.uijin.com/test.html",
            "https://tokyo-outlaws.org/cat-knowledgeable/archives/",
            "https://tokyo-outlaws.org/archives/2009/",
            "https://betty.jp/ordinary-account/",
            "https://missuniversejapan.com/archives/",
            "https://nttprov.go.id/arsip/",
            "https://kato-souken.jp/about_site/about_site.html",
            "https://kaitori-watch.com/kottoukaitori/",
            "https://shingakunet.com/gakko/SC005637/sensei/",
            "https://shingakunet.com/searchListing/",
            "https://hokusho-fudousan.jp/column/mortgage/",
            "https://example.org/story/iwamizawa/sell-the-house-you-live-in-now/",
            "https://example.org/ja/post/example/123",
            "https://hk.news.yahoo.com/example",
            "https://deliichi.jp/girl.php?id=123",
            "https://other.mixh.jp/post25240",
        )
        selector = cheap_selector()
        text = dialogue("今日は気持ちがいいですよね。")
        for url in excluded:
            with self.subTest(url=url):
                self.assertEqual(selector.candidates({"url": url, "text": text}, 10), [])
        for url in eligible:
            with self.subTest(url=url):
                self.assertTrue(selector.candidates({"url": url, "text": text}, 10))

    def test_latin_prose_filters_bilingual_pages_but_keeps_names_and_acronyms(self):
        selector = cheap_selector()
        japanese = dialogue("AI4QAの説明ではMP3,AAC,OGG,FLAC,ALAC,TAKにも触れました。")
        counts = Counter()
        self.assertTrue(selector.candidates({"text": japanese}, 10, counts=counts))
        self.assertEqual(counts["latin_prose"], 0)

        lesson = (japanese + "\n\n¿Podría decirme cómo puedo llegar hasta la estación principal antes de que salga el primer tren de la mañana?\n"
                  "Ｉ ａｍ ｓｕｒｅ ｔｈａｔ ｙｏｕ ｗｉｌｌ ｆｉｎｄ ｔｈｅ ｃｏｒｒｅｃｔ ｔｒａｉｎ．")
        counts = Counter()
        self.assertFalse(selector.candidates({"text": lesson}, 11, counts=counts))
        self.assertGreater(counts["latin_prose"], 0)

    def test_four_latin_words_are_removed_without_dropping_nearby_japanese(self):
        keep = (
            "この会社はB to Bのサービスを提供しています。",
            "詳細はQ & Aで確認できます。",
            "それはOKです。",
        )
        omit = (
            "先生が選んだ曲は『You Are So Beautiful』でした。",
            "楽譜にはＹｏｕ　Ａｒｅ　Ｓｏ　Ｂｅａｕｔｉｆｕｌと書いてあります。",
        )
        text = "\n".join((*keep, *omit))
        counts = Counter()
        entries = cheap_selector().candidates({"text": text}, 10, counts=counts)
        self.assertEqual([text[e.start:e.end] for e in entries], list(keep))
        self.assertEqual(counts["latin_prose"], len(omit))

    def test_topics_identity_address_and_support_do_not_screen_selection(self):
        selector = cheap_selector()
        for phrase in ("今日は気持ちがいいですよね。", "私は不妊治療を受けています。", "父が逮捕されたんですよね。",
                       "私は昨日、病院を退院したんですよね。", "私は昨日から架空市青空町一丁目に住んでいるんですよね。"):
            text = dialogue(phrase)
            with self.subTest(phrase=phrase):
                entries = selector.candidates({"text": text}, 30)
                self.assertEqual([e.recover(text) for e in entries], text.splitlines())
        sensitive_neighbor = "私は不妊治療を受けています。\n「そうですよね。」\n僕も笑って答えました。"
        self.assertEqual([e.recover(sensitive_neighbor) for e in selector.candidates({"text":sensitive_neighbor},1)],
                         sensitive_neighbor.splitlines())

    def test_no_historical_privacy_callbacks_in_ordinary_selection(self):
        targets = ["privacy_screen.private_spans", "privacy_context.withheld_fragment_indices",
                   "body_selection.private_spans", "body_coherence.withheld_fragment_indices",
                   "body_recovery.withheld_fragment_indices", "source_qualification.qualifies_source",
                   "refine_selection.final_source_hold", "precision_policy.PrecisionPolicy.privacy_hold",
                   "fluency_gate.withheld_fragment_indices", "semantic_spam_study.withheld_fragment_indices"]
        with ExitStack() as stack:
            for path in targets:
                stack.enter_context(patch(path, side_effect=AssertionError(path)))
            selector = cheap_selector()
            text = dialogue("私は不妊治療を受けています。")
            centers = selector.candidates({"text": text, "url": "https://["}, 0)
            self.assertEqual(len(centers), 3)
            parts = list(source_fragments(text))
            self.assertIn(1, [i for i, _ in quality_models.fluency_lines(parts)])
            self.assertTrue(any("不妊治療" in s for s in quality_models.campaign_windows(parts)))

    def test_all_eligible_topic_candidates_survive_without_a_document_cap(self):
        centers = ("そうですよね。", "私は不妊治療を受けています。", "父が逮捕されたんですよね。",
                   "私もそう思うんですよね。", "これは春の本ですよね。")
        left = ("先生が笑って答えました。", "校長が静かに尋ねました。", "息を吸ってそう答えました。",
                "窓の向こうから声が届きました。", "友人がこちらで頷きました。")
        right = ("僕も笑って答えました。", "一同が静かに聞いていました。", "祖母がゆっくり返事をしました。",
                 "部屋の奥で小さな声が聞こえました。", "少年はすぐに口を開きました。")
        paragraphs = [a + "\n「" + s + "」\n" + b for a,s,b in zip(left, centers, right, strict=True)]
        text = "\n\n".join(paragraphs)
        page = quality_passages.Document(text)
        initial = sorted((page.parts[i].start, page.parts[i].end) for i in page.candidates())
        self.assertEqual(len(initial), 15)
        selector = cheap_selector()
        results = set()
        for row in range(12):
            counts = Counter()
            entries = selector.candidates({"text": text}, row, counts=counts)
            self.assertEqual([(e.start,e.end) for e in entries], initial)
            results.update(e.recover(text) for e in entries)
        self.assertEqual(len(results), 15)

    def test_source_spans_and_model_inputs_match_legacy_on_visible_controls(self):
        phrases = ["今日は図書館に新しい本が届きました。","公園を散歩すると、小さな木の実を見つけました。",
                   "「そうですよね。」","操作を続けるにはボタンを押してください。"]
        for chosen in product(range(4), repeat=3):
            text = "\n".join([phrases[0], *(phrases[i] for i in chosen), phrases[1]])
            page = quality_passages.Document(text)
            previous_parts, _ = body_length.evaluate_document(text)
            self.assertEqual(page.parts, previous_parts)
            self.assertEqual(quality_models.fluency_lines(page.parts), fluency_gate.passages(text))
            self.assertEqual(quality_models.campaign_windows(page.parts), [w[2] for w in semantic_spam_study.windows(text)])

    def test_nav_still_drops_and_registered_independent_layout_rules_still_apply(self):
        from directory_boilerplate import listing_shape
        from line_wrap_candidate import flags
        self.assertFalse(cheap_selector().candidates({"text":"TOP\n人気のコメント(10)\nNEXT"}, 3))
        self.assertTrue(listing_shape("電話番号\n住所\n発注先業者データベースで相見積もり"))
        self.assertFalse(listing_shape("電話番号\n住所"))
        self.assertTrue(flags("次の水曜日の担当は", "\n", "受付で来客を案内する予定です。"))


if __name__ == "__main__":
    unittest.main()
