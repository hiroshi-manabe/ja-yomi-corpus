from collections import Counter
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import quality_policy

import select_documents as select
from word_salad_filter import WordSaladFilter, text_reason


class LocalSelectionTest(unittest.TestCase):
    def setUp(self):
        # Most cases isolate a filter stage using one-sentence fixtures.
        self.minimum = patch("quality_policy.MINIMUM_SENTENCES_PER_DOCUMENT", 1)
        self.minimum.start()
        self.addCleanup(self.minimum.stop)

    def test_document_id_stability_and_source_identity(self):
        local = {"id": "alpha", "text": ""}
        source = {"id": "beta", "fineweb2_row": 0, "text": "", "url": "https://example.org"}
        rows = select.checked_documents([local, source])
        self.assertEqual(rows, list(reversed(select.checked_documents([source, local]))))
        self.assertGreaterEqual(rows[0][0], 1 << 63)
        self.assertEqual(rows[1][0], 0)
        for docs in ([local, local], [source, dict(source, id="other")],
                     [dict(source, fineweb2_row=True)], [dict(source, fineweb2_row=-1)],
                     [dict(local, text=3)]):
            with self.assertRaises(ValueError):
                select.checked_documents(docs)

    def test_existing_context_rank_and_counts_on_duplicate_sources(self):
        dialogue = "先生が笑って答えました。\n「そうですよね。」\n僕も笑って答えました。"
        test_docs = [{"id": str(i), "text": dialogue} for i in range(5)]
        selector = quality_policy.QualitySelector(SimpleNamespace(matches=lambda *args: False),
                                                 SimpleNamespace(flags=lambda *args: False))
        with patch("quality_policy.load_quality_selector", return_value=selector):
            chosen, counts = select.select_documents(test_docs, ".")
            back, _ = select.select_documents(list(reversed(test_docs)), ".")
        self.assertEqual(len(chosen), 9)
        coordinates = lambda rows: {(s["id"], s["start"], s["end"]) for s in rows}
        self.assertEqual(coordinates(chosen), coordinates(back))
        self.assertTrue(all(dialogue[s["start"]:s["end"]] == s["text"] for s in chosen))
        self.assertEqual(Counter(s["text"] for s in chosen), Counter(dict.fromkeys(dialogue.splitlines(), 3)))
        self.assertEqual(counts["omitted_by_stage"]["identical_surface_cap"], 6)
        self.assertEqual(counts["fragments"], sum(counts["omitted_by_stage"].values()) + counts["selected"])

    def test_empty_batch_has_no_model_or_source_dependency(self):
        selected, counts = select.select_documents([], ".")
        self.assertEqual(selected, [])
        self.assertEqual(counts["selected"], 0)

    def test_joined_token_rejects_whole_document_before_window_selection(self):
        from passage_methods import source_fragments

        clean = "先生が説明してくれました。\n詳しい資料も受け取りました。"
        wrapped = clean + "\n参考資料を一生懸\n命に書き写していた。"
        control = clean + "\nノウ\nハウ"
        docs = [{"id": "wrapped", "text": wrapped}, {"id": "control", "text": control}]
        selector = quality_policy.QualitySelector(SimpleNamespace(matches=lambda *args: False),
                                                 SimpleNamespace(flags=lambda *args: False))
        with patch("quality_policy.load_quality_selector", return_value=selector):
            selected, summary = select.select_documents(docs, ".", document_window=True)
        self.assertEqual({row["id"] for row in selected}, {"control"})
        self.assertEqual(summary["omitted_by_stage"]["document_line_wrap"], len(list(source_fragments(wrapped))))

    def test_document_window_samples_eligible_order_and_reconciles_counts(self):
        from passage_methods import source_fragments

        places = "旭川 札幌 函館 青森 盛岡 仙台 秋田 山形 福島 水戸 宇都宮 前橋 浦和 千葉 新宿 横浜 新潟 富山 金沢 福井 甲府 長野 岐阜 静岡 名古屋 津 大津 京都 大阪 神戸".split()
        lines = [f"{place}で講習会を開催しました。" for place in places]
        docs = [{"id": "long", "text": "\n".join(lines)},
                {"id": "short", "text": "明日は図書館に行く予定です。"}]

        def passing_candidates(record, row, *, counts):
            for fragment in source_fragments(record["text"]):
                counts["fragments"] += 1
                yield SimpleNamespace(row=row, start=fragment.start, end=fragment.end, digest=fragment.text)

        selector = SimpleNamespace(candidates=passing_candidates)
        with patch("quality_policy.load_quality_selector", return_value=selector):
            full, _ = select.select_documents(docs, ".")
            chosen, counts = select.select_documents(docs, ".", document_window=True)
            reordered, _ = select.select_documents(list(reversed(docs)), ".", document_window=True)
        self.assertEqual(len(full), 31)
        self.assertEqual(len(chosen), 21)
        self.assertEqual(counts["omitted_by_stage"]["document_window"], 10)
        self.assertEqual(counts["fragments"], sum(counts["omitted_by_stage"].values()) + len(chosen))
        long = [row for row in chosen if row["id"] == "long"]
        start = full.index(long[0])
        self.assertEqual(long, full[start:start + 20])
        self.assertEqual(sorted(chosen, key=lambda row: (row["id"], row["start"])),
                         sorted(reordered, key=lambda row: (row["id"], row["start"])))

    def test_corpus_source_scopes_are_excluded_before_spam_screening(self):
        docs = [{"id": str(i), "url": url, "text": "本文です。"} for i, url in enumerate((
            "https://www.placehub.co./places/1", "http://PLACEHUB.CO/lists/2?ref=3",
            "https://media.placehub.co/articles/3",
            "https://hybea.jp/h2matome/", "https://img.hybea.jp/uvcare/image-17/",
            "https://become.co.jp/food/", "https://www.beginner-husband.com/onepiece-netabare",
            "https://www.marinelacoste.com/",
            "https://動画フル.biz/movie", "https://greenkeiba.info/site/",
            "http://www.ds2.edu-nv.ru/entry/top-w510myw98.page",
            "http://mvs6.mate-bulic.com/articles/example",
        ))]
        with (patch("quality_policy.load_quality_selector") as load,
              patch("select_documents.screen_documents", wraps=select.screen_documents) as screen):
            selected, summary = select.select_documents(docs, ".")
        load.assert_not_called()
        self.assertEqual(screen.call_args.args[0], [])
        self.assertEqual(selected, [])
        self.assertEqual(summary["documents_omitted_by_stage"], {"corpus_source_exclusion": len(docs)})
        self.assertEqual(summary["omitted_by_stage"]["corpus_source_exclusion"], len(docs))
        self.assertEqual(summary["publisher_blocklist"]["omitted_pages_by_scope"], {})

    def test_minimum_counts_only_sentences_that_survive_quality_checks(self):
        self.minimum.stop()
        lines = [
            "今日は図書館に行きました。", "公園で鳥を見ました。", "明日は手紙を出します。",
            "古い机を修理しました。", "玄関で靴を脱ぎました。", "新しい傘を買いました。",
        ]
        docs = [{"id": str(n), "text": "\n".join(lines[:n])} for n in (4, 5, 6)]

        def candidates(record, row, *, counts):
            from passage_methods import source_fragments
            from selection_manifest import Entry

            parts = list(source_fragments(record["text"]))
            counts["fragments"] += len(parts)
            return [Entry.from_text(row, p.start, p.end, record["text"]) for p in parts]

        with patch("quality_policy.load_quality_selector") as load:
            load.return_value.candidates.side_effect = candidates
            selected, summary = select.select_documents(docs, ".")

        self.assertEqual([s["id"] for s in selected], ["5"] * 5 + ["6"] * 6)
        self.assertEqual(summary["documents_below_minimum"], 1)
        self.assertEqual(summary["omitted_by_stage"]["document_minimum"], 4)

    def test_japanese_repeats_remove_whole_document_using_only_selected_sentences(self):
        documents = [
            {"id": "repeated", "text": "1 ﾗｰﾒﾝ屋に寄ります。\n2 ラーメン屋に寄ります！\n公園も散歩します。"},
            {"id": "one_selected", "text": "1 ラーメン屋に寄ります。\n2 ラーメン屋に寄ります！"},
            {"id": "another_source", "text": "ラーメン屋に寄ります。"},
        ]

        def candidates(record, row, *, counts):
            from passage_methods import source_fragments
            from selection_manifest import Entry

            parts = list(source_fragments(record["text"]))
            counts["fragments"] += len(parts)
            if record["id"] == "one_selected":
                counts["guarded"] += len(parts) - 1
                parts = parts[:1]
            return [Entry.from_text(row, part.start, part.end, record["text"]) for part in parts]

        with patch("quality_policy.load_quality_selector") as load:
            load.return_value.candidates.side_effect = candidates
            selected, summary = select.select_documents(documents, ".")

        self.assertEqual([sentence["id"] for sentence in selected], ["one_selected", "another_source"])
        self.assertEqual(summary["documents_omitted_for_japanese_repeats"], 1)
        self.assertEqual(summary["omitted_by_stage"]["japanese_repeat_document"], 3)
        self.assertEqual(summary["fragments"], sum(summary["omitted_by_stage"].values()) + summary["selected"])

    def test_optional_word_salad_gate_removes_full_document_and_counts_fragments(self):
        text = "先生が答えました。声を聞いて安心しＡＺ－９００試験問題集ました。家に帰りました。"
        docs = [{"id": "spliced", "text": text}]
        with patch("quality_policy.load_quality_selector") as load:
            selected, summary = select.select_documents(docs, ".", word_salad=WordSaladFilter())
        load.assert_not_called()
        self.assertEqual(selected, [])
        self.assertEqual(summary["omitted_by_stage"]["word_salad"], 3)
        self.assertEqual(summary["word_salad"]["omitted_pages_by_reason"],
                         {"exam_code_spliced_into_japanese": 1})

    def test_word_salad_gate_keeps_reference_links_and_ordinary_latin_terms(self):
        self.assertIsNone(text_reason("資料はhttps://example.org/a.htmlより引用しました。"))
        self.assertIsNone(text_reason("医師はACCOMPLISH試験が示した結果を説明しました。"))

    def test_spam_screen_removes_a_review_footer_and_preserves_its_review(self):
        review = "着物の刺繍は銀糸で仕立てられていました。"
        footer = "口コミの内容は、好意的・否定的なものも含めて投稿者さんの主観的なご感想です。"
        text = review + "\n" + footer

        def candidates(record, row, *, counts):
            self.assertEqual(record["text"], text)
            counts["fragments"] += 2
            yield SimpleNamespace(row=row, start=0, end=len(review), digest="review")
            yield SimpleNamespace(row=row, start=len(review) + 1, end=len(text), digest="footer")

        docs = [{"id": "review", "text": text}]
        with patch("quality_policy.load_quality_selector", return_value=SimpleNamespace(candidates=candidates)):
            baseline, _ = select.select_documents(docs, ".")
            selected, summary = select.select_documents(docs, ".", word_salad=WordSaladFilter())
        self.assertEqual([item["text"] for item in baseline], [review, footer])
        self.assertEqual([item["text"] for item in selected], [review])
        self.assertEqual(summary["omitted_by_stage"]["lexical_templates"], 1)
        self.assertEqual(summary["word_salad"]["lexical_template_occurrences_by_reason"],
                         {"review-platform-attribution-boilerplate": 1})

    def test_optional_family_screen_participates_in_selection_counts(self):
        text = "先生が笑って答えました。\n「そうですよね。」\n僕も笑って答えました。"
        docs = [{"id": "sample", "text": text}]
        selector = quality_policy.QualitySelector(SimpleNamespace(matches=lambda *args: False),
                                                 SimpleNamespace(flags=lambda *args: False))
        def flags(pool):
            self.assertEqual([record["text"][start:end] for _, start, end, _, record in pool],
                             ["先生が笑って答えました。", "「そうですよね。」", "僕も笑って答えました。"])
            row, start, end, _, _ = pool[1]
            return {(row, start, end): {"source_join"}}

        family = SimpleNamespace(flags=flags, receipt=lambda: {"families": {"source_join": 0.45}})
        with patch("quality_policy.load_quality_selector", return_value=selector):
            chosen, summary = select.select_documents(docs, ".", spam_families=family)
        self.assertEqual(chosen, [])
        self.assertEqual(summary["omitted_by_stage"]["spam_families"], 3)
        self.assertEqual(summary["spam_families"]["occurrences_by_family"], {"source_join": 3})

    def test_document_spam_evidence_outside_eligible_sentences_excludes_the_page(self):
        first = "この段落は普通の日本語です。"
        appended = "自動作成した宣伝文を載せています。"
        text = first + "\n" + appended

        findings = {"affiliate-investigation-pitch-after-unrelated-diary": [(len(first) + 1, len(text))]}
        with (patch("quality_policy.load_quality_selector") as load,
              patch("spam_specialists.page_findings", return_value=findings)):
            selected, summary = select.select_documents([{"id": "mixed", "text": text}], ".",
                                                        word_salad=WordSaladFilter())
        self.assertEqual(selected, [])
        load.assert_not_called()
        self.assertEqual(summary["omitted_by_stage"]["lexical_templates"], 2)
        self.assertEqual(summary["documents_omitted_by_stage"], {"lexical_templates": 1})

    def test_corroborated_template_excludes_other_sentences_in_both_documents(self):
        original = ("庭の桜が満開になりました。", "海に向かって走りました。")
        campaign = ("会員へのお得なご案内として、限定{}を購入し、割引券をご利用いただける特典を"
                    "ご用意しております。")
        docs = [{"id": str(i), "url": f"https://{i}.example.test/details/",
                 "text": prefix + "\n" + campaign.format(item)}
                for i, (prefix, item) in enumerate(zip(original, ("商品", "書籍"), strict=True))]

        def candidates(record, row, *, counts):
            prefix = record["text"].splitlines()[0]
            counts["fragments"] += 2
            counts["document_cap"] += 1
            yield SimpleNamespace(row=row, start=0, end=len(prefix), digest=prefix)

        selector = SimpleNamespace(candidates=candidates)
        with patch("quality_policy.load_quality_selector", return_value=selector):
            alone, _ = select.select_documents(docs[:1], ".", word_salad=WordSaladFilter())
            selected, summary = select.select_documents(docs, ".", word_salad=WordSaladFilter())
            reverse, _ = select.select_documents(list(reversed(docs)), ".", word_salad=WordSaladFilter())
        self.assertEqual([item["text"] for item in alone], [original[0]])
        self.assertEqual(selected, [])
        self.assertEqual(reverse, [])
        self.assertEqual(summary["word_salad"]["lexical_template_occurrences_by_reason"],
                         {"corroborated-template-pair": 4})

    def test_spam_documents_do_not_use_identical_surface_slots(self):
        common = "同じ表記を使っています。"
        clean = [{"id": f"clean-{i}", "text": common} for i in range(3)]
        spam = [{"id": f"spam-{i}", "text": common + "\n自動生成の宣伝です。"} for i in range(5)]

        def flags(raw, _url):
            return {"test-spam": [(len(common), len(raw))]} if raw != common else {}

        def candidates(record, row, *, counts):
            self.assertEqual(record["text"], common)
            counts["fragments"] += 1
            yield SimpleNamespace(row=row, start=0, end=len(common), digest=common)

        with (patch("quality_policy.load_quality_selector", return_value=SimpleNamespace(candidates=candidates)),
              patch("spam_specialists.page_findings", side_effect=flags)):
            chosen, summary = select.select_documents(clean + spam, ".", word_salad=WordSaladFilter())
        self.assertEqual([entry["id"] for entry in chosen], [entry["id"] for entry in clean])
        self.assertEqual(summary["omitted_by_stage"]["identical_surface_cap"], 0)

    def test_learned_spam_findings_exclude_sibling_sentences(self):
        texts = ["山の天気が変わりました。雨が落ちてきました。", "庭の桜が咲きました。鳥がとまっています。"]
        docs = [{"id": str(i), "text": text} for i, text in enumerate(texts)]

        def candidates(record, row, *, counts):
            text = record["text"]
            split = text.index("。") + 1
            counts["fragments"] += 2
            for start, end in ((0, split), (split, len(text))):
                yield SimpleNamespace(row=row, start=start, end=end, digest=text[start:end])

        family = SimpleNamespace(
            flags=lambda pool: {item[:3]: {"source_join"} for item in pool if item[-1]["id"] == "0" and item[1]},
            receipt=lambda: {})
        fallback = SimpleNamespace(
            flags=lambda pool: {item[:3] for item in pool if item[-1]["id"] == "1" and item[1]},
            receipt=lambda: {})
        with patch("quality_policy.load_quality_selector", return_value=SimpleNamespace(candidates=candidates)):
            selected, summary = select.select_documents(docs, ".", spam_families=family, unrouted_review=fallback)
        self.assertEqual(selected, [])
        self.assertEqual(summary["omitted_by_stage"]["spam_families"], 2)
        self.assertEqual(summary["omitted_by_stage"]["unrouted_spam"], 2)
        self.assertEqual(summary["spam_families"]["occurrences_by_family"], {"source_join": 2})

    def test_family_checks_cover_fragments_between_and_after_context_centers(self):
        lines = [f"ここは{i}行目の文章です。" for i in range(25)]
        lines[-1] = "検索語だけの見出し"
        docs = [{"id": "late-spam", "text": "\n".join(lines)}]

        def flags(pool):
            self.assertEqual([record["text"][start:end] for _, start, end, _, record in pool], lines)
            return {pool[-1][:3]: {"source_join"}}

        family = SimpleNamespace(flags=flags, receipt=lambda: {})
        with patch("quality_policy.load_quality_selector") as load:
            selected, summary = select.select_documents(docs, ".", spam_families=family)
        load.assert_not_called()
        self.assertEqual(selected, [])
        self.assertEqual(summary["documents_omitted_by_stage"], {"spam_families": 1})

    def test_only_registered_publisher_routes_block_the_source(self):
        text = "先生が笑って答えました。\n「そうですよね。」\n僕も笑って答えました。"
        docs = [
            {"id": "campaign", "text": text, "url": "https://www.digi-tsuhan.jp/福島県/広野町/?v=2"},
            {"id": "sibling", "text": text, "url": "https://news.digi-tsuhan.jp/福島県/広野町/news"},
            {"id": "unknown", "text": text, "url": "https://unlisted.example/福島県/広野町/"},
        ]
        selector = quality_policy.QualitySelector(SimpleNamespace(matches=lambda *args: False),
                                                 SimpleNamespace(flags=lambda *args: False))
        with patch("quality_policy.load_quality_selector", return_value=selector):
            chosen, summary = select.select_documents(docs, ".")
        self.assertEqual(Counter(item["id"] for item in chosen), {"sibling": 3, "unknown": 3})
        self.assertEqual(summary["omitted_by_stage"]["publisher_blocklist"], 3)
        self.assertEqual(summary["publisher_blocklist"]["omitted_pages_by_scope"], {"digi-tsuhan.jp:municipality": 1})

    def test_headline_navigation_preserves_independent_document_spam_checks(self):
        from spam_publisher_blocklist import HEADLINE_FORM, PublisherBlocklist

        url = "https://guragazo.warotamaker2.com/feed/123456789/"
        text = "先生が笑って答えました。\n「そうですよね。」\n僕も笑って答えました。"
        records = [{"id": name, "text": text, "url": url} for name in ("navigation", "other_spam")]
        blocked = PublisherBlocklist()
        self.assertIsNone(blocked.match(url))
        self.assertEqual(blocked.headline_feed_scope(url), "guragazo.warotamaker2.com:numeric-headline-feed-9")
        inspected = set()

        def family_check(pool):
            inspected.update(item[-1]["id"] for item in pool)
            return {item[:3]: {"separate-spam-family"} for item in pool if item[-1]["id"] == "other_spam"}

        family = SimpleNamespace(flags=family_check, receipt=lambda: {})
        rows = select.checked_documents(records)
        eligible, omitted, marks, _ = select.screen_documents(rows, spam_families=family)
        nav, spam = (row for row, record in rows)
        self.assertEqual(inspected, {"navigation", "other_spam"})
        self.assertEqual(set(eligible), {nav})
        self.assertEqual(omitted, {spam: "spam_families"})
        self.assertEqual(marks[nav][HEADLINE_FORM], [(0, len(text))])
        with patch("quality_policy.load_quality_selector") as load:
            selected, summary = select.select_documents(records, ".", spam_families=family)
        load.assert_not_called()
        self.assertEqual(selected, [])
        self.assertEqual(summary["documents_after_spam"], 1)
        self.assertEqual(summary["documents_omitted_by_stage"], {"spam_families": 1})
        self.assertEqual(summary["omitted_by_stage"]["headline_navigation"], 3)
        self.assertEqual(summary["headline_navigation"]["pages_by_scope"], {blocked.headline_feed_scope(url): 1})

    def test_tweet_roundup_scope_keeps_source_format_separate_from_spam_evidence(self):
        text = "先生が笑って答えました。\n「そうですよね。」\n僕も笑って答えました。"
        url = "https://jazong.com/t1234567890123456789/"
        docs = [{"id": name, "text": text, "url": url} for name in ("roundup", "injected")]
        family = SimpleNamespace(
            flags=lambda pool: {item[:3]: {"catalog"} for item in pool if item[-1]["id"] == "injected"},
            receipt=lambda: {})
        with patch("quality_policy.load_quality_selector") as load:
            selected, summary = select.select_documents(docs, ".", spam_families=family)
        load.assert_not_called()
        self.assertEqual(selected, [])
        self.assertEqual(summary["documents_after_spam"], 1)
        self.assertEqual(summary["documents_omitted_by_stage"], {"spam_families": 1})
        self.assertEqual(summary["omitted_by_stage"]["social_keyword_roundup"], 3)
        self.assertEqual(summary["social_keyword_roundup"]["pages_by_scope"],
                         {"jazong.com:nineteen-digit-tweet-search-pages": 1})
        self.assertEqual(summary["headline_navigation"]["pages_by_scope"], {})

    def test_optional_spam_stages_account_for_sentence_and_page_omissions(self):
        texts = ["先生は少し考えてから答えました。\n「それもいいですね。」\n皆で相談しました。",
                 "海辺へ出かけてきました。\n「遠くに船が見えます。」\n風が冷たくなってきました。",
                 "里の山道を登りました。\n「向こうの丘へ進みます。」\n足元の岩が崩れていました。"]
        docs = [{"id": str(i), "text": text} for i, text in enumerate(texts)]
        def candidates(record, row, *, counts):
            counts["fragments"] += 1
            yield SimpleNamespace(row=row, start=0, end=len(record["text"]), digest=record["id"])

        selector = SimpleNamespace(candidates=candidates)
        fallback = SimpleNamespace(
            flags=lambda pool: {entry[:3] for entry in pool if entry[-1]["id"] == "0"},
            receipt=lambda: {"reviewers": []})
        page = SimpleNamespace(
            flagged_pages=lambda pool: {entry[0] for entry in pool if entry[-1]["id"] == "1"},
            receipt=lambda: {"layout": .075})
        with patch("quality_policy.load_quality_selector", return_value=selector):
            chosen, summary = select.select_documents(docs, ".", unrouted_review=fallback, document_review=page)
        self.assertEqual([item["id"] for item in chosen], ["2"])
        self.assertEqual(summary["omitted_by_stage"]["unrouted_spam"], 3)
        self.assertEqual(summary["omitted_by_stage"]["spam_document"], 3)
        self.assertEqual(summary["documents_after_spam"], 1)
        self.assertEqual(summary["spam_document"]["pages"], 1)


if __name__ == "__main__":
    unittest.main()
