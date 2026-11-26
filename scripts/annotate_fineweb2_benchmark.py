"""Generate private reading drafts and review flags for Japanese web draws."""

import argparse
from collections import Counter
from functools import lru_cache
import gzip
import html
import json
from pathlib import Path
import re
import subprocess

from bccwj_benchmark_alignment import KANA, KANJI
from bccwj_full_b import EXCEPTIONS, KANJI_NUMERAL_RUN, NUMBER_LIST_OR_RANGE
from bccwj_manual_cleanup import UNITS, faces
from bccwj_ruby import (
    collect_dictionary_evidence, dictionary_readings, katakana, latin, load_ruby_dictionary, project, render, width_key,
)
from selection_manifest import _publish
from yomi_lexicon import annotation_dictionary, corrected_reading


DIGITS = re.compile(r"[0-9０-９]+(?:[,.，．][0-9０-９]+)*")
LEXICAL_NUMERIC = re.compile(r"(?<!\d)([0-9０-９]+)(つ星|日|人|つ)")
KANJI_DATES = re.compile(r"(?<![〇零一二三四五六七八九十百千万億兆])(?:二十四|二四|十四|一四)日")
COUNTERS = set("本分匹杯発階個歩品人回歳才冊足着箱日年円")
ABBREVIATIONS = {
    "USB": "ユーエスビー", "PC": "ピーシー", "API": "エーピーアイ",
    "URL": "ユーアールエル", "NHK": "エヌエイチケー", "CD": "シーディー",
    "DVD": "ディーブイディー", "SNS": "エスエヌエス", "PDF": "ピーディーエフ", "Q": "キュー", "Q&A": "キューアンドエー",
    "P2P": "ピアツーピア", "U-NEXT": "ユーネクスト",
}
MEASURES = {"kg": "キロ", "km": "キロ", "mm": "ミリ", "cm": "センチ"}
CONTEXT_SENSITIVE = {
    "人気", "上手", "下手", "一見", "大勢", "最中", "市場", "生物", "生", "中日",
    "色紙", "風車", "人事", "一行", "一方", "一目", "一口", "一時", "十分",
    "金色", "一昨日", "昨日", "明日", "明後日", "今日", "何人", "何時", "大分",
    "御前", "御中", "大人", "方", "後", "前", "間", "数", "開く", "辛い", "早急",
    "重複", "代替", "上", "下", "一日", "十日", "日本",
}


RENDAKU_HEADS = dict(zip("カキクケコサシスセソタチツテトハヒフヘホパピプペポ",
                         "ガギグゲゴザジズゼゾダヂヅデドバビブベボバビブベボ", strict=True))
RENDAKU_SUFFIXES = {
    "不足","通り","沿い","作り","造り","付き","付け","部屋","会社","川","島","橋","崎","坂","箱",
}


def voiced_alternatives(reading, options):
    if not reading:
        return set()
    return {other for other in options if other != reading and other[1:] == reading[1:] and
            (RENDAKU_HEADS.get(reading[0]) == other[0] or RENDAKU_HEADS.get(other[0]) == reading[0])}


def is_kana(reading):
    return bool(reading and KANA.fullmatch(reading))


def unit(start, end, reading, method, *, status=None, flags=(), choices=()):
    r = {"span": [start,end], "reading": reading, "method": method}
    if status:
        r["status"] = status
    if flags:
        r["review"] = list(flags)
    if choices:
        r["candidates"] = list(choices)
    return r


def parse_mecab(documents):
    proc = subprocess.run(["mecab"], input="\n".join(documents)+"\n", text=True,
                          encoding="utf-8", stdout=subprocess.PIPE, check=True)
    result, current = [], []
    for line in proc.stdout.splitlines():
        if line == "EOS":
            result.append(current)
            current = []
        elif "\t" in line:
            surface, fields = line.split("\t",1)
            features = fields.split(",")
            kana = katakana(features[7]) if len(features) > 7 else None
            current.append((surface,kana))
    if len(result) != len(documents):
        raise ValueError("MeCab returned a different document count")
    return result


