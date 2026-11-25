"""Apply the local, human-readable cleanup decisions to the v12 core export."""
import argparse
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import re
import tempfile
import unicodedata

from bccwj_benchmark_alignment import KANJI

# Written parts and readings checked against the full BCCWJ kana and context.
SPLITS = """
侍医 侍:ジ 医:イ
日間 日:カ 間:カン
日間 日:ニチ 間:カン
日間 日:ジツ 間:カン
十二四郎 十二:ジュウニ 四郎:シロウ
八三郎 八:ハチ 三郎:サブロウ
三五郎 三:サン 五郎:ゴロウ
六三郎 六:ロク 三郎:サブロウ
二、三 二:ニ 、:- 三:サン
一、二 一:イチ 、:- 二:ニ
四、五 四:シ 、:- 五:ゴ
五、六 五:ゴ 、:- 六:ロク
五、六 五:ゴ 、:- 六:ロッ
七、八 七:シチ 、:- 八:ハチ
六、七 六:ロク 、:- 七:シチ
三、四 三:サン 、:- 四:ヨ
二・三 二:ニ ・:- 三:サン
二、三十 二:ニ 、:- 三十:サンジュウ
二、三十 二:ニ 、:- 三十:サンジッ
二、三百 二:ニ 、:- 三百:サンビャク
五、六十 五:ゴ 、:- 六十:ロクジュウ
六、七十 六:ロク 、:- 七十:シチジュウ
数十 数:スウ 十:ジュウ
数十 数:スウ 十:ジッ
数千 数:スウ 千:セン
数百 数:スウ 百:ヒャク
何百 何:ナン 百:ビャク
学校 学:ガッ 校:コウ
十二指腸 十二:ジュウニ 指腸:シチョウ
林内 林:リン 内:ナイ
十二分 十二:ジュウニ 分:ブン
一点 一:イッ 点:テン
中押 中:チュウ 押:オシ
武庫川 武庫:ムコ 川:ガワ
三位 三:サン 位:ミ
山上 山:サン 上:ジョウ
会長 会:カイ 長:チョウ
棚割 棚:タナ 割:ワリ
清和 清:セイ 和:ワ
八十場 八十:ヤソ 場:バ
広場 広:ヒロ 場:バ
日成 日:ニッ 成:セイ
法案 法:ホウ 案:アン
一党 一:イッ 党:トウ
一声 一:イッ 声:セイ
一撃 一:イチ 撃:ゲキ
一期 一:イチ 期:ゴ
一歩 一:イッ 歩:ポ
一石 一:イッ 石:セキ
一行 一:イッ 行:コウ
同一 同:ドウ 一:イツ
万歩 万:マン 歩:ポ
三国 三:ミ 国:クニ
三輪 三:ミ 輪:ワ
上九一色 上:カミ 九一:クイ 色:シキ
上本町 上:カミ 本町:ホンマチ
洋上 洋:ヨウ 上:ジョウ
貴上 貴:キ 上:ジョウ
佐世保 佐:サ 世保:セボ
中部 中:チュウ 部:ブ
山中 山:サン 中:チュウ
丸山町 丸山:マルヤマ 町:マチ
恭久 恭:ヤス 久:ヒサ
久留米 久留:クル 米:メ
俊二 俊:シュン 二:ジ
斗志二 斗志:トシ 二:ツグ
人文 人:ジン 文:ブン
仏堂 仏:ブツ 堂:ドウ
学会 学:ガッ 会:カイ
体協 体:タイ 協:キョウ
作家 作:サッ 家:カ
使い勝手 使い:ツカイ 勝手:ガッテ
保健 保:ホ 健:ケン
内側 内:ウチ 側:ガワ
女優 女:ジョ 優:ユウ
元締め 元:モト 締め:ジメ
元通り 元:モト 通り:ドオリ
深大寺元町 深大寺:シンダイジ 元町:モトマチ
徳光 徳:トク 光:ミツ
全開 全:ゼン 開:カイ
六角 六:ロッ 角:カク
市内 市:シ 内:ナイ
つけ刃 つけ:ツケ 刃:ヤイバ
十分 十:ジュウ 分:ブン
駅前 駅:エキ 前:マエ
北大 北:ホク 大:ダイ
南森町 南:ミナミ 森町:モリマチ
同町 同:ドウ 町:チョウ
四ツ谷 四:ヨ ツ:ツ 谷:ヤ
国立 国:コク 立:リツ
用地 用:ヨウ 地:チ
士官 士:シ 官:カン
王女 王:オウ 女:ジョ
法妙 法:ホウ 妙:ミョウ
ひとり子 ひとり:ヒトリ 子:ゴ
学科 学:ガッ 科:カ
学者 学:ガク 者:シャ
二十山 二十:ハタチ 山:ヤマ
川畔 川:カ 畔:ハン
携へ帰る 携へ:タズサヘ 帰る:カヘル
毎度 毎:マイ 度:ド
待て 待:マ て:テ
必ず 必:カナラ ず:ズ
拾ひ 拾:ヒロ ひ:ヒ
金持ち 金:ガネ 持ち:モチ
指物 指:サシ 物:モノ
素敵ー 素:ス 敵:テキ ー:ー
英文 英:エイ 文:ブン
日用 日:ニチ 用:ヨウ
日蓮 日:ニチ 蓮:レン
祝日 祝:シュク 日:ジツ
本田 本:ホン 田:ダ
村長 村:ソン 長:チョウ
町村 町:チョウ 村:ソン
近松 近:チカ 松:マツ
業界 業:ギョウ 界:カイ
楽しい 楽し:タノシ い:イ
汎用 汎:ハン 用:ヨウ
八百津 八百:ヤオ 津:ツ
瀬戸際 瀬戸:セト 際:ギワ
父親 父:チチ 親:オヤ
瓦葺き 瓦:カワラ 葺き:ブキ
衛生 衛:エイ 生:セイ
町立 町:チョウ 立:リツ
町長 町:チョウ 長:チョウ
緑町 緑:ミドリ 町:チョウ
絵画 絵:カイ 画:ガ
米韓 米:ベイ 韓:カン
綺麗 綺:キ 麗:レイ
羨ましい 羨まし:ウラヤマシ い:イ
もも肉 もも:モモ 肉:ニク
齋花 齋:サイ 花:ハナ
課長 課:カ 長:チョウ
都議 都:ト 議:ギ
辛い 辛:カラ い:イ
部長 部:ブ 長:チョウ
長野 長:ナガ 野:ノ
五十鈴 五十:イ 鈴:スズ
頑張ろう 頑張ろ:ガンバロ う:ウ
暑から 暑:アツ から:カラ
寒から 寒:サム から:カラ
主だっ 主:オモ だっ:ダッ
驚き 驚:オドロ き:キ
仏欲 仏:ブツ 欲:ヨク
劇高 劇:ゲキ 高:ダカ
屠殺子 屠殺:トサツ 子:コ
豚殺 豚:ブタ 殺:ゴロシ
富孝 富:フ 孝:コウ
"""
KAOMOJI = re.compile(
    r"[ヽヾｖv]*[（(][^）()（\n]{1,18}[）)][ノ丿ﾉ]*(?:[ｏo]?[＿_]?彡[☆°]?)?"
)
EYES = re.compile(r"[＾^ＴT￣´｀゜；;＊*‐－ｰー＾]")
FACE_LETTERS = frozenset("aAoOuUvVTtxXmqQwWpPДдω∀∇")
FACE_CJK = frozenset("人艸皿口目汗涙")
PARENS = re.compile(r"[（(]([^）)]+)[）)]")
MIXED = re.compile(r"^([0-9０-９](?:[0-9０-９,，.．・]*[0-9０-９])?)([十百千万億兆]*)(円?)$")
UNITS = {"十":"ジュウ","百":"ヒャク","千":"セン","万":"マン","億":"オク","兆":"チョウ","円":"エン"}
EMPTY_READINGS = {
    "兼":"ケン","出せ":"ダセ","偉":"イ","必至":"ヒッシ","愛し":"イトシ","歩":"ブ",
    "部隊":"ブタイ","有っ":"アッ","寝":"ネ","甘く":"アマク",
    "言い":"イイ","的":"テキ","（有）":"ユウ","後":"ゴ",
}
LEXICAL_NUMERALS = {"十二指腸","十二分","上九一色","十二四郎","二十山","五十鈴","八十場",
                    "八三郎","三五郎","六三郎","五十嵐","五百旗頭"}
