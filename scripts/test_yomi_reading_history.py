import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import run_yomi_batch
from yomi_reading_history import frequent_readings
from yomi_reading_pilot import assign_prepared_rows, prefill_frequent_readings, reading_view
from yomi_rendaku_review import candidate_pairs


def draft(number, *words):
    text = "".join(w for w, _ in words)
    spans, metadata = [], []
    start = 0
    for word, kana in words:
        spans.append([start, start + len(word), word])
        metadata.append(dict(reading=kana))
        start += len(word)
    view, units = reading_view(dict(text=text, kaomoji_spans=[], kanji_digit_runs=[]), list(map(tuple, spans)))
    return dict(number=number, text=text, api_view=view, status="draft", units=units,
                sudachi_baseline=dict(sudachi_b=spans, sudachi_meta=metadata))


class ReadingHistoryTest(unittest.TestCase):
    def test_unanimous_approved_evidence_and_dictionary_gates(self):
        with TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            (bundle / "documents").mkdir()
            entries = []
            for i in range(23):
                state = "completed" if i < 21 else ("detail" if i == 21 else "bulk")
                entries.append(dict(number=i, revision="r", state=state))
                units = []
                for word in ("時間", "未満", "少数", "別読", "固有", "複数", "不明", "登録", "未決", "二月", "時", "A社"):
                    count = 2 + (i < 10)
                    if word == "未満" and i == 0:
                        count -= 1
                    if word == "少数":
                        count = 3 if i < 19 else 0
                    kana = "ベツ" if i >= 20 or (word == "別読" and i == 1) else "ジカン"
                    units.extend([dict(surface=word, reading=kana, target=True,
                                       review=["uncertain"] if word == "未決" else [])] * count)
                rows = [dict(status="draft", units=units), dict(status="skip_source", units=[
                    dict(surface="時間", reading="ベツ", target=True)])]
                (bundle / "documents" / f"{i}.json").write_text(json.dumps(
                    dict(revision="r", skipped=(i == 20), sentences=rows)))
            (bundle / "index.json").write_text(json.dumps(dict(documents=entries)))

            def lookup(word):
                entry = Mock()
                entry.dictionary_id.return_value = int(word == "登録")
                entry.part_of_speech.return_value = ("名詞", "固有名詞" if word == "固有" else "普通名詞")
                return [entry]

            with (patch("yomi_reading_history.annotation_dictionary") as dictionary,
                  patch("yomi_reading_history.dictionary_readings", side_effect=lambda w, _: {
                      "複数": ("ジカン", "ベツ"), "不明": ("ベツ",)}.get(w, ("ジカン",)))):
                dictionary.return_value.lookup.side_effect = lookup
                self.assertEqual(frequent_readings(bundle), {"時間": "ジカン"})

    def test_group_pins_history_even_if_reviews_change(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "worker/checkout/docs"
            docs.mkdir(parents=True)
            (docs / "index.json").touch()
            with (patch.object(run_yomi_batch, "REVIEW_IMPORT", root),
                  patch.object(run_yomi_batch, "PAGES_LOCK", root / "pages.lock"),
                  patch.object(run_yomi_batch, "frequent_readings", side_effect=[{"時間": "ジカン"}, {}])):
                self.assertEqual(run_yomi_batch.pinned_reading_defaults(root), {"時間": "ジカン"})
                self.assertEqual(run_yomi_batch.pinned_reading_defaults(root), {"時間": "ジカン"})
                second = root / "next"
                second.mkdir()
                self.assertEqual(run_yomi_batch.pinned_reading_defaults(second), {})

    def test_exact_span_and_reading_required_and_name_has_priority(self):
        rows = [draft(i, ("男性", "ダンセイ"), ("１号", "イチゴウ")) for i in range(1, 7)]
        rows[0]["sudachi_baseline"]["sudachi_b"][0] = [0, 1, "男"]
        rows[1]["sudachi_baseline"]["sudachi_meta"][0]["prepared_reading"] = "ベツ"
        rows[2]["units"][0]["fixed_reading"] = "ベツ"
        rows[3]["units"][0]["repeated_reading_peer"] = True
        names = {"男性１号": dict(parts=["男性１号"], readings=[""], lines=["5"])}
        prefill_frequent_readings(rows, {"男性": "ダンセイ"}, [dict(numbers=["5"], names=names)])
        self.assertEqual([row["number"] for row in rows if row["units"][0].get("history_reading")], [6])

    @patch("yomi_reading_pilot.APIQueryCache")
    @patch("yomi_reading_pilot.screen_masking", return_value={"rows": []})
    @patch("yomi_reading_pilot.chat_query")
    def test_only_labels_disappear_and_counter_still_reaches_astra(self, ask, _mask, _cache):
        rows = [draft(1, ("時間", "ジカン"), ("内", "ナイ")), draft(2, ("時間", "ジカン")),
                draft(3, ("3", "サン"), ("分間", "フンカン"))]
        def reply(cache, body, parse, **kwargs):
            self.assertEqual(json.loads(body["messages"][1]["content"]), {"1": "時間 [2:内]"})
            payload = json.dumps({"1": {"2": "ナイ?"}})
            return parse(dict(choices=[dict(finish_reason="stop", message=dict(content=payload))], usage={})), False
        ask.side_effect = reply
        result = assign_prepared_rows(rows, retain_masked=True, reading_defaults={"時間": "ジカン", "分間": "フンカン"})
        ask.assert_called_once()
        self.assertEqual(result["rows"][0]["units"][1]["review"], ["uncertain_reading"])
        self.assertEqual(rows[1]["ruby"][0]["reading"], "ジカン")
        self.assertNotIn("api_reading", rows[1]["units"][0])
        pair, = candidate_pairs([rows[2]], lambda w: ("フン", "プン") if w == "分" else (),
                                is_counter=lambda w: w == "分")
        self.assertEqual(pair["marked"], "⟦3｜分⟧間")
        self.assertEqual(pair["id"], "3.1")

    @patch("yomi_reading_pilot.APIQueryCache")
    @patch("yomi_reading_pilot.screen_masking", return_value={"rows": []})
    @patch("yomi_reading_pilot.chat_query")
    def test_retry_does_not_replace_prefills_and_rendaku_still_runs(self, ask, _mask, _cache):
        row = draft(1, ("木の葉", "コノハ"), ("滑り", "スベリ"))

        def reply(cache, body, parse, **kwargs):
            self.assertEqual(json.loads(body["messages"][1]["content"]), {"1": "[1:木の葉] 滑り"})
            if ask.call_count == 2:
                self.assertIn('Answer only these sentence IDs and unit numbers: {"1": ["1"]}',
                              body["messages"][0]["content"])
            payload = {"1": {"1": "?" if ask.call_count == 1 else "コノハ", "2": "ズベリ"}}
            return parse(dict(choices=[dict(finish_reason="stop", message=dict(content=json.dumps(payload)))],
                              usage={})), False

        ask.side_effect = reply
        assign_prepared_rows([row], retain_masked=True, reading_defaults={"滑り": "スベリ"})
        self.assertEqual(ask.call_count, 2)
        self.assertEqual([u["reading"] for u in row["units"]], ["コノハ", "スベリ"])
        pair, = candidate_pairs([row], lambda w: ("スベリ", "ズベリ"))
        self.assertEqual(pair["marked"], "⟦木の葉｜滑り⟧")
