"""Find sustained literary Japanese and individual historical spellings in source fragments."""

import re


# Older variants missing from exact single-character lookup in SudachiDict-core
# 20260428. Freeze the evidence so selection needs no installed dictionary.
OLD_GLYPH = re.compile(
    r"[壓醫壹鹽應歐毆假壞懷繪擴殼勸歡關顏歸戲犧據擧峽狹驅勳徑揭繼擊儉圈檢獻嚴效鑛號"
    r"碎雜參蠶贊殘齒兒濕舍寫獸縱肅處將燒稱剩壤孃釀觸寢愼盡醉隨髓樞聲攝竊專潛纖禪雙爭莊"
    r"搜插裝騷增臟屬墮帶滯臺擇擔膽斷彈遲鑄聽敕鎭遞轉盜鬪獨讀屆貳惱廢拜賣發髮拔蠻祕拂倂"
    r"邊寶沒飜默餘譽搖樣謠來賴覽兩獵壘勵靈齡歷曆爐勞灣]"
)
SPELLING_SUPPORT = re.compile(
    r"(?:して|で|に|から|と|も)ゐ[るたてらま]|(?:植|据|飢)ゑ[たるて]|"
    r"(?:思|云|言|食|買|吸|争|歌|使|習|問|出会|戦|笑|失|行|伺)(?:ふ(?=[、。！？と者人物の事こと]|$)|"
    r"ひ(?=[てけたり、。]|$)|は(?=[ずぬざな]|$)|へ(?=[ばど]|$))|"
    r"(?:考|答|控|支|数|堪|耐|備|與|与|例|整)へ[るたてずぬりけば]|(?:ととの|かな|なぞら)へ|"
    r"やう[なにだと]|かう(?:して|した|云ふ|言ふ|いふ)|さう(?:だ|して|した|思ふ)|"
    r"といふ|と云ふ|といひ(?:て|けり)|(?:[「、。]|^)(?:けふ|きのふ|をとこ|をんな)(?=[はがをに、。]|$)"
)
CLEAR_KANA = re.compile(
    r"(?:して|んで|から|に|で|が|を|と)ゐ[るたてらまれ]|(?:植|据|飢)ゑ[たるて]|"
    r"かう(?:云ふ|言ふ|いふ|して)|(?:その|この|同じ|どの|いふ|云ふ|なる|の)やう[なにだと]|"
    r"といふ(?=もの|こと|事|名|者|話|形|言葉|理由|[。、])|"
    r"(?:思|云|言|食|買|吸|争|歌|使|習|問|出会|戦|笑|伺)(?:ふ(?=[。、！？と者人物の事こと]|$)|"
    r"は(?:ず(?!っと)|ぬ|ざる))|(?:ととの|かな|なぞら)へ[てりるた給]|"
    r"があつた(?=事項|場合|箇所|部分|日|もの|こと|とき|時)"
)
LARGE_TSU = re.compile(
    r"[貰買言云思違入経拠向立取払使作残戻困従終変造割通寄張折分持待知切去足打討集泊乗走やな]つ[たて]|"
    r"(?:[にがで]あつ|といつ)[たて]"
)
GRAMMAR = tuple(map(re.compile, (
    r"(?:なり|あり|たり|ざり|思ひ|給ひ|侍り|おはし)け[りるれむ]|(?:に|入|死に|逃げ|臥せ)けり(?=[、。]|$)|けるをば|けりとぞ",
    r"(?<!うん)ざり[しけき]|ざら[むん]|ぬらむ|なかり[しけ]|べからざる|ざるべし",
    r"給へ[りるばどと]|給ひ[けして]|給ふ(?=[。、「」]|$)|のたま[はひふへ]|おはしま[すしさ]|"
    r"侍り[けしと。]|候(?:へば|ひけ|はず|ふなり)",
    r"にやあらむ|なりければ|べかり[しけ]|をかしけれ|や思ひけむ|出で[來来]れり|と思[ひい]てぞ|べきことをば|とぞ[侍あ]|となむ",
    r"せられし|造られし|[きしち]たるところ|(?:分た|昇ら|殘ら|乾か|出で|たら)しめ|仕ふべき",
)))
MODERN_ENDING = re.compile(r"(?:です|ます|でした|ました)(?:[。！？]|$)")
QUOTED = re.compile(r"「[^「」]*」|『[^『』]*』")
CLEAR_CLASSICAL_QUOTE = re.compile(
    r"なりけり|ありけり|(?<!うん)ざりし|ぬらむ|給へり|給ひけり|出で[來来]れり|いとをかし|をかしけれ"
)


def exclusions(text, parts):
    """Return a whole-page decision and the original indices of excluded fragments."""
    families = set()
    grammar_count = marked = modern = 0
    clear_kana = set()
    large_tsu = set()
    old_glyphs = set()
    for i, part in enumerate(parts):
        spelling = part.text
        grammar = {j for j, pattern in enumerate(GRAMMAR) if pattern.search(spelling)}
        families.update(grammar)
        grammar_count += bool(grammar)
        modern += bool(MODERN_ENDING.search(spelling))
        if OLD_GLYPH.search(spelling):
            old_glyphs.add(i)
        if CLEAR_KANA.search(spelling):
            clear_kana.add(i)
        if LARGE_TSU.search(spelling):
            large_tsu.add(i)
        marked += bool(grammar or i in old_glyphs or i in clear_kana or i in large_tsu
                       or SPELLING_SUPPORT.search(spelling))

    size = len(parts)
    if (len(families) >= 3 and grammar_count >= 5 and grammar_count * 100 >= 18 * size
            and marked * 100 >= 40 * size and modern * 100 <= 8 * size):
        return True, set()

    candidates = clear_kana | large_tsu
    omitted = clear_kana | {i for i in large_tsu if i in old_glyphs
                            or any(j != i and j in candidates for j in range(i - 3, i + 4))}
    for quote in QUOTED.finditer(text):
        phrase = quote[0]
        if (CLEAR_CLASSICAL_QUOTE.search(phrase)
                or sum(bool(pattern.search(phrase)) for pattern in GRAMMAR) >= 2):
            omitted.update(i for i, part in enumerate(parts)
                           if part.start < quote.end() and quote.start() < part.end)
    return False, omitted
