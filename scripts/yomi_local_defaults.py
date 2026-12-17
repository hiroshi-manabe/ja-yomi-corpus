"""Local reading preferences. These never replace a successful API or human reading."""
import re
import unicodedata

from bccwj_ruby import LATIN_LETTER_READINGS

WORDS = {
    "既存": "キゾン", "施工": "セコウ", "明日": "アシタ", "明後日": "アサッテ", "一昨日": "オトトイ",
    "その後": "ソノゴ", "富士山": "フジサン", "道産": "ドウサン", "日本軍": "ニホングン",
    "山道": "ヤマミチ", "鶏肉": "トリニク", "焼売": "シュウマイ", "姉弟": "キョウダイ",
    "上半期": "カミハンキ", "下半期": "シモハンキ", "精一杯": "セイイッパイ",
    "発着": "ハッチャク", "業界": "ギョウカイ", "石英": "セキエイ",
    "白粉": "オシロイ", "沿い": "ゾイ",
    "JavaScript": "ジャバスクリプト", "iPad": "アイパッド",
    "GW": "ゴールデンウィーク", "GoPro": "ゴープロ", "VIP": "ビップ",
    "YouTube": "ユーチューブ", "Google": "グーグル", "Twitter": "ツイッター",
    "Facebook": "フェイスブック", "Instagram": "インスタグラム", "LINE": "ライン",
    "Amazon": "アマゾン", "Android": "アンドロイド", "Windows": "ウィンドウズ",
    "UiPath": "ユーアイパス", "DropBox": "ドロップボックス", "Dropbox": "ドロップボックス",
    "trans": "トランス", "cis": "シス", "NetRecorder": "ネットレコーダー",
    "GRANDIT": "グランディット", "TableModel": "テーブルモデル", "Fibee": "ファイビー",
    "germinoma": "ジャーミノーマ", "donuts": "ドーナツ", "Ichiban": "イチバン",
    "DJ": "ディージェイ", "TV": "テレビ", "ｒｐｍ": "アールピーエム",
    "goo": "グー", "S&B": "エスアンドビー", "rpm": "アールピーエム",
}
PLACES = {"万": "マン", "億": "オク", "兆": "チョウ"}
TSU = dict(zip("123456789", "ヒトツ フタツ ミッツ ヨッツ イツツ ムッツ ナナツ ヤッツ ココノツ".split()))
DIGITS = dict(zip("一二三四五六七八九十", "1234567890"))
H_COUNTERS = {
    "本": "ホン", "匹": "ヒキ", "杯": "ハイ", "泊": "ハク", "発": "ハツ",
    "票": "ヒョウ", "歩": "ホ", "敗": "ハイ",
}
VOICED = str.maketrans("ハヒフヘホ", "バビブベボ")
PLOSIVE = str.maketrans("ハヒフヘホ", "パピプペポ")
GEMINATE = set("週 週間 本 冊 匹 個 杯 発 泊 戦 か月 ヶ月 カ月 箇月 投 階 党 脚 棟 軒 ヶ所 箇所 回 歩 章 通 点 件 切 曲 着 敗 票".split())
PEOPLE = re.compile(r"方(?:が(?:いらっしゃ|居|い[るたまれ])|[はもへにをの、。）】]|向け|限定|$)")
DIRECTION = re.compile(r"(?:上|下|左|右|東|西|南|北|後ろ|前|奥|裏|最後|最初|近く|自分|こと|こちら|そちら|あちら)の$")
COMPANY = set(("航空 制作 派遣 FX プロデュース 運営 物流 流通 金融 合弁 缶詰 調査 リフォーム "
               "グループ 旅行 建設 不動産 保険 管理 証券 鉄道 放送 広告 販売 開発 運送 通信 製薬 "
               "製作 印刷 出版 自動車 商事 投資 株式 有限 合同").split())
COMPARE = re.compile(r"方(?:が(?:良|よ|いい|早|安|高|大|小|楽|便利|安全)|[にへ](?:行|向か|進|移動)|を向)")
NOUN_END = re.compile(r"[一-龥々ァ-ヶーA-Za-z]$")
TIME = set("時 時半 分 秒 年 月 歳 上旬 中旬 下旬 後 日 か月 頃 正午 昼 夕方 春 夏 秋 冬".split())


def numeric_reading(prev, word, after):
    digit = DIGITS.get(prev)
    if prev.isascii() and prev.isdecimal():
        digit = prev[-1]
    if not digit or prev == "0" or prev.endswith("000"):
        return None
    if word == "分":
        if after.startswith("の") or prev in DIGITS:
            return None
        return "プン" if digit in "013468" else "フン"
    if word == "棟":
        return "トウ"
    if word == "発" and after.startswith(("車", "着")):
        return None
    if word in H_COUNTERS:
        base = H_COUNTERS[word]
        if digit in "0168" or (digit == "3" and word in {"泊", "発", "票", "歩", "敗"}):
            return base.translate(PLOSIVE)
        if digit == "3" and word in {"本", "匹", "杯"}:
            return base.translate(VOICED)
        return base
    return None


def duration_context(text, start, previous, after):
    if previous == "月" or text.endswith("月", 0, start):
        return False
    return (previous in {"丸", "中", "約", "ほぼ", "たった"}
            or after.startswith(("あたり", "につき", "を通して", "だけ", "のなか"))
            or text.endswith(("しい", "いい", "よい", "な"), 0, start))


