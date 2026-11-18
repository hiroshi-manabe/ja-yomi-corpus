import unittest

import tutoring_reuse as copy


def document(place):
    return (f"{place}に着いた。{place}から{place}へ歩いた。{place}を回った。"
            f"{place}を通った。{place}を出た。\n"
            f"|地名||{place}|\n|ユウビンバンゴウ||000-1111|\n|住所など||見本県{place}|\n"
            "説明を読む\n先生と話す。教室が開く。")


class RegisteredCopy(unittest.TestCase):
    def setUp(self):
        self.record = {"text": document("野路東"), "url": "https://example.org/town"}
        self.rules = {
            "hostname_sha256": copy.signature("example.org"),
            "intro_normalized_sha256": copy.signature(document("{PLACE}").splitlines()[0]),
            "heading_sha256": copy.signature("説明を読む"),
            "later_confirmed": {copy.signature("先生と話す。"): {}},
        }

    def test_exact_per_place_and_position(self):
        for place in ("野路東", "山崎町神谷"):
            record = dict(self.record, text=document(place))
            output = copy.matched_spans(record, self.rules)
            self.assertEqual(len(output), 6)
            self.assertEqual([record["text"][s:e] for (s,e),kind in output.items()
                              if kind == "repeated_later_promotion"], ["先生と話す。"])
            self.assertNotIn("教室が開く。", [record["text"][s:e] for s,e in output])

    def test_table_identity_and_exact_intro_required(self):
        orig = self.record["text"]
        bad = (orig.replace("|地名||野路東|", "|地名||山崎町神谷|"),
               orig.replace("|住所など||見本県野路東|", "|住所など||見本県山崎町神谷|"),
               orig.replace("000-1111", "0001111"), orig + "\n|地名||野路東|",
               orig.replace("回った。", "回る。"), orig.replace("野路東から", "別町から"))
        for text in bad:
            self.assertEqual(copy.matched_spans(dict(self.record, text=text), self.rules), {})
        self.assertEqual(copy.matched_spans(dict(self.record, url="https://other.org"), self.rules), {})

    def test_outside_authorized_position_is_preserved(self):
        for extra in ("説明を読む\n先生と話す。\n別の本文", "別の見出し\n先生と話す。"):
            text = self.record["text"].rsplit("説明を読む", 1)[0] + extra
            self.assertEqual(set(copy.matched_spans(dict(self.record, text=text), self.rules).values()),
                             {"localized_introduction"})

    def test_off_register_intro_and_heading_do_not_extend_scope(self):
        record = dict(self.record, text=document("架空の検査用地名"))
        self.assertEqual(set(copy.matched_spans(record, self.rules).values()), {"repeated_later_promotion"})
        text = document("野路東").replace("説明を読む\n", "他の段落\n先生と話す。\n説明を読む\n")
        output = copy.matched_spans(dict(self.record,text=text), self.rules)
        repeated = [(start,end) for (start,end),kind in output.items() if kind=="repeated_later_promotion"]
        self.assertEqual(repeated,[(text.rindex("先生と話す。"), text.rindex("先生と話す。")+len("先生と話す。"))])

    def test_nine_public_reviewed_rows_are_in_reserved_neighborhoods(self):
        reserved = copy.reserved_rows()
        reviewed = [row for row in reserved if copy.reviewed_public_row(row)]
        self.assertEqual(len(reviewed),9)
        self.assertEqual(len(reserved),288)
