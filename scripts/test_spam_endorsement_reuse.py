import hashlib
import json
from unittest import TestCase, main
from unittest.mock import patch

import spam_endorsement_reuse as endorsements


class EndorsementReuseTests(TestCase):
    # Authored examples. The references below carry invented copy for invented products.
    first = "売れている理由を探すと実践した人の評価を生かした効果があるようです。"
    second = "他では得られない価値があるから体験して参考にできると確信しました。"
    pitch = "\n".join((
        "手製万華鏡づくり教材 について、公開直後から評判の方法を調べてみました。",
        first,
        "体験者の口コミや個人の感想を一通りチェックしてみると、知らない話を多く聞きました。",
        second,
        "手製万華鏡づくり教材 は初心者にもおすすめできそうです。",
    ))

    def bank(self, second_site):
        items = {k: {"michellegeorgiana.com"} for _, k in endorsements.line_fragments(self.first)}
        items.update({k: {second_site} for _, k in endorsements.line_fragments(self.second)})
        return patch.object(endorsements, "fingerprint_sources", return_value=items)

    def test_borrowed_appeals_for_an_unseen_product_and_host(self):
        with self.bank("astgo.org"):
            self.assertTrue(endorsements.recombined_endorsement(self.pitch, "new.example"))

    def test_two_distinct_appeals_from_one_publication_do_not_corroborate(self):
        with self.bank("michellegeorgiana.com"):
            self.assertFalse(endorsements.recombined_endorsement(self.pitch, "new.example"))
        with self.bank("astgo.org"):
            self.assertFalse(endorsements.recombined_endorsement(self.pitch, "www.astgo.org"))
            self.assertFalse(endorsements.recombined_endorsement(self.pitch, "blog.astgo.org."))

    def test_same_phrase_repeated_on_several_lines_is_one_piece_of_evidence(self):
        bank = {k: {"michellegeorgiana.com", "astgo.org"} for _, k in endorsements.line_fragments(self.first)}
        with patch.object(endorsements, "fingerprint_sources", return_value=bank):
            self.assertFalse(endorsements.recombined_endorsement(self.pitch.replace(self.second, self.first), ""))

    def test_editorial_article_quoting_the_campaign_and_reviewers_own_prose(self):
        with self.bank("astgo.org"):
            quoted = self.pitch + "\n以上は当時の広告からの引用です。"
            self.assertFalse(endorsements.recombined_endorsement(quoted, "magazine.example"))
            review = self.pitch.replace(self.second, "実際に厚紙を切ってみました。説明書の目盛は二ミリほど長いようです。")
            self.assertFalse(endorsements.recombined_endorsement(review, "magazine.example"))
            unrelated = self.pitch.replace("手製万華鏡づくり教材 は", "私の姪は")
            self.assertFalse(endorsements.recombined_endorsement(unrelated, "magazine.example"))

    def test_published_bank_and_deterministic_regeneration(self):
        digest = hashlib.sha256(endorsements.BANK_PATH.read_bytes()).hexdigest()
        self.assertEqual(digest, "0dbe6d18b912980e9b52dbe2271c113e97d8d79d9573ba0274e244c0adfebf9f")
        records = dict.fromkeys(endorsements.REFERENCES, self.pitch)
        payload = endorsements.build_bank(records)
        self.assertEqual(payload, endorsements.build_bank(dict(reversed(records.items()))))
        self.assertEqual(set(json.loads(payload)), {str(row) for row in endorsements.REFERENCES})


if __name__ == "__main__":
    main()
