import unittest

from yomi_arabic_counter_review import (ASTRA_COUNTER_REVIEW, FIRST_ARABIC_COUNTER,
                                         mark_arabic_counters, reconcile_arabic_counters)


def example(number, text, reading="ゴク", source="compound_cache", state="bulk"):
    cut = len(text) - 1
    changes = [ASTRA_COUNTER_REVIEW] if source == "fresh" else []
    right = dict(surface=text[-1], reading=reading, start=cut, end=cut+1, changes=changes)
    row = dict(number=number, status="draft", text=text, units=[
        dict(surface=text[:cut], start=0, end=cut, changes=[], reading=None), right])
    receipt = dict(rows=[dict(number=number, text=text, units=[dict(
        span=[cut, cut+1], surface=text[-1], rendaku=dict(counter=True, source=source, reading=reading))])])
    return dict(number=number, state=state, sentences=[row]), receipt, right


class ArabicCounterReviewTest(unittest.TestCase):
    def test_fun_expectation_requires_astra_and_keeps_independent_reasons(self):
        for number, suffix, reading, expected in (
                ("３", "の１", "ブン", []), ("10", "の一", "ブン", []),
                ("30", "の番組", "プン", []), ("0", "", "フン", []),
                ("12", "の3線利用", "フン", [ASTRA_COUNTER_REVIEW]),
                ("30", "", "フン", [ASTRA_COUNTER_REVIEW]),
                ("3.0", "", "プン", [FIRST_ARABIC_COUNTER]),
                ("12", "", "フン", [FIRST_ARABIC_COUNTER])):
            doc, receipt, right = example(1, number + "分", reading)
            doc["sentences"][0]["text"] += suffix
            receipt["rows"][0]["text"] += suffix
            right["changes"] = ["Boundary correction"]
            if not expected:
                right["changes"].extend(["Reading differs from prepared Sudachi", "Reading review"])
            self.assertFalse(mark_arabic_counters(doc, {}, dict(rows=[])))
            ledger = {}
            mark_arabic_counters(doc, ledger, receipt)
            self.assertEqual(right["changes"], ["Boundary correction", *expected])
            self.assertFalse(mark_arabic_counters(doc, ledger, receipt))

    def test_fixed_place_values_need_no_first_review(self):
        for text, reading in [("１万", "マン"), ("8億", "オク"), ("10兆", "チョウ"),
                              ("3百", "ビャク"), ("３千", "ゼン")]:
            for source in ("fresh", "compound_cache"):
                ledger = {}
                doc, receipt, right = example(1, text, reading, source)
                right["changes"].insert(0, "Boundary correction")
                mark_arabic_counters(doc, ledger, receipt)
                expected = text[-1] in "百千"
                self.assertEqual(bool(ledger), expected)
                self.assertEqual(right["changes"], ["Boundary correction"] + ([FIRST_ARABIC_COUNTER] if expected else []))
                self.assertFalse(mark_arabic_counters(doc, ledger, receipt))

    def test_review_depends_on_reading_and_number_ending_only(self):
        ledger = {}
        for n, (text, reading, source, first) in enumerate([
                ("３００石", "ゴク", "request_cache", True),
                ("100石", "ゴク", "fresh", False),
                ("300石", "コク", "compound_cache", True),
                ("3000石", "ゴク", "compound_cache", True),
                ("300石", "ゴク", "compound_cache", False)]):
            doc, receipt, right = example(n, text, reading, source)
            right["changes"].insert(0, "Boundary correction")
            mark_arabic_counters(doc, ledger, receipt)
            self.assertEqual(right["changes"], ["Boundary correction"] + ([FIRST_ARABIC_COUNTER] if first else []))
            self.assertFalse(mark_arabic_counters(doc, ledger, receipt))
        self.assertEqual(len(ledger), 3)

    def test_human_correction_skip_and_out_of_order_approval(self):
        for action in ("correct", "skip", "approve_second"):
            ledger, entries = {}, []
            index = dict(arabic_counter_reviews=ledger, documents=entries)
            docs = {}
            for n in (1, 2):
                doc, receipt, right = example(n, "300石")
                mark_arabic_counters(doc, ledger, receipt)
                docs[n] = doc
                entries.append(dict(number=n, state="bulk"))
            n = 2 if action == "approve_second" else 1
            entries[n-1]["state"] = docs[n]["state"] = "completed"
            if action == "correct":
                docs[n]["sentences"][0]["units"][1]["reading"] = "コク"
            if action == "skip":
                docs[n]["sentences"][0]["status"] = "skip_manual"
            edited = {n: docs[n]}
            reconcile_arabic_counters(index, edited, docs.get, lambda doc: doc.update(revision="new"))
            self.assertEqual(edited[3-n]["sentences"][0]["units"][1]["changes"],
                             [] if n == 2 else [FIRST_ARABIC_COUNTER])
            self.assertEqual(sum(v is True for v in ledger.values()), int(action != "skip"))
            if action == "correct":
                doc, receipt, right = example(3, "100石", "コク")
                mark_arabic_counters(doc, ledger, receipt)
                self.assertFalse(right["changes"])

    def test_context_exceptions_and_missing_receipts(self):
        ledger = {}
        for n in (1, 2):
            doc, receipt, right = example(n, "3品", "ピン", "fresh")
            mark_arabic_counters(doc, ledger, receipt)
            self.assertEqual(right["changes"], [ASTRA_COUNTER_REVIEW])
        doc, receipt, right = example(3, "300石")
        mark_arabic_counters(doc, ledger, dict(rows=[]))
        self.assertFalse(ledger)
        doc["state"] = "completed"
        mark_arabic_counters(doc, ledger, receipt)
        self.assertEqual(list(ledger.values()), [True])
        self.assertFalse(right["changes"])
