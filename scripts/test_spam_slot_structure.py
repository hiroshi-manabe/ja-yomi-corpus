import unittest

from spam_slot_structure import slot_structure_findings


class SlotStructureTests(unittest.TestCase):
    def test_name_fortune_combines_age_blocks_and_arbitrary_paired_fields(self):
        body = ("姓名判断\n誕生から10代の運勢\n10代から20代の運勢\n20代から30代の運勢\n"
                "吉運の相性\n凶運の相性\n人物\n優しい山田さん\n小鼻の高いB・Y(イニシャル)\n"
                "アイテム\n細い定規\n安価な冷蔵庫\nスポット\n丸い学校\n静かな果樹園")
        rule = "name-fortune-with-generated-person-item-place-pairs"
        self.assertIn(rule, list(slot_structure_findings(body)))
        self.assertNotIn(rule, list(slot_structure_findings(body.split("吉運の相性")[0])))
        self.assertNotIn(rule, list(slot_structure_findings(body.replace("細い定規\n安価な冷蔵庫", "緑色のハンカチ\n白い財布"))))
        self.assertNotIn(rule, list(slot_structure_findings(body.replace("優しい山田さん", "友達と相談する"))))

    def test_geo_search_padding_without_rejecting_multi_city_job_listings(self):
        rule = "local-offer-filled-with-interchangeable-search-queries"
        geography = "根岸駅周辺の求人、水戸駅付近の転職、十日町駅近くの募集、浦和駅周辺のアルバイト"
        copy = geography + "などが検索されています。いろいろ検索してみましょう。"
        self.assertIn(rule, list(slot_structure_findings(copy)))
        self.assertNotIn(rule, list(slot_structure_findings(geography + "。応募資格:普通免許、時給1,300円です。")))
        self.assertNotIn(rule, list(slot_structure_findings(geography + "。" * 1200 + "検索されています。いろいろ検索してみましょう。")))

    def test_locality_substitutions_preserve_employers_job_details(self):
        body = "\n".join(f"当サイトは{city}の女性向け高収入案内、{city}ヘルプ求人サイトです。"
                         for city in ("熱海市", "下田市", "三島市", "焼津市"))
        rule = "recruitment-doorway-with-rotating-heading-or-audience-slots"
        self.assertIn(rule, list(slot_structure_findings(body)))
        self.assertNotIn(rule, list(slot_structure_findings(body.replace("当サイトは", "勤務先は"))))

    def test_reader_address_with_signup_only_is_distinct_from_a_real_workplace(self):
        rule = "recruitment-pitch-with-reader-address-in-place-of-a-vacancy"
        text = ("南郡 花木町東の保育求人\n南郡 花木町東にお住まいの皆様へ\n"
                "|ご案内||お住まいの住所情報|\n|郵便番号||〒101-1234|\n"
                "|住所(ひらがな)||みなみぐんはなきちょうひがし|\n|ご登録はこちらから|")
        self.assertIn(rule, list(slot_structure_findings(text)))
        self.assertNotIn(rule, list(slot_structure_findings(text.replace("お住まいの住所情報", "事業所の住所情報"))))
        self.assertNotIn(rule, list(slot_structure_findings(text + "\n勤務時間: 9時から17時まで")))
