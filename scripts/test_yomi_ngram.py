from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from sudachipy import SplitMode

from yomi_context_shift import contextual_votes, supported_shift
from yomi_hybrid import Support, accept, cache_proposals, combine, replay_proposals
from yomi_lexicon import annotation_dictionary
from yomi_ngram import UnitVocabulary, decode, decode_with_dictionary, dictionary_candidates, unit_tokens, write_training
from yomi_segmentation import guarded_dictionary_span, numeric_postprocess, prepare_annotation, prepare_units, sudachi_b, sudachi_b_tags
from yomi_test_fixtures import prepare_fixed_annotation


class State:
    def __init__(self):
        self.history = ""

    def __hash__(self):
        return hash(self.history)

    def __eq__(self, other):
        return self.history == other.history


class TestLanguageModel:
    def BeginSentenceWrite(self, state):
        state.history = "<s>"

    def BaseScore(self, state, token, result):
        result.history = token
        if token == "</s>" and state.history == unit_tokens("いい")[1]:
            return 10.0
        return -1.0


class NgramTests(unittest.TestCase):
    def test_exact_decoder_scores_complete_units_and_end_of_sentence(self):
        lm = TestLanguageModel()
        vocabulary = UnitVocabulary(("い", "いい", "古い"))
        units, score = decode("古いいい", vocabulary.lattice("古いいい"), lm, State)
        self.assertEqual(units, [(0, 2, "古い"), (2, 4, "いい")])
        self.assertEqual(score, 6.0)
        self.assertNotEqual(*unit_tokens("いい"))
        self.assertEqual(sum(len(unit_tokens(unit)) for _, _, unit in units), 4)
        self.assertTrue(all(not any(c.isspace() for c in token) for token in unit_tokens("あ /𠮟")))

    def test_dictionary_candidates_only_add_unseen_single_b_units(self):
        candidates = dictionary_candidates("日常生活と中央線", UnitVocabulary(("日常",)), sudachi_b_tags())
        self.assertNotIn("日常", candidates[0])
        self.assertNotIn("日常生活", candidates[0])
        self.assertIn("中央線", candidates[5])

    def test_guarded_dictionary_span_checks_pos_and_outer_boundaries(self):
        common = (("名詞", "普通名詞"),)
        for text, start, end, tags, expected in (
            ("のゲーミング", 1, 6, common, True),
            ("ゲーミング", 2, 4, common, False),
            ("Booking", 2, 4, common, False),
            ("4月頃", 1, 3, common, False),
            ("かもしれない", 0, 2, (("助詞", "終助詞"),), False),
        ):
            with self.subTest(text=text, start=start, end=end):
                self.assertEqual(guarded_dictionary_span(text, start, end, tags), expected)

    def test_dictionary_fragment_repair_reuses_the_raw_emissions(self):
        text = "古いいい"
        lm = TestLanguageModel()
        vocabulary = UnitVocabulary(("い", "いい", "古い"))
        raw, raw_score = decode(text, vocabulary.lattice(text), lm, State)
        candidates = [{"古いいい": (("名詞", "普通名詞"),)}, {}, {}, {}]
        units, score, added = decode_with_dictionary(text, vocabulary, candidates, lm, State,
                                                     "fragment-repair", raw=raw)
        self.assertEqual(units, raw)
        self.assertEqual(score, raw_score)
        self.assertEqual(added, [])

        candidates = [{}, {"いいい": (("名詞", "普通名詞"),)}, {}, {}]
        split = [(0, 1, "古"), (1, 2, "い"), (2, 4, "いい")]
        units, score, added = decode_with_dictionary(text, vocabulary, candidates, lm, State,
                                                     "fragment-repair", raw=split)
        self.assertEqual(units, [(0, 1, "古"), (1, 4, "いいい")])
        self.assertAlmostEqual(score, raw_score + 0.85)
        self.assertEqual(added, [(1, 4, "いいい")])

    def test_decoder_rejects_conflicting_surfaces_and_admits_unseen_proposal(self):
        lm = TestLanguageModel()
        with self.assertRaisesRegex(ValueError, "Invalid candidate"):
            decode("いい", [("いいえ",), ("い",)], lm, State)
        with self.assertRaisesRegex(ValueError, "No permitted segmentation"):
            decode("いい", [(), ("い",)], lm, State)
        vocabulary = UnitVocabulary(())
        self.assertEqual(next(vocabulary.lattice("いい", [(0, 2, "いい")])), ("いい", "い"))

    def test_inflection_merges_preserve_copula_and_independent_predicate(self):
        tokenize = sudachi_b()
        for text, expected in (
            ("行って", ["行って"]), ("行った", ["行った"]), ("行かない", ["行かない"]),
            ("行けば", ["行けば"]), ("行きます", ["行きます"]), ("行きました", ["行きました"]),
            ("行きませんでした", ["行きませんでした"]), ("日本人です", ["日本人", "です"]),
            ("日本人でした", ["日本人", "でした"]), ("日本人だった", ["日本人", "だった"]),
            ("静かだった", ["静か", "だった"]), ("お金がない", ["お金", "が", "ない"]),
            ("飲んでいる", ["飲んで", "いる"]), ("行かなくて", ["行かなくて"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([u[2] for u in prepare_units(text, tokenize)], expected)
        text = "14日まで行きます。"
        source = [(0, 3, "14日"), (3, 5, "まで"), (5, 7, "行き"), (7, 9, "ます"), (9, 10, "。")]
        self.assertEqual(prepare_units(text, tokenize, source),
                         [(0, 3, "14日"), (3, 5, "まで"), (5, 9, "行きます"), (9, 10, "。")])

    def test_training_prefers_accepted_boundaries(self):
        text = "二人分"
        accepted = [(0, 2, "二人"), (2, 3, "分")]
        with TemporaryDirectory() as directory:
            snapshot = Path(directory) / "accepted.jsonl"
            snapshot.write_text(json.dumps(dict(text=text, units=accepted, b_units=[(0, 3, text)])) + "\n",
                                encoding="utf-8")
            stream = StringIO()
            vocabulary, stats = write_training([snapshot], stream, None)
        self.assertEqual(stream.getvalue().split(), [*unit_tokens("二人"), *unit_tokens("分")])
        self.assertEqual(vocabulary, {"二人", "分"})
        self.assertEqual(stats[0]["accepted_boundaries"], 1)

    def test_additional_inflection_joins_follow_sudachi_tags(self):
        tokenize = sudachi_b(reviewed=True)
        for text, expected in (
            ("行きたくなかった。", ["行きたくなかった", "。"]),
            ("そんなに行きたがっている。", ["そんな", "に", "行きたがって", "いる", "。"]),
            ("泣きやがった。", ["泣きやがった", "。"]),
            ("持ってらした物です。", ["持ってらした", "物", "です", "。"]),
            ("何をしてらっしゃるんですか。", ["何", "を", "してらっしゃる", "ん", "です", "か", "。"]),
            ("飲まへんかった。", ["飲まへんかった", "。"]),
            ("寒かったり暑かったりする。", ["寒かったり", "暑かったり", "する", "。"]),
            ("読んだり書いたりする。", ["読んだり", "書いたり", "する", "。"]),
            ("寒かったら帰る。", ["寒かったら", "帰る", "。"]),
            ("寒くて困った。", ["寒くて", "困った", "。"]),
            ("楽しければ行く。", ["楽しければ", "行く", "。"]),
            ("食べないでください。", ["食べないで", "ください", "。"]),
            ("怖がられた。", ["怖がられた", "。"]),
            ("判断しかねます。", ["判断", "しかねます", "。"]),
            ("見なくちゃいけない。", ["見なくちゃ", "いけない", "。"]),
            ("読んじゃだめだ。", ["読んじゃ", "だめ", "だ", "。"]),
            ("それは私じゃだめだ。", ["それ", "は", "私", "じゃ", "だめ", "だ", "。"]),
            ("無理ならば戻る。", ["無理", "ならば", "戻る", "。"]),
            ("静かだったりする。", ["静か", "だったり", "する", "。"]),
            ("私は行くまい。", ["私", "は", "行くまい", "。"]),
            ("あるまじきこと。", ["あるまじき", "こと", "。"]),
            ("負けじと走った。", ["負けじ", "と", "走った", "。"]),
            ("皆を驚かしめた。", ["皆", "を", "驚かしめた", "。"]),
            ("履きやすい靴を選んだ。", ["履き", "やすい", "靴", "を", "選んだ", "。"]),
            ("楽しいそうです。", ["楽しい", "そう", "です", "。"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([surface for _, _, surface in prepare_units(text, tokenize)], expected)

    def test_sudachi_negative_auxiliaries_include_the_classical_zu_tag(self):
        tokenize = sudachi_b(reviewed=True)
        for text, expected in (
            ("行かぬ。", ["行かぬ", "。"]),
            ("行かずに済んだ。", ["行かず", "に", "済んだ", "。"]),
            ("行かざるを得ない。", ["行かざる", "を", "得ない", "。"]),
            ("偽らざる心境。", ["偽らざる", "心境", "。"]),
            ("竹のざるを買った。", ["竹", "の", "ざる", "を", "買った", "。"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([surface for _, _, surface in prepare_units(text, tokenize)], expected)

    def test_sudachi_causative_auxiliaries_join_the_verb_and_existing_endings(self):
        tokenize = sudachi_b(reviewed=True)
        for text, expected in (
            ("ヨーイどんで同時にはしらせないといかんだろ。",
             ["ヨーイ", "どん", "で", "同時", "に", "は", "しらせない", "と", "いかん", "だろ", "。"]),
            ("同時に走らせないといかんだろ。", ["同時", "に", "走らせない", "と", "いかん", "だろ", "。"]),
            ("走らせろ。", ["走らせろ", "。"]),
            ("書かせればいい。", ["書かせれば", "いい", "。"]),
            ("来させてください。", ["来させて", "ください", "。"]),
            ("子どもを寝させました。", ["子ども", "を", "寝させました", "。"]),
            ("食べさせられました。", ["食べさせられました", "。"]),
            ("山を見せた。", ["山", "を", "見せた", "。"]),
            ("任せなさい。", ["任せ", "なさい", "。"]),
            ("しばらくは座らせない。", ["しばらく", "は", "座らせない", "。"]),
            ("走ら せない。", ["走ら", " ", "せ", "ない", "。"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([surface for _, _, surface in prepare_units(text, tokenize)], expected)

    def test_sudachi_tagged_contractions_join_the_verb_and_its_endings(self):
        tokenize = sudachi_b()
        for text, expected in (
            ("切ってて", ["切ってて"]),
            ("切ってた", ["切ってた"]),
            ("切ってる", ["切ってる"]),
            ("切ってます", ["切ってます"]),
            ("切ってませんでした", ["切ってませんでした"]),
            ("切ってく", ["切ってく"]),
            ("切ってくれた", ["切って", "くれた"]),
            ("切っていく", ["切って", "いく"]),
            ("読んでる", ["読んでる"]),
            ("読んでって", ["読んでって"]),
            ("切っといた", ["切っといた"]),
            ("切っちゃった", ["切っちゃった"]),
            ("読んじまった", ["読んじまった"]),
            ("読んどった", ["読んどった"]),
            ("読んどいて", ["読んどいて"]),
            ("飲んどいてね", ["飲んどいて", "ね"]),
            ("読んどいてもいい", ["読んどいて", "も", "いい"]),
            ("読ん　どいて", ["読ん", "　", "どいて"]),
            ("そこをどいて", ["そこ", "を", "どいて"]),
            ("それはちゃう", ["それ", "は", "ちゃう"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([u[2] for u in prepare_units(text, tokenize)], expected)

    def test_contractions_with_context_dependent_sudachi_tags(self):
        tokenize = sudachi_b(reviewed=True)
        for text, expected in (
            ("お方は居られませんか？", ["お", "方", "は", "居られません", "か", "？"]),
            ("直接つけられないとは", ["直接", "つけられない", "と", "は"]),
            ("叱られませんでした", ["叱られませんでした"]),
            ("先に言っとくね", ["先", "に", "言っとく", "ね"]),
            ("明日はこれ着てくね", ["明日", "は", "これ", "着てく", "ね"]),
            ("今日は何着てく？", ["今日", "は", "何", "着てく", "？"]),
            ("まだ見てない", ["まだ", "見てない"]),
            ("まだ読んでなかった", ["まだ", "読んでなかった"]),
            ("読んでなくて困った", ["読んでなくて", "困った"]),
            ("読んどく", ["読んどく"]),
            ("読んどいたら", ["読んどいたら"]),
            ("読んどいたり", ["読んどいたり"]),
            ("読んどいてない", ["読んどいてない"]),
            ("積んどきます", ["積んどきます"]),
            ("読んどこう", ["読んどこう"]),
            ("言っとこう", ["言っとこう"]),
            ("言うとこうなった", ["言う", "と", "こう", "なった"]),
            ("学生でなくてよかった", ["学生", "で", "なくて", "よかった"]),
            ("読んで、なくした", ["読んで", "、", "なくした"]),
            ("見ていない", ["見て", "いない"]),
            ("服を二着買った", ["服", "を", "二", "着", "買った"]),
        ):
            with self.subTest(text=text):
                result = prepare_annotation(text, tokenize)
                self.assertEqual([unit[2] for unit in result["units"]], expected)
                self.assertTrue(all(text[a:b] == surface for a, b, surface in result["units"]))

    def test_hybrid_uses_supported_join_and_keeps_unsupported_word(self):
        text = "市長は水軍。"
        baseline = [(0, 1, "市"), (1, 2, "長"), (2, 3, "は"), (3, 5, "水軍"), (5, 6, "。")]
        preferred = [(0, 2, "市長"), (2, 3, "は"), (3, 4, "水"), (4, 5, "軍"), (5, 6, "。")]
        evidence = Support({"市長": 3, "水": 30, "軍": 30}, {("市長", "は"): 2, ("は", "水"): 3})
        output, decisions = combine(text, baseline, preferred, (), evidence)
        self.assertEqual([unit[2] for unit in output], ["市長", "は", "水軍", "。"])
        self.assertEqual([d["reason"] for d in decisions], ["observed_context", "weak_support"])

    def test_hybrid_requires_new_units_to_be_dictionary_b_units(self):
        text = "事務局長と業者"
        baseline = [(0, 3, "事務局"), (3, 4, "長"), (4, 5, "と"), (5, 6, "業"), (6, 7, "者")]
        preferred = [(0, 4, "事務局長"), (4, 5, "と"), (5, 7, "業者")]
        evidence = Support({"事務局長": 9, "業者": 9}, {("事務局長", "と"): 4, ("と", "業者"): 4},
                           frozenset({"業者"}))
        output, decisions = combine(text, baseline, preferred, (), evidence)
        self.assertEqual([unit[2] for unit in output], ["事務局", "長", "と", "業者"])
        self.assertEqual([d["reason"] for d in decisions], ["not_dictionary_b", "observed_context"])

    def test_character_bigram_trial_checks_added_and_removed_boundaries(self):
        joined = [(0, 2, "一部")]
        split = [(0, 1, "一"), (1, 2, "部")]
        evidence = Support({}, {}, frozenset({"一", "部", "一部"}))
        for baseline, candidate in ((joined, split), (split, joined)):
            for order, reason in ((1, "weak_support"), (2, "character_bigram"), (4, "character_bigram")):
                with self.subTest(candidate=candidate, order=order):
                    output, decisions = combine("一部", baseline, candidate, (), evidence,
                                                character_orders=[2, order])
                    self.assertEqual(output, candidate if order >= 2 else baseline)
                    self.assertEqual(decisions[0]["reason"], reason)
                    self.assertEqual(decisions[0]["changed_boundary_orders"], [order])

    def test_character_bigram_can_require_left_context_for_a_merge(self):
        text = "投稿主に"
        baseline = [(0, 2, "投稿"), (2, 3, "主"), (3, 4, "に")]
        preferred = [(0, 2, "投稿"), (2, 4, "主に")]
        evidence = Support({}, {}, frozenset({"主に"}))
        for left_order, expected, reason in (
            (1, baseline, "weak_left_context"),
            (2, preferred, "character_bigram"),
        ):
            output, decisions = combine(text, baseline, preferred, (), evidence,
                                        character_orders=[1, 2, left_order, 2], require_left_context=True)
            self.assertEqual(output, expected)
            self.assertEqual(decisions[0]["reason"], reason)
            self.assertEqual(decisions[0]["left_context_order"], left_order)

        # A proposed left neighbor cannot supply context after it is rejected.
        baseline = [(0, 1, "投"), (1, 2, "稿"), *baseline[1:]]
        output, decisions = combine(text, baseline, preferred, (), evidence,
                                    character_orders=[1, 2, 2, 2], require_left_context=True)
        self.assertEqual(output, baseline)
        self.assertEqual([d["reason"] for d in decisions], ["not_dictionary_b", "weak_left_context"])

    def test_character_bigram_allows_right_context_from_the_output(self):
        baseline = [(0, 1, "主"), (1, 2, "に"), (2, 3, "話"), (3, 4, "題")]
        joined = (0, 2, "主に")
        evidence = Support({}, {}, frozenset({"主に"}))
        candidate = [joined, *baseline[2:]]
        output, decisions = combine("主に話題", baseline, candidate, (), evidence,
                                    character_orders=[1, 2, 2, 1], require_either_side=True)
        self.assertEqual(output, candidate)
        self.assertEqual(decisions[0]["left_context_order"], 1)
        self.assertEqual(decisions[0]["right_context_order"], 2)

        candidate = [joined, (2, 4, "話題")]
        output, decisions = combine("主に話題", baseline, candidate, (), evidence,
                                    character_orders=[1, 2, 2, 2], require_either_side=True)
        self.assertEqual(output, baseline)
        self.assertEqual([d["reason"] for d in decisions], ["weak_external_context", "not_dictionary_b"])

    def test_character_bigram_can_use_an_attested_end_of_sentence(self):
        baseline = [(0, 1, "主"), (1, 2, "に")]
        candidate = [(0, 2, "主に")]
        evidence = Support({}, {("主に", None): 1})
        output, decisions = combine("主に", baseline, candidate, (), evidence,
                                    character_orders=[1, 2], require_either_side=True)
        self.assertEqual(output, candidate)
        self.assertEqual(decisions[0]["right_context_order"], 2)

    def test_proposal_cache_preserves_match_orders_and_source(self):
        proposal = dict(text="投稿主に",
                        raw=[(0, 2, "投稿", ("名詞",)), (2, 3, "主", ("名詞",)), (3, 4, "に", ("助詞",))],
                        baseline=[(0, 2, "投稿"), (2, 3, "主"), (3, 4, "に")],
                        preferred=[(0, 2, "投稿"), (2, 4, "主に")],
                        score=-10.0, numeric_spans=[], orders=[1, 2, 1, 2])
        evidence = Support({}, {}, frozenset({"主に"}))
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / "selected.jsonl"
            source.write_text(json.dumps(dict(text=proposal["text"], id="19", start=3, end=7)) + "\n",
                              encoding="utf-8")
            cache = directory / "proposals.jsonl.gz"
            for name in ("metadata.json", "model.klm", "units.json"):
                (directory / name).write_text(name, encoding="utf-8")
            with (patch("yomi_hybrid.load_model", return_value=(None, None, None)),
                  patch("yomi_hybrid.sudachi_b"),
                  patch("yomi_hybrid.propose", return_value=proposal) as build,
                  patch("yomi_hybrid.Support.load", return_value=evidence)):
                self.assertEqual(cache_proposals(directory, source, cache)["sentences"], 1)
                self.assertTrue(build.call_args.kwargs["match_orders"])
                for mode in ({}, {"character_bigram": True}, {"require_left_context": True}, {"require_either_side": True}):
                    result, = replay_proposals(directory, cache, **mode)
                    self.assertEqual(result.pop("source"), dict(id="19", start=3, end=7))
                    self.assertEqual(result, accept(proposal, evidence, **mode))
                (directory / "units.json").write_text("new vocabulary", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "different model"):
                    list(replay_proposals(directory, cache))

    def test_boundary_shift_votes_require_distinct_sources_in_similar_context(self):
        baseline, candidate = ("発", "酵粕"), ("発酵", "粕")
        row = dict(after=candidate, neighbors=("植物", "エキス"))
        examples = [
            (1, candidate, ("植物", "成分")),
            (1, candidate, ("植物", "エキス")),
            (2, candidate, ("植物", "エキス")),
            (3, candidate, ("前年", "は")),
        ]
        def kind(word):
            return "noun" if word in {"エキス", "成分"} else "particle"

        self.assertEqual(contextual_votes(row, examples, kind), (2, 0))
        self.assertFalse(supported_shift(*contextual_votes(row, examples, kind)))
        examples.append((4, candidate, ("植物", "エキス")))
        self.assertTrue(supported_shift(*contextual_votes(row, examples, kind)))
        examples.append((4, baseline, ("植物", "エキス")))
        self.assertEqual(contextual_votes(row, examples, kind), (2, 1))
        self.assertFalse(supported_shift(*contextual_votes(row, examples, kind)))

    def test_annotation_preparation_joins_kana_connectives(self):
        tokenize = sudachi_b(reviewed=True)
        for text, expected in (
            ("雨なのに晴れた。", ["雨", "な", "のに", "晴れた", "。"]),
            ("読んだのに。", ["読んだ", "のに", "。"]),
            ("高いのに買う。", ["高い", "のに", "買う", "。"]),
            ("読むのに時間がかかる。", ["読む", "の", "に", "時間", "が", "かかる", "。"]),
            ("読んだのにも理由がある。", ["読んだ", "の", "に", "も", "理由", "が", "ある", "。"]),
            ("読んだので帰った。", ["読んだ", "ので", "帰った", "。"]),
            ("雨なので出かけない。", ["雨", "な", "ので", "出かけない", "。"]),
            ("雨にもかかわらず出かけた。", ["雨", "にもかかわらず", "出かけた", "。"]),
            ("読んだのではない。", ["読んだ", "の", "で", "は", "ない", "。"]),
            ("読んだのであれば返して。", ["読んだ", "の", "で", "あれば", "返して", "。"]),
            ("何か理由があるのであろう。", ["何", "か", "理由", "が", "ある", "の", "で", "あろう", "。"]),
            ("好奇心で読んだのである。", ["好奇心", "で", "読んだ", "の", "で", "ある", "。"]),
            ("この案件にもかかわらずにはいられなかった。",
             ["この", "案件", "に", "も", "かかわらず", "に", "は", "いられなかった", "。"]),
        ):
            with self.subTest(text=text):
                row = prepare_annotation(text, tokenize)
                self.assertEqual([unit[2] for unit in row["units"]], expected)

    def test_sentence_initial_dewa_joins_only_connective_uses(self):
        tokenize = sudachi_b(reviewed=True)
        for text, expected in (
            ("では、始めましょう。", ["では", "、", "始めましょう", "。"]),
            ("では何をしますか。", ["では", "何", "を", "します", "か", "。"]),
            ("「では、また。」", ["「", "では", "、", "また", "。", "」"]),
            ("ではでは、また。", ["では", "では", "、", "また", "。"]),
            ("ではありがとう。", ["では", "ありがとう", "。"]),
            ("ではない。", ["で", "は", "ない", "。"]),
            ("ではなく！", ["で", "は", "なく", "！"]),
            ("では ありません。", ["で", "は", " ", "ありません", "。"]),
            ("ではいけません。", ["で", "は", "いけません", "。"]),
            ("ここでは使えません。", ["ここ", "で", "は", "使えません", "。"]),
            ("ではじめた人もいた。", ["で", "はじめた", "人", "も", "いた", "。"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([unit[2] for unit in prepare_annotation(text, tokenize)["units"]], expected)

    def test_native_tsu_counts_require_sudachi_numeral_and_counter_tags(self):
        tokenize = sudachi_b(reviewed=True)
        for text in (
            "ひとつ", "ふたつ", "みっつ", "よっつ", "むっつ", "ななつ",
            "一つ", "三つ", "六つ", "九つ", "ひとツ", "４ツ",
        ):
            with self.subTest(text=text):
                self.assertEqual(prepare_annotation(text, tokenize)["units"], [(0, len(text), text)])
        for text, expected in (
            ("一つ一つ", ["一つ", "一つ"]),
            ("棚にいつつある。", ["棚", "に", "い", "つつ", "ある", "。"]),
            ("そこにいつつも働いた。", ["そこ", "に", "い", "つつ", "も", "働いた", "。"]),
            ("やっつ", ["やっ", "つ"]),
            ("ここのつ", ["ここ", "の", "つ"]),
            ("４ｯﾂ", ["４", "ｯﾂ"]),
            ("ひとつぶ", ["ひと", "つぶ"]),
            ("一ツ橋", ["一ツ橋"]),
            ("十六ツ", ["十", "六", "ツ"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([u[2] for u in prepare_annotation(text, tokenize)["units"]], expected)

    def test_annotation_preparation_isolates_visible_separators(self):
        tokenize = sudachi_b()
        for text, expected in (
            ("サントメ・プリンシペ", ["サントメ", "・", "プリンシペ"]),
            ("ﾄﾞﾝ･ｷﾎｰﾃ", ["ﾄﾞﾝ", "･", "ｷﾎｰﾃ"]),
            ("⚫︎「肝」", ["⚫︎", "「", "肝", "」"]),
            ("騙(かた)る", ["騙", "(", "かた", ")", "る"]),
            ("14日間、Wi-FiとQ&A。", ["14日", "間", "、", "Wi-Fi", "と", "Q&A", "。"]),
        ):
            with self.subTest(text=text):
                result = prepare_annotation(text, tokenize)
                self.assertEqual([surface for _, _, surface in result["units"]], expected)
                self.assertTrue(all(text[a:b] == surface for a, b, surface in result["units"]))
        self.assertEqual(prepare_annotation("サントメ・プリンシペ", tokenize)["sudachi_b"],
                         [(0, 10, "サントメ・プリンシペ")])

    def test_annotation_preparation_preserves_dictionary_and_split_kaomoji(self):
        tokenize = sudachi_b()
        for face in ("＼(^o^)／", "＼(^^)／", "(>_<)", "(^^)️"):
            with self.subTest(face=face):
                text = "はい" + face + "。"
                result = prepare_annotation(text, tokenize)
                self.assertEqual(result["kaomoji_spans"], [(2, len(text) - 1)])
                self.assertIn((2, len(text) - 1, face), result["units"])
        self.assertEqual(prepare_annotation("(笑)", tokenize)["kaomoji_spans"], [])

    def test_kaomoji_keeps_attached_gestures_and_excludes_neighboring_text(self):
        tokenize = sudachi_b(reviewed=True)
        for text, expected in (
            ("チャンスが…m9（・∀・）ﾋﾞｼｯ!!", ["m9（・∀・）"]),
            ("虫(シロアリみたいなの；；)がうじゃうじゃ。", ["；；"]),
            ("o(^▽^)o 本当に綺麗な花嫁！", ["o(^▽^)o"]),
            ("(*｀＜´)･:∴ へ～ クシュンッ !", ["(*｀＜´)･:∴"]),
            ("品番Am9（・∀・）、foo(^^)orange", ["（・∀・）", "(^^)"]),
        ):
            with self.subTest(text=text):
                prepared = prepare_annotation(text, tokenize)
                spans = prepared["kaomoji_spans"]
                self.assertEqual([text[a:b] for a, b in spans], expected)
                self.assertTrue(all((a, b, text[a:b]) in prepared["units"] for a, b in spans))

    def test_annotation_groups_digit_runs_and_records_contextual_exceptions(self):
        tokenize = sudachi_b()
        for text, expected in (
            ("一二三八、二〇二四年、二○二四年、二◯二四年。",
             {"一二三八": False, "二〇二四": False, "二○二四": False, "二◯二四": False}),
            ("七五三で加藤一二三に会った。", {"七五三": True, "一二三": True}),
            ("四六時中、五七五を考える。", {"四六": True, "五七五": True}),
            ("二千二十四年、十二三日、〇点。", {}),
            ("第三四半期、七五三縄。〇参加料はいくらですか？", {}),
            ("二〇\ufe0f二四\ufe0f年。", {}),
        ):
            with self.subTest(text=text):
                prepared = prepare_annotation(text, tokenize)
                self.assertEqual("".join(unit[2] for unit in prepared["units"]), text)
                runs = {}
                for record in prepared["kanji_digit_runs"]:
                    a, b = record["span"]
                    self.assertIn((a, b, text[a:b]), prepared["units"])
                    self.assertIsNone(record["reading"])
                    self.assertIn(record["status"], {"needs_kanji_numeral_context", "intentionally_unannotated_kanji_numeral"})
                    runs[text[a:b]] = record["status"] == "needs_kanji_numeral_context"
                self.assertEqual(runs, expected)

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "reviewed.json"
            source.write_text(json.dumps([dict(surface="四六時中", reading="シロクジチュウ", sudachi=dict(
                connection=5, right_connection=5, cost=0, pos=["副詞", "*", "*", "*", "*", "*"]))]))
            tokenizer = annotation_dictionary(source=source, directory=root).create()
            prepared = prepare_annotation("四六時中、心を巡ります。", lambda text: tokenizer.tokenize(text, SplitMode.B))
            self.assertEqual(prepared["units"][0], (0, 4, "四六時中"))
            self.assertEqual(prepared["kanji_digit_runs"], [])

    def test_place_values_keep_digits_and_lexical_uses_intact(self):
        for expected in ("二十｜一", "百｜二十｜三", "一｜万｜円", "一｜億｜二千｜万｜円",
                         "二十｜三｜万｜三千｜五百｜六十｜七", "二十｜人", "二十｜一｜人", "第｜十｜一｜回",
                         "二〇二六", "一〇万｜円", "二十歳", "八百万", "万年雪", "四万｜温泉",
                         "四｜万｜円", "十二｜ヶ｜乢", "十｜一｜十｜一"):
            with self.subTest(expected=expected):
                text = expected.replace("｜", "")
                row = prepare_fixed_annotation(text)
                self.assertEqual("｜".join(u[2] for u in row["units"]), expected)

    def test_four_digit_sections_after_large_places(self):
        from yomi_boundary_correction import protected_numeric_spans
        from yomi_reading_pilot import reading_view
        for expected, digits in (("約｜二｜万｜五〇〇〇｜人", ["五〇〇〇"]),
                                 ("二｜億｜三〇〇〇｜万｜五〇〇〇｜円", ["三〇〇〇", "五〇〇〇"]),
                                 ("二十｜三｜万｜五六七八｜円", ["五六七八"]),
                                 ("二｜万｜〇五〇〇｜人", ["〇五〇〇"])):
            with self.subTest(expected=expected):
                text = expected.replace("｜", "")
                row = prepare_fixed_annotation(text)
                self.assertEqual("｜".join(u[2] for u in row["units"]), expected)
                _, records = reading_view(row, row["units"])
                self.assertEqual([r["surface"] for r in records if r["method"] ==
                                  "intentionally_unannotated_kanji_numeral"], digits)
                protected = protected_numeric_spans(row, sudachi_b(reviewed=True)(text))
                for r in records:
                    if r["surface"] in digits:
                        self.assertIn(r["span"], protected)
                        self.assertNotIn("number", r)
                        self.assertIsNone(r["reading"])

    def test_song_title_count_preserves_lexical_kyokumoku(self):
        tokenize = sudachi_b(reviewed=True)
        for text, expected in (
            ("曲目一覧", ["曲目", "一覧"]),
            ("1曲目", ["1", "曲", "目"]),
            ("２曲目", ["２", "曲", "目"]),
            ("二十三曲目", ["二十", "三", "曲", "目"]),
            ("何曲目", ["何", "曲", "目"]),
        ):
            with self.subTest(text=text):
                self.assertIn(("曲目", "キョクモク"),
                              [(m.surface(), m.reading_form()) for m in tokenize(text)])
                prepared = prepare_annotation(text, tokenize)
                self.assertEqual([unit[2] for unit in prepared["units"]], expected)
                if expected[-1] == "目":
                    _, protected = numeric_postprocess(text, prepared["units"], tokenize(text))
                    self.assertIn((len(text) - 1, len(text) - 1), protected)

    def test_numeric_commas_in_digit_lists_preserve_both_edges(self):
        for text, expected in (
            ("34、5", ["34", "、", "5"]),
            ("３４、5、６", ["３４", "、", "5", "、", "６"]),
            ("34,500、３４．５", ["34,500", "、", "３４．５"]),
            ("34、名", ["34、名"]),
        ):
            with self.subTest(text=text):
                result, protected = numeric_postprocess(text, [(0, len(text), text)])
                self.assertEqual([word for _, _, word in result], expected)
                for start, end, word in result:
                    if word == "、":
                        self.assertIn((start, end), protected)

    def test_numeric_postprocessing_without_corpus_evidence(self):
        tokenize = sudachi_b()
        for text, expected in (
            ("もう１つは", ["もう", "１つ", "は"]),
            ("14日間", ["14日", "間"]),
            ("5、6日", ["5", "、", "6", "日"]),
            ("34、5歳", ["34", "、", "5", "歳"]),
            ("34,500、34.5", ["34,500", "、", "34.5"]),
            ("2〜3日", ["2", "〜", "3", "日"]),
            ("3つ星ホテル", ["3つ星", "ホテル"]),
            ("12つ", ["12", "つ"]),
            ("23万円", ["23", "万", "円"]),
            ("１，２３４．５万円", ["１，２３４．５", "万", "円"]),
            ("1度", ["1", "度"]),
            ("1度に", ["1", "度", "に"]),
            ("1stステージ", ["1st", "ステージ"]),
            ("3rdシングル", ["3rd", "シングル"]),
            ("11thシーズン", ["11th", "シーズン"]),
            ("21stシーズン", ["21st", "シーズン"]),
            ("２３ＲＤアルバム", ["２３ＲＤ", "アルバム"]),
            ("1本", ["1", "本"]),
            ("100均商品", ["100均", "商品"]),
            ("１００均リメイク", ["１００均", "リメイク"]),
            ("100均一", ["100", "均一"]),
            ("1100均", ["1100", "均"]),
            ("第1人者", ["第", "1", "人", "者"]),
            ("5.2日", ["5.2", "日"]),
            ("20日経平均", ["20", "日", "経", "平均"]),
            ("20日経った", ["20日", "経った"]),
            ("日間賀島", ["日間", "賀島"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([unit[2] for unit in prepare_units(text, tokenize)], expected)

        text = "5、6日"
        units = [(0, 1, "5"), (1, 2, "、"), (2, 4, "6日")]
        baseline, numeric_spans = numeric_postprocess(text, units)
        evidence = Support({"6日": 50}, {("、", "6日"): 10})
        hybrid, decisions = combine(text, baseline, units, (), evidence, numeric_spans=numeric_spans)
        self.assertEqual(hybrid, [(0, 1, "5"), (1, 2, "、"), (2, 3, "6"), (3, 4, "日")])
        self.assertEqual(decisions[0]["reason"], "protected_boundary")

    def test_hybrid_protects_verb_ending_with_observed_competing_boundaries(self):
        tokenize = sudachi_b()
        text = "切ってくれた。"
        baseline = prepare_units(text, tokenize)
        preferred = [(0, 2, "切っ"), (2, 3, "て"), *baseline[1:]]
        raw = [(m.begin(), m.end(), m.surface(), m.part_of_speech()) for m in tokenize(text)]
        evidence = Support({"切っ": 9, "て": 90}, {(None, "切っ"): 2, ("切っ", "て"): 7})
        output, decisions = combine(text, baseline, preferred, raw, evidence)
        self.assertEqual(output, baseline)
        self.assertEqual(decisions[0]["reason"], "protected_boundary")


if __name__ == "__main__":
    unittest.main()
