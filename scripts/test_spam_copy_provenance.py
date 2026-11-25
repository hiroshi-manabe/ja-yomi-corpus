import unittest

from audit_spam_copy_provenance import grouped_sample
from spam_copy_provenance import CopyIndex, copy_decision, credited_section, positive_source


HERITAGE = (
    "この集落では冬の朝に共同の作業場へ集まって、去年育てた作物の種を選り分ける仕事を続けています。"
    "川にかかる小さな橋のたもとには明治時代から使われてきた井戸があり、夏祭りの支度にも役立ちます。"
    "保存会では畑で見つかった農具を持ち寄って、使い方の分かる人から一つずつ当時の話を聞いています。"
)
SCIENCE = (
    "観測担当者は翌朝の天候が急変する可能性について、計器に残っていたわずかな偏りも含めて記録しました。"
    "海岸近くの観測所では夜明け前の風向きが大きく変わり、予測より早く雲が広がる様子が観察されました。"
    "各地から届いた写真には積乱雲の東側と西側で異なる模様が見られ、専門家は現地調査を進めています。"
)
SALES = "商品番号と商品コードをご確認ください。最安価格で発送します。"


def record(text, host):
    return {"text": text, "url": f"https://{host}/post", "dump": "example"}


def evaluate(text, sources):
    target = record(text, "target.example")
    index = CopyIndex({1: target})
    links = index.match(enumerate(sources, 2)).get(1, [])
    return target, links, copy_decision(target, links, len(index.samples[1]))


class SpamCopyProvenanceTests(unittest.TestCase):
    def test_distinct_uncredited_source_blocks_are_a_montage(self):
        raw = "㍻の記事です。\n" + HERITAGE + "\n" + SCIENCE
        target, peers, decision = evaluate(raw, [record(HERITAGE, "folk.example"),
                                                 record(SCIENCE, "weather.example")])
        self.assertEqual(decision["kind"], "uncredited_multi_source")
        self.assertEqual(target["text"][slice(*peers[0]["spans"][0])], HERITAGE.split("。")[0])

    def test_duplicate_reposts_do_not_count_as_different_blocks(self):
        _, _, decision = evaluate(HERITAGE, [record(HERITAGE, "license.example"),
                                              record(HERITAGE, "other.example")])
        self.assertEqual(decision["kind"], "uncredited_single_source")
        self.assertFalse(decision["block"])

    def test_credit_and_copy_correspondence_preserve_an_attributed_span(self):
        raw = ("出典：https://folk.example/article\n" + HERITAGE + "\n" + SCIENCE + SALES)
        target, peers, decision = evaluate(raw, [record(HERITAGE, "folk.example"),
                                                 record(SCIENCE, "weather.example")])
        self.assertEqual(decision["kind"], "uncredited_copy_with_separate_sales_block")
        start = raw.index(HERITAGE)
        end = raw.index("。", start) + 1
        self.assertTrue(credited_section(target, start, end, peers))
        self.assertIsNone(positive_source(target, decision))

    def test_edited_ends_can_still_supply_copy_evidence(self):
        target = record(HERITAGE, "target.example")
        edited = HERITAGE.replace("続けています", "実施しました").replace("立ちます", "つながります")
        edited = edited.replace("聞いています", "伺いました")
        source = record(edited, "source.example")
        self.assertEqual(CopyIndex({1: target}).match([(2, source)]), {})
        match = CopyIndex({1: target}, partial=True).match([(2, source)])[1][0]
        self.assertEqual(len(match["spans"]), 3)
        self.assertEqual(match["exact_spans"], [])

    def test_out_of_order_boilerplate_does_not_support_a_block(self):
        clauses = [s for s in HERITAGE.split("。") if s]
        _, peers, decision = evaluate(HERITAGE, [record("。".join(reversed(clauses)), "else.example")])
        self.assertEqual(decision["kind"], "no_reference_match")
        self.assertEqual(peers, [])

    def test_two_draws_can_exclude_shared_copied_groups(self):
        cases = [{"group": group, "url": f"https://host{i}.example/{i}"}
                 for i, group in enumerate(("a", "a", "b", "c"))]
        selected = grouped_sample(cases, 3, 1, {"host2.example"}, {"c"}, 1)
        self.assertEqual([case["group"] for case in selected], ["a"])