OPAQUE_SOURCE = {("一日","ツイタチ"),("一寸","チョット"),("一眼","ヒトメ"),
                 ("五十嵐","イガラシ"),("火燧","マッチ"),("五百旗頭","イオキベ"),
                 ("八百屋","ヤオヤ"),("福四万","フクシマ"),("目のあたり","マノアタリ"),
                 ("亜○亜","アジア"),("小○","ショウガク"),("目　　　　　　　　次","モクジ"),
                 ("京　都","キョウト"),("東　京","トウキョウ"),("新　潟","ニイガタ"),
                 ("八　重","ヤエ"),("宗　派","シュウハ"),("本　尊","ホンゾン"),
                 ("開　基","カイキ"),("馬　単","ウマタン")}
CONTEXTUAL_MISSING = (
    ("何か", "女の子何か", "ナンカ"),
    ("押さない", "押さないうち", "オサナイ"),
    ("与ええる", "刑罰を与ええる", "アタエエル"),
    ("得に", "得にゲートアレイ", "トクニ"),
    ("見たい", "液体見たいな", "ミタイ"),
)
STRETCHED = {"激辛〜":("激辛","ゲキカラ"), "暑い〜":("暑い","アツイ"),
             "園主ぅ":("園主","エンシュ")}
LEXICAL_NUMERALS.update({"八百屋","福四万"})


