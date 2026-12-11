"""Japanese character variants used as dictionary lookup aliases."""
from functools import lru_cache
from itertools import islice, product
from unicodedata import normalize

# Deliberately omit historical mergers such as 辨・辯・瓣 → 弁.
_GROUPS = """
亜亞 悪惡 圧壓 囲圍 医醫 為爲 壱壹 稲稻 飲飮 隠隱 栄榮 衛衞 駅驛 円圓 縁緣 塩鹽
奥奧 応應 横橫 欧歐 殴毆 穏穩 仮假 価價 壊壞 懐懷 絵繪 拡擴 殻殼 覚覺 学學 岳嶽
楽樂 勧勸 巻卷 寛寬 歓歡 漢漢 関關 観觀 気氣 帰歸 亀龜 偽僞 戯戲 犠犧 旧舊
拠據 挙擧 峡峽 狭狹 暁曉 区區 駆驅 勲勳 薫薰 径徑 恵惠 掲揭 渓溪 経經 継繼 茎莖 蛍螢
軽輕 鶏鷄 倹儉 剣劍 圏圈 検檢 権權 献獻 研硏 県縣 険險 顕顯 験驗 厳嚴
広廣 恒恆 鉱鑛 号號 国國 黒黑 済濟 斎齋 剤劑 桜櫻 冊册 雑雜 参參 惨慘
桟棧 蚕蠶 賛贊 残殘 歯齒 児兒 辞辭 湿濕 実實 写寫 釈釋 寿壽 収收
従從 渋澁 獣獸 縦縱 粛肅 処處 叙敍 将將 焼燒 奨奬 条條 状狀 乗乘 浄淨 畳疊 縄繩 壌壤 嬢孃
譲讓 醸釀 触觸 嘱囑 寝寢 慎愼 真眞 尽盡 図圖 粋粹 酔醉 随隨 髄髓 数數 瀬瀨 声聲
静靜 斉齊 窃竊 摂攝 専專 戦戰 浅淺 潜潛 繊纖 践踐 銭錢 禅禪 双雙 壮壯 捜搜
挿插 巣巢 総總 聡聰 荘莊 装裝 騒騷 増增 蔵藏 臓臟 属屬 続續 堕墮 体體
対對 帯帶 滞滯 滝瀧 択擇 沢澤 担擔 単單 胆膽 団團 断斷 弾彈 遅遲 痴癡 昼晝
鋳鑄 庁廳 徴徵 聴聽 鎮鎭 塚塚 逓遞 鉄鐵 転轉 点點 党黨 盗盜 当當 闘鬪
徳德 独獨 読讀 届屆 弐貳 悩惱 脳腦 覇霸 廃廢 拝拜 売賣 麦麥 発發 髪髮 抜拔
蛮蠻 秘祕 浜濱 払拂 仏佛 並竝 変變 辺邊邉 舗舖 穂穗 宝寶 豊豐 頬頰
没沒 飜翻 万萬 満滿 黙默 訳譯 薬藥 与與 誉譽 揺搖 様樣 謡謠 来來 乱亂 覧覽
竜龍 両兩 猟獵 緑綠 涙淚 塁壘 礼禮 励勵 戻戾 霊靈 齢齡 暦曆 歴歷 恋戀 炉爐 労勞
楼樓 湾灣 高髙 崎﨑 吉𠮷
""".split()
_VARIANTS = {char: group for group in _GROUPS for char in group}


def compatibility_ideograph(char):
    codepoint = ord(char)
    if 0xF900 <= codepoint <= 0xFAFF or 0x2F800 <= codepoint <= 0x2FA1F:
        return normalize("NFKC", char)
    return char


@lru_cache(maxsize=8192)
def spelling_variants(surface):
    """Try the original, canonical spelling, and up to 64 combinations."""
    canonical = "".join(_VARIANTS.get(ch, ch)[0] for ch in map(compatibility_ideograph, surface))
    alternatives = (_VARIANTS.get(ch, ch) for ch in canonical)
    return tuple(dict.fromkeys((surface, canonical, *map("".join, islice(product(*alternatives), 64)))))