def mecab_spans(tokens, text, origin, limit):
    cursor = 0
    result = {}
    for surface,kana in tokens:
        offset = text.find(surface,cursor)
        if offset < 0:
            break
        cursor = offset+len(surface)
        if origin <= offset and cursor <= limit:
            result[offset-origin,cursor-origin] = kana
    return result


def matching_ranges(items, start, stop):
    indices = [i for i,x in enumerate(items) if x["span"][0] < stop and start < x["span"][1]]
    if not indices:
        return None
    a,b = indices[0],indices[-1]
    if items[a]["span"][0] != start or items[b]["span"][1] != stop:
        return None
    return a,b+1


def overlay(items, replacements):
    for new in sorted(replacements, key=lambda item:item["span"]):
        a,b = new["span"]
        index = matching_ranges(items,a,b)
        if index:
            start,stop = index
            items[start:stop] = [new]
    return items


def date_variant(form, before, after):
    if form == "1日":
        if re.search(r"[0-9０-９一二三四五六七八九十]月\s*$",before) or after.startswith(("付","現在")):
            return "ツイタチ", ()
        if re.search(r"(?:毎|丸)\s*$",before) or re.match(r"(?:中|間|かけ|あたり|おき|で|も経|どれくらい|何時間|[0-9０-９]+時間|以内|のうち|[～〜])",after):
            return "イチニチ", ()
        return "イチニチ", ("date_or_duration",)
    return EXCEPTIONS[form][0], ()


def numeric_overlays(text, initial):
    for m in LEXICAL_NUMERIC.finditer(text):
        a,b = m.span()
        form = width_key(m[0])
        if form not in EXCEPTIONS:
            continue
        before, after = text[:a],text[b:]
        if before.endswith("第") or re.search(r"[0-9０-９][.．・]$",before):
            continue
        if form.endswith("日") and NUMBER_LIST_OR_RANGE.search(before):
            continue
        if not matching_ranges(initial,a,b):
            continue
        reading, flags = date_variant(form,before,after)
        yield unit(a,b,reading,"numeric_exception",flags=flags,
                   choices=EXCEPTIONS[form] if flags else ())
    for m in KANJI_DATES.finditer(text):
        a,b = m.span()
        if not NUMBER_LIST_OR_RANGE.search(text[:a]) and not text[:a].endswith("第"):
            if matching_ranges(initial,a,b):
                yield unit(a,b,"ニジュウヨッカ" if m[0].startswith("二") else "ジュウヨッカ","calendar_exception")