def decisions():
    index = {}
    for line in SPLITS.strip().splitlines():
        word, *raw = line.split()
        parts = [pair.split(":") for pair in raw]
        assert "".join(s for s, _ in parts) == word, line
        kana = "".join(k for _, k in parts if k != "-")
        index[word, kana] = parts
    return index


def faces(text):
    for m in KAOMOJI.finditer(text):
        body = PARENS.search(m[0])[1]
        folded = unicodedata.normalize("NFKC", body)
        if len(EYES.findall(body)) < 2 or re.search(r"[ぁ-んァ-ヶ]{2}|[0-9]", folded):
            continue
        if len(re.findall(r"[ぁ-んァ-ヶ]", folded)) > 1:
            continue
        if any(ch.isalpha() and ch.isascii() and ch not in FACE_LETTERS for ch in folded):
            continue
        if any(KANJI.fullmatch(ch) and ch not in FACE_CJK for ch in body):
            continue
        yield m.span()


def patch(items, a, b, replacement):
    output = []
    for item in items:
        left, right = item["span"]
        if right <= a or b <= left:
            output.append(item)
        else:
            if left < a:
                output.append({**item, "span": [left, a], "reading": None, "review": True})
            if b < right:
                output.append({**item, "span": [b, right], "reading": None, "review": True})
    return sorted(output + replacement, key=lambda item: item["span"])


def reading(a, b, kana, sources, origin, *, status=None):
    result = {"span": [a,b], "reading": kana, "source_spans": sources,
              "review": False, "adjudication": origin}
    if status:
        result["status"] = status
    return result