def local_defaults(text, units):
    result = {}
    for i, (a, z, word) in enumerate(units):
        prev = units[i - 1][2] if i else ""
        nxt = units[i + 1][2] if i + 1 < len(units) else ""
        after = text[z:z + 12]
        reading = WORDS.get(word)
        if word in {"1日", "１日"} and duration_context(text, a, prev, after):
            reading = "イチニチ"
        elif word == "一日" and not text.endswith("月", 0, a) and not after.startswith(("付", "生まれ")):
            reading = "イチニチ"
        elif word == "時計" and prev in {"概日", "体内", "腕", "花", "ブランド", "砂", "柱", "置き", "掛け"}:
            reading = "ドケイ"
        elif word == "牛" and prev in {"近江", "信州", "神戸", "いわて", "飛騨", "佐賀", "米沢", "仙台"}:
            reading = "ギュウ"
        elif word == "研究所" and prev and NOUN_END.search(prev) and prev != "理化学":
            reading = "ケンキュウジョ"
        elif word == "箱" and (prev.isdecimal() or prev in {"", "、", "の", "に", "を", "な", "は", "と", "が", "この", "その"}):
            reading = "ハコ"
        elif word == "行って" and prev in {"で", "は", "ながら", "一切", "おいて", "しっかり"} and after.startswith(("い", "おり", "おります")):
            reading = "オコナッテ"
        elif word == "何" and after.startswith(("か", "も", "を", "に", "が", "は", "より", "し", "？", "！")):
            reading = "ナニ"
        elif word == "方":
            if prev in {"先生", "皆様", "お母さん", "お父さん", "先輩"}:
                reading = "ガタ"
            elif prev == "の" and (COMPARE.match(text, a) or DIRECTION.search(text[max(0, a - 6):a])):
                reading = "ホウ"
            elif (prev.endswith(("な", "る", "た", "ない", "い", "す", "の"))
                  and PEOPLE.match(text, a) and not after.startswith(("に向か", "に走", "に移"))):
                reading = "カタ"
        elif word == "他" and prev != "その" and after.startswith(("の", "に", "、", "は", "と", "で")):
            reading = "ホカ"
        elif word in PLACES and prev.isdecimal():
            reading = PLACES[word]
        elif word == "一" and nxt in GEMINATE:
            reading = "イッ"
        elif word == "川内" and nxt == "原発":
            reading = "センダイ"
        elif word == "原発" and prev == "川内":
            reading = "ゲンパツ"
        elif word in {"紅", "薔薇"} and nxt == "石英":
            reading = "ベニ" if word == "紅" else "バラ"
        elif word == "その後" and after.startswith(("は", "に", "から")):
            reading = None
        elif word == "明日" and after.startswith(("午後", "午前", "に控え")):
            reading = None
        elif word == "日" and prev in {"掲載", "休業", "開講", "入稿", "開設", "出願", "訪問", "抽選", "授業", "発売", "終了", "開催"}:
            reading = "ビ"
        elif word == "作り" and prev in {"作品", "チーム", "体制", "仲間", "製品", "食事", "思い出", "資料", "お菓子", "料理", "コミュニティ"}:
            reading = "ヅクリ"
        elif word == "GB" and prev.isdecimal():
            reading = "ギガバイト"
        elif word == "回" and prev.isdecimal():
            reading = "カイ"
        elif word == "頃" and (prev in TIME or prev.isdecimal()):
            reading = "ゴロ"
        elif word == "会社" and prev in COMPANY and (prev == "株式" or not after.startswith(("説明", "概要", "情報", "案内"))):
            reading = "ガイシャ"
        elif word == "好き" and NOUN_END.search(prev) and prev not in {"大", "超", "一番", "番", "結構", "全然", "何故", "等", "言葉", "角度"}:
            if not after.startswith(("？", "?")):
                reading = "ズキ"
        elif word == "通り" and prev in {"いつも", "通常", "海岸", "予報", "例年", "予定", "思惑", "計画", "想像", "順路", "写真", "手本", "指示", "期待", "希望", "注文"}:
            reading = "ドオリ"
        elif word == "不足" and prev in {"運動", "睡眠", "経験", "説明", "練習", "準備", "人手", "栄養", "知識", "水分", "勉強"}:
            reading = "ブソク"
        elif word in H_COUNTERS or word in {"分", "棟"}:
            if not (word == "発" and re.search(r"[時:：][０-９0-9]+$", text[:a])):
                reading = numeric_reading(unicodedata.normalize("NFKC", prev), word, after)
        elif len(word) == 2 and word.endswith("つ"):
            reading = TSU.get(unicodedata.normalize("NFKC", word[0]))
        if reading:
            result[a, z] = reading
    return result


def alphabet_fallback(surface):
    """Spell short initialisms only when Sudachi and quantity rules gave no reading."""
    letters = unicodedata.normalize("NFKC", surface)
    if re.fullmatch("[A-Z]{1,5}", letters):
        return "".join("ジェイ" if c == "J" and len(letters) > 1 else LATIN_LETTER_READINGS[c]
                       for c in letters)
    return None