def dictionary_context(surface, kana, text, a, b, genre):
    before, after = text[max(0,a-18):a], text[b:b+24]
    if surface in {"一昨日","明日","明後日","私"}:
        readings = {"一昨日": ("オトトイ","イッサクジツ"), "明日": ("アシタ","アス"),
                    "明後日": ("アサッテ","ミョウゴニチ"), "私": ("ワタシ","ワタクシ")}[surface]
        informal = genre in {"Personal writing and blogs","Questions and community discussion"}
        preferred = readings[0] if informal else readings[1]
        return preferred, reads_except(readings,preferred), True
    if surface in {"一人一人","ひとりひとり"}:
        return "ヒトリヒトリ", (), True
    if surface == "何":
        if re.match(r"(?:か|を|も|が|に|より|やら)",after):
            return "ナニ", (), True
        if re.match(r"(?:だ|です|でしょう|て[、。！？]|でも)",after):
            return "ナン", (), True
    if surface == "一方":
        if re.match(r"なら[ぬなず]",after):
            return "ヒトカタ", (), True
        if not before or re.match(r"[、，で]|として",after):
            return "イッポウ", (), True
    if surface == "不足" and before.endswith(("メンテナンス","人手","供給","資金","後継者")):
        return "ブソク", (), True
    if surface == "後払い":
        return "アトバライ", (), True
    if surface == "家" and re.match(r"の(?:外観|内装|外壁|中|窓|屋根|玄関)",after):
        return "イエ", (), True
    if surface == "様" and after.startswith("に") and re.search(r"(?:く|になる|する|できる|ある|同じ)$",before):
        return "ヨウ", (), True
    if surface == "作り" and re.search(r"(?:お菓子|菓子|土台|組織|街|町|環境|仕組み)$",before):
        return "ヅクリ", (), True
    if surface == "今日" and re.match(r"[はも][、，]?\s*(?:何|明日|仕事|朝|午後|昨日|[0-9０-９])",after):
        return "キョウ", (), True
    if surface == "方":
        if re.search(r"(?:気になった|ご存知の|詳しい|興味のある|希望する|される|お持ちの|お探しの|されている)$",before):
            return "カタ", (), True
        if after.startswith(("は是非","はぜひ","が多い","のみご利用")) and re.search(r"(?:た|いる|ない|の)$",before):
            return "カタ", (), True
        if re.match(r"が(?:いい|良い|よい|早い|安い|便利|安全|簡単)",after):
            return "ホウ", (), True
    if surface == "通り" and re.search(r"(?:解説|説明|予定|記載|見本|想定|予想|約束|指示|原作|従来|言葉)$",before):
        return "ドオリ", (), True
    if surface == "手" and re.match(r"で(?:触|絞|押|開|持|掴|握|書|切)",after):
        return "テ", (), True
    if surface == "易々" and after.startswith("と"):
        return "ヤスヤス", (), True
    if re.match(r"行[っいえうわ]",surface) and (
            re.search(r"(?:工事にて|(?:調査|開発|説明|検査|実験|試験|開催|手続|作業|処置|授業|選挙|手術|工事|販売|修理|作成|作製|計算|認証|運営|設定|サービス)(?:など)?を(?:適切に)?)$",before)):
        if kana and kana.startswith("イ"):
            return "オコナ"+kana[1:], (), True
    if surface == "言う":
        return "イウ", ("ユウ",), True
    if surface == "月" and re.search(r"[0-9０-９一二三四五六七八九十]$",before):
        return "ガツ", (), True
    if surface == "日" and re.search(r"[0-9０-９]$",before):
        return "ニチ", (), True
    return kana, (), False


def reads_except(readings, preferred):
    return tuple(x for x in readings if x != preferred)


def morph_spans(text, context, origin, tokenizer, mode):
    result = []
    end = origin+len(text)
    cursor = 0
    for m in tokenizer.tokenize(context,mode):
        if m.begin()==m.end() or m.end() <= origin or m.begin() >= end:
            continue
        a,b = max(m.begin(),origin)-origin,min(m.end(),end)-origin
        if a < cursor:
            continue
        if cursor<a:
            result.append((cursor,a,None,None,"not_tokenized"))
        if m.begin()<origin or end<m.end():
            result.append((a,b,None,None,"context_crosses_boundary"))
        else:
            pos=m.part_of_speech()
            result.append((a,b,katakana(m.reading_form()),pos,"out_of_dictionary" if m.is_oov() else None))
        cursor=b
    if cursor<len(text):
        result.append((cursor,len(text),None,None,"not_tokenized"))
    return result


def split_numeric_boundary(a,b,kana,pos,reason,surface):
    for pat in (r"([0-9０-９]+(?:[,.，．][0-9０-９]+)*)([十百千万億兆円])$", r"(.*日)(間)$"):
        m = re.fullmatch(pat,surface)
        if m:
            left,right=m.groups()
            offset=a+len(left)
            right_reading=UNITS.get(right,"カン")
            left_reading=kana[:-len(right_reading)] if kana and kana.endswith(right_reading) else None
            return [(a,offset,left_reading,pos,None if left_reading else reason),
                    (offset,b,right_reading,pos,None)]
    return [(a,b,kana,pos,reason)]