def cleanup(record, index, counts):
    text = record["text"]; units = record["b_units"]; active = record["active_readings"]
    source = record["readings"]
    pending = {i for r in active if not r["reading"] and not r.get("status")
               and KANJI.search(text[slice(*r["span"])]) for i in r["source_spans"]}
    edits = []
    lexical_ranges = []
    for l,r in faces(text):
        indices = [i for i, row in enumerate(source) if row["span"][0] < r and l < row["span"][1]]
        edits.append((l, r, [[l,r,text[l:r]]], [reading(l,r,"カオモジ",indices,"kaomoji")]))
        counts["kaomoji"]+=1
    for i in sorted(pending):
        s = source[i]; a,b = s["span"]; word = text[a:b]
        rows = s["source"]; kana = "".join(r[2] for r in rows)
        if any(l < b and a < r for l,r,_,_ in edits):
            continue
        if (m := MIXED.fullmatch(word)) and (m[2] or m[3]) and len(rows)>1:
            cut = a+len(m[1]); parts = []
            if m[2]:
                parts.append((cut, b-len(m[3]), "".join(UNITS[ch] for ch in m[2])))
            if m[3]:
                parts.append((b-1,b,"エン"))
            new_units = [[a,cut,text[a:cut]]] + [[l,r,text[l:r]] for l,r,_ in parts]
            readings = [reading(a,cut,None,[i],"arabic_digits",status="intentionally_unannotated_digits")]
            readings += [reading(l,r,k,[i],"mixed_numeral_suffix") for l,r,k in parts]
            edits.append((a,b,new_units,readings))
            counts["mixed_numbers"]+=1
        elif (parts := index.get((word,kana))) and len(rows)==1:
            out=[]; pos=a
            for surface,k in parts:
                end=pos+len(surface)
                if k!="-":
                    out.append(reading(pos,end,k,[i],"visual_split"))
                pos=end
            if word in LEXICAL_NUMERALS:
                lexical_ranges.append((a,b))
            else:
                for l,r in record["unannotated_kanji_numerals"]:
                    if a<=l<r<=b:
                        out = patch(out,l,r,[reading(l,r,None,[i],"kanji_numeral",
                                                     status="intentionally_unannotated_numeral")])
            cuts={a,b}
            for item in out: cuts.update(item["span"])
            for l,r,_ in units:
                if a<l<b and not any(u["span"][0]<l<u["span"][1] for u in out):cuts.add(l)
            cuts=sorted(cuts)
            new_units=[[l,r,text[l:r]] for l,r in zip(cuts,cuts[1:])]
            edits.append((a,b,new_units,out))
            counts["visual_source_splits"]+=1
        elif (word,kana) in OPAQUE_SOURCE:
            if word in LEXICAL_NUMERALS:
                lexical_ranges.append((a,b))
            edits.append((a,b,[[a,b,word]],[reading(a,b,kana,[i],"opaque_lexical_unit")]))
            counts["opaque_lexical_units"]+=1
        elif word in STRETCHED:
            core, label = STRETCHED[word]
            end = a+len(core)
            edits.append((a,b,[[a,end,core],[end,b,text[end:b]]],
                          [reading(a,end,label,[i],"stretch_suffix")]))
            counts["visual_source_splits"]+=1
        elif not kana and (label := next((k for w,ctx,k in CONTEXTUAL_MISSING
                                           if w == word and ctx in text[max(0,a-8):b+12]),None)):
            edits.append((a,b,[[a,b,word]],[reading(a,b,label,[i],"context_reading")]))
            counts["supplied_missing_kana"]+=1
        elif not kana and word in EMPTY_READINGS and len(rows)==1:
            edits.append((a,b,[[a,b,word]],[reading(a,b,EMPTY_READINGS[word],[i],"context_reading")]))
            counts["supplied_missing_kana"]+=1
    for a,b,new_units,new_readings in sorted(edits):
        units = patch([{"span":[l,r],"surface":s} for l,r,s in units],a,b,
                      [{"span":[l,r],"surface":s} for l,r,s in new_units])
        units = [[l,r,text[l:r]] for x in units for l,r in [x["span"]]]
        active = patch(active,a,b,new_readings)
    record["unannotated_kanji_numerals"] = [
        [l,r] for l,r in record["unannotated_kanji_numerals"]
        if not any(a<=l<r<=b for a,b in lexical_ranges)
    ]
    record["b_units"]=units
    record["active_readings"]=active
    record["manual_cleanup_edits"]=[{"span":[a,b],"methods":sorted({x["adjudication"] for x in rows})}
                                    for a,b,_,rows in sorted(edits)]
    return record


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    index=decisions()
    counts=Counter()
    with tempfile.TemporaryDirectory(dir=args.output.parent) as folder:
        staged=Path(folder)/"cleanup.jsonl.gz"
        with gzip.open(args.input,"rt") as src,gzip.open(staged,"wt",compresslevel=3) as dst:
            for line in src:
                r=cleanup(json.loads(line),index,counts)
                text=r["text"]; missing=0
                for item in r["active_readings"]:
                    a,b=item["span"]
                    if item["reading"] is None and not item.get("status") and KANJI.search(text[a:b]):
                        missing+=1
                counts["blocks"]+=1
                counts["missing_spans"]+=missing
                counts["missing_blocks"]+=bool(missing)
                print(json.dumps(r,ensure_ascii=False,separators=(",",":")),file=dst)
        staged.chmod(0o600)
        os.link(staged,args.output)
    print(json.dumps(counts,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