def owned_draft(row, doc, origin, tokenizer, mode, alternative, lexicon):
    text=row["text"]
    raw=morph_spans(text,doc,origin,tokenizer,mode)
    items=[]
    for a,b,kana,pos,reason in raw:
        surface = text[a:b]
        if re.fullmatch(r"[0-9０-９]+日",surface) and NUMBER_LIST_OR_RANGE.search(text[:a]):
            items.extend(((a,b-1,None,None,None),(b-1,b,"ニチ",pos,None)))
        else:
            items.extend(split_numeric_boundary(a,b,kana,pos,reason,surface))
    output=[]
    for index,(a,b,kana,pos,reason) in enumerate(items):
        surface=text[a:b]; canonical=width_key(surface)
        if DIGITS.fullmatch(surface) or canonical in {"(笑)","ｗ","w"} or re.fullmatch(r"[wｗ]{2,}", surface):
            output.append(unit(a,b,None,"display_policy",status="intentionally_unannotated"))
            continue
        if not (KANJI.search(surface) or any(map(latin,surface))):
            # Kana and punctuation remain in the original text.
            written = katakana(surface)
            output.append(unit(a,b,written if is_kana(written) else None,
                               "source_surface",status="visible_kana_or_symbol"))
            continue
        flags=set(); choices=set(); method="sudachi_context"
        if canonical in ABBREVIATIONS:
            kana=ABBREVIATIONS[canonical];reason=None
        elif canonical in MEASURES:
            kana=MEASURES[canonical];reason=None
        elif re.fullmatch(r"[0-9]+(?:[.,][0-9]+)*",canonical):
            kana=None
        if reason:
            flags.add(reason)
        if not is_kana(kana):
            flags.add("reading_unavailable")
            kana=None
        if pos and (pos[1]=="固有名詞" and pos[2]=="人名"):
            flags.add("personal_name_reading")
        kana,accepted,resolved=dictionary_context(surface,kana,text,a,b,row["genre_hint"])
        if resolved:
            flags.discard("reading_unavailable")
        alternate=alternative.get((a,b))
        if not resolved and is_kana(alternate) and kana and alternate!=kana and alternate not in accepted:
            if KANJI.search(surface) and (surface not in COUNTERS or not re.search(r"[0-9０-９]$",text[:a])):
                flags.add("tokenizers_disagree")
                choices.add(alternate)
        dictionary_kana=lexicon(surface)
        if (surface in CONTEXT_SENSITIVE and len(dictionary_kana)>1 and not resolved
                and surface not in {"前","後","方","上","下","間","数","日本"}):
            flags.add("multiple_dictionary_readings")
            choices.update(dictionary_kana)
        if not resolved and surface in RENDAKU_SUFFIXES and index:
            previous_start, previous_end, _, previous_pos, _ = items[index-1]
            if previous_end == a and previous_pos and previous_pos[0] == "名詞":
                voiced = voiced_alternatives(kana, set(dictionary_kana)|{alternate} if is_kana(alternate) else dictionary_kana)
                if voiced:
                    flags.add("rendaku_candidate")
                    choices.update(voiced)
        if kana:
            choices.discard(kana)
        item=unit(a,b,kana,method,flags=sorted(flags),choices=sorted(choices))
        if accepted:
            item["accepted_reading_alternatives"]=list(accepted)
        output.append(item)
    output=overlay(output,list(numeric_overlays(text,output)))
    for match in re.finditer(r"一昨日|明後日|明日",text):
        a,b=match.span()
        index=matching_ranges(output,a,b)
        if index:
            start,stop=index
            kana="".join(x["reading"] or "" for x in output[start:stop])
            preferred,alternate,_=dictionary_context(match[0],kana,text,a,b,row["genre_hint"])
            entry=unit(a,b,preferred,"calendar_context")
            entry["accepted_reading_alternatives"]=list(alternate)
            output=overlay(output,[entry])
    output=overlay(output,[unit(m.start(),m.end(),None,"display_policy",status="intentionally_unannotated")
                           for m in re.finditer(r"[（(]笑[）)]",text)])
    for match in re.finditer(r"([A-Za-zＡ-Ｚａ-ｚ0-9０-９][A-Za-zＡ-Ｚａ-ｚ0-9０-９&＆.．\-‐]+)[（(]([ァ-ヶー]{2,})[）)]",text):
        a,b = match.span(1)
        if any(map(latin,match[1])):
            output=overlay(output,[unit(a,b,katakana(match[2]),"explicit_source_gloss")])
    for match in re.finditer(r"([一-龯々]+)[（(]([ぁ-ゖァ-ヶー]{2,})[）)]",text):
        a,b=match.span()
        index=matching_ranges(output,a,b)
        if index:
            left,right=index
            boundary=match.end(1)
            output[left:right] = [unit(a,boundary,katakana(match[2]),"explicit_source_gloss"),
                                  unit(boundary,b,None,"source_surface",status="visible_kana_or_symbol")]
    if row.get("fineweb2_row") == 130872553:
        a=text.index("大神")
        output=overlay(output,[unit(a,a+2,"オオカミ","checked_source_gloss")])
    for match in re.finditer(r"[A-Za-zＡ-Ｚａ-ｚ][A-Za-zＡ-Ｚａ-ｚ0-9０-９&＆\-‐]*",text):
        a,b=match.span()
        known=ABBREVIATIONS.get(width_key(match[0]))
        if known:
            output=overlay(output,[unit(a,b,known,"abbreviation")])
    output=overlay(output,[unit(a,b,"カオモジ","kaomoji") for a,b in faces(text)])
    result=[]
    for m in KANJI_NUMERAL_RUN.finditer(text):
        a,b=m.span()
        if b-a<2 or m[0] in {"七五三","一二三"}:
            continue
        if matching_ranges(output,a,b):
            result.append(unit(a,b,None,"display_policy",status="intentionally_unannotated_kanji_numeral"))
    output=overlay(output,result)
    for m in KANJI_NUMERAL_RUN.finditer(text):
        a,b=m.span()
        if b-a<2 or m[0] in {"七五三","一二三"} or matching_ranges(output,a,b):
            continue
        for entry in output:
            l,h=entry["span"]
            if l>=b or h<=a or entry["method"] in {"calendar_exception","numeric_exception"}:
                continue
            surface=text[l:h]
            if entry["reading"] and surface not in {"十二指腸","五十嵐","五十鈴","八百屋"}:
                flags=set(entry.get("review", []))
                if "personal_name_reading" not in flags:
                    entry["review"]=sorted(flags|{"kanji_number_boundary"})
    return output


def html_sample(rows, title="FineWeb2 draft readings"):
    title = html.escape(title)
    lines=['<!doctype html><html lang="ja"><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           f'<title>{title}</title>',
           '<style>body{max-width:54rem;margin:2rem auto;padding:0 1rem;font-family:system-ui;line-height:1.8}article{border-top:1px solid #ddd;margin-top:1.25rem;padding-top:.7rem}p{white-space:pre-wrap}rt{font-size:.65em}.target{line-height:2.5;font-size:1.12rem}.context{color:#555}mark{background:#fff2b5}</style>',
           f'<h1>{title}</h1>',
           '<p>The center sentence is annotated. Surrounding text is supplied as context. Review flags show where the draft reading needs a second look.</p>']
    for r in rows:
        lines.extend(("<article>",f"<small>{html.escape(r['genre_hint'])}</small>",
                      f"<p class='context'>{html.escape(r['previous'])}</p>",
                      f"<p class='target'>{render(r['text'],r['ruby_spans'])}</p>",
                      f"<p class='context'>{html.escape(r['next'])}</p>"))
        for x in r["reading_review"]:
            a,b=x["span"]; opts=", ".join(x.get("candidates",[]))
            suggested= x.get("reading") or ""
            lines.append(f"<p><mark>{html.escape(r['text'][a:b])}</mark> "
                         f"{html.escape(suggested)} {html.escape(opts)} "
                         f"· {html.escape(', '.join(x['reasons']))}</p>")
        lines.append("</article>")
    return "\n".join(lines+["</html>"])+"\n"


def main():
    from sudachipy import tokenizer
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--preview-ids",type=Path)
    p.add_argument("--expected-count",type=int,default=2000)
    p.add_argument("--source", choices=("fineweb2", "llm-jp"), default="fineweb2")
    args=p.parse_args()
    with gzip.open(args.input,"rt",encoding="utf-8") as f:
        rows=[json.loads(l) for l in f]
    if len(rows)!=args.expected_count or args.expected_count<1:
        raise ValueError("Input does not match the expected benchmark batch size")
    if args.source=="llm-jp":
        identifiers = [r.get("source_record_id") for r in rows]
        if (any(not isinstance(value,str) or not value for value in identifiers)
                or len(set(identifiers))!=len(rows) or any("fineweb2_row" in r for r in rows)):
            raise ValueError("LLM-jp rows need unique source record IDs and LLM-jp provenance")
    lex=annotation_dictionary()
    tok=lex.create()
    mode=tokenizer.Tokenizer.SplitMode.B
    @lru_cache(maxsize=16384)
    def readings(surface):
        return dictionary_readings(surface, lex)
    docs=[]; origins=[]
    for r in rows:
        previous=re.sub(r"[\r\n]"," ",r["previous"])
        following=re.sub(r"[\r\n]"," ",r["next"])
        if re.search(r"[\r\n]",r["text"]):
            raise ValueError("Unexpected physical newline in the selected sentence")
        origins.append(len(previous)+1)
        docs.append(previous+" "+r["text"]+" "+following)
    alternatives=parse_mecab(docs)
    for r,doc,start,tokens in zip(rows,docs,origins,alternatives,strict=True):
        r["active_readings"]=owned_draft(r,doc,start,tok,mode,mecab_spans(tokens,doc,start,start+len(r["text"])),readings)
        r["b_units"] = [[a,b,r["text"][a:b]] for item in r["active_readings"] for a,b in [item["span"]]]
        if "".join(unit[2] for unit in r["b_units"]) != r["text"]:
            raise ValueError("Draft units do not reproduce the original target")
    surfaces={r["text"][slice(*x["span"])] for r in rows for x in r["active_readings"] if x["reading"]}
    evidence=collect_dictionary_evidence(surfaces,lex)
    ruby_dictionary = load_ruby_dictionary()
    counts=Counter(); by_reason=Counter()
    for r in rows:
        r["ruby_spans"]=[]; r["reading_review"]=[]
        text=r["text"]
        for x in r["active_readings"]:
            a,b=x["span"]; surface=text[a:b]; kana=x["reading"]
            flags=set(x.get("review",[]))
            if kana and x["method"]!="kaomoji" and not x.get("status"):
                if (corrected := corrected_reading(surface, kana)) != kana:
                    x["source_reading_before_kana_correction"] = kana
                    x["reading"] = kana = corrected
                for key in ("candidates", "accepted_reading_alternatives"):
                    if key in x:
                        x[key] = sorted({corrected_reading(surface, option) for option in x[key]} - {kana})
                status,spans=project(surface, kana, evidence, ruby_dictionary=ruby_dictionary)
                if not spans and (KANJI.search(surface) or any(map(latin,surface))):
                    flags.add("ruby_alignment")
                for l,h,k in spans:
                    r["ruby_spans"].append({"span":[a+l,a+h],"reading":k,"alignment":status})
            if flags:
                row={"span":[a,b],"reading":kana,"reasons":sorted(flags)}
                if x.get("candidates"):
                    row["candidates"]=x["candidates"]
                r["reading_review"].append(row)
                by_reason.update(flags)
        counts["sentences"]+=1
        counts["sentences_with_reading_review"]+=bool(r["reading_review"])
        counts["review_spans"]+=len(r["reading_review"])
        counts["ruby_spans"]+=len(r["ruby_spans"])
        r["reading_status"]="needs_review" if r["reading_review"] else "draft"
        r["privacy_status"]="awaiting_assessment"
    legacy = args.source=="fineweb2"
    prefix = "fineweb2" if legacy else "llm-jp"
    id_field = "fineweb2_row" if legacy else "source_record_id"
    source_description = "Corrected FineWeb2 2,000-sentence draw" if legacy else "LLM-jp Japanese Common Crawl"
    filename = "fineweb2-2000-readings.jsonl.gz" if legacy else "llm-jp-readings.jsonl.gz"
    summary={"counts":dict(counts),"review_reasons":dict(by_reason),
             "source":source_description,"model":"Sudachi B and MeCab/IPADIC locally"}
    data="".join(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n" for r in rows).encode()
    _publish(args.output/filename,gzip.compress(data,mtime=0))
    _publish(args.output/f"{prefix}-reading-summary.json",(json.dumps(summary,indent=2)+"\n").encode())
    if args.preview_ids:
        order=json.loads(args.preview_ids.read_bytes())
        lookup={r[id_field]:r for r in rows}
        title = "FineWeb2 draft readings" if legacy else "LLM-jp draft readings"
        _publish(args.output/f"{prefix}-ruby-preview.html",html_sample([lookup[i] for i in order],title).encode())
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
