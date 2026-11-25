"""Collect cohesive prose with an independent route for complete turns and technical lines."""

import re
from collections import Counter

import body_selection as base
import body_coherence as coherent
import keyword_risk
from privacy_context import withheld_fragment_indices
from prose_passages import balanced_delimiters
from strict_selection import strict_reasons

CLEAR_END = re.compile(r"(?:です|ます|でした|ました|ません|でしょう|だった|かった|している|ている|でいる|"
                       r"ていた|でいた|てる|ない|じゃん|だよ|だね|そうだ|なんだ|なのだ|かな|よね|だな|"
                       r"だろう|みたい|ほしい|たい|つもり|ちゃった|と思う|[いきぎしちりっ]た|"
                       r"[一-龯][くぐぶむる]|[きみしべえれ]る)(?:よね|のか|よ|ね|か|んだ|からね)?$")
EXPERIENCE = re.compile(r"私|わたし|僕|ぼく|俺|自分|うち[はではの]|思[うっい]|気がする|気分|感じ[るた]|"
                        r"嬉し|楽し|好き|嫌い|ありがとう|よかった|けど|ちゃっ|だよ|よね|かな|じゃん|"
                        r"みたい|だろ|だな|ときは|やっぱ|してみた|[（(]笑[）)]|[wｗ]+$")
TECH = re.compile(r"USB|HDMI|Wi-?Fi|iOS|Android|Windows|Linux|Python|API|アプリ|サーバ|ソフト|"
                  r"コマンド|端末|パソコン|ドライバ|ファイル|ケーブル|配線|電源|回路|端子|アダプタ|"
                  r"レンズ|シャッター|露出|電圧|膜厚|センサー|周波数|半導体|基板|CPU|SSD|HDD|PC|"
                  r"メモリ|印刷|録音|設定画面|定理|関数|数式|露光|水溶液|反応液|培養|溶媒", re.I)
BREAK_HEAD = re.compile(r"^(?:[。、．，…・]|[をがへ](?!ん)|[にで](?:なる|変更する|セット|設定|して|した)|"
                        r"と(?:いうこと|して|話し|尋ね|答え|語り|言っ)|[とっ]てい[るた]|ようにして)")
BAD_PREVIOUS = re.compile(r"(?:[、，,「『（(]|ので|ため|にて|ながら|ように|ですが|たり|によって|"
                          r"という|というのは|につき|については|についての|ではなく|しており|ことから)$")
BAD_NEXT = re.compile(r"^(?:という(?:こと|わけ|もの|のは)|と(?:言っ|話し|説明|語っ|尋ね|返し|笑っ)|"
                      r"のですが|のだが|てい(?:た|る)|ようです|ことになります|を[しす]|に(?:なりました|した))")
PROSE_LINK = re.compile(r"(?:^|[、。])(?:しかし|一方|そのため|このように|こうして|その後|つまり|そこで|これら|"
                        r"それでも|以上|とはいえ|こうした|次に|例えば|その結果|したがって|さらに|これで)")
WORDS = re.compile(r"[一-龯々]{2,}|[ァ-ヺ][ァ-ヺー]{1,}|[a-zA-Z]{2,}")
FREQUENT = {"実際","場合","以上","以下","必要","可能","利用","今回","紹介","おすすめ","自分","最高","関連"}


def terms(t):
    out = set()
    for match in WORDS.finditer(t):
        token = match[0].lower()
        if token not in FREQUENT:
            out.add(token)
            if len(token) >= 3 and "一" <= token[0] <= "龯":
                out.update(token[k:k+2] for k in range(len(token)-1) if token[k:k+2] not in FREQUENT)
    return out


def _stem(t):
    return base.END.sub("",base.FORM.sub("",t).rstrip(base.CLOSING).rstrip()).rstrip()


def _bad_context(t):
    return (coherent.CONTROL.search(t) or coherent.SECTION.search(t) or coherent.BAD_START.search(t)
            or base.LAYOUT.search(t) or base.INTERFACE.search(t) or base.FUSION.search(t)
            or not balanced_delimiters(t))


def _grounded(i, parts, tokens, hidden):
    left = set().union(*(tokens[j] for j in range(max(0,i-2),i) if j not in hidden))
    right = set().union(*(tokens[j] for j in range(i+1,min(len(parts),i+3)) if j not in hidden))
    return bool(tokens[i] & (left | right) or left & right or PROSE_LINK.search(parts[i].text))


def _rescue(i, parts, text, blocked, *, expressive=False):
    t = parts[i].text
    if len(t) > 145 or len(t) < 4 or _bad_context(t) or BREAK_HEAD.search(t) or base.INCOMPLETE.search(_stem(t)):
        return None
    if any(reason != "short_without_stop" for reason in strict_reasons(t)):
        return None
    m = base.SPEAKER.match(t)
    quoted = t.startswith(("「", "『")) and t.endswith(("」", "』"))
    punctuated = base.END.search(base.FORM.sub("",t).rstrip(base.CLOSING))
    if punctuated and not (m or quoted or expressive or coherent.TALK.search(t)):
        return None
    neighbors = []
    for j in (i-1,i+1):
        if j < 0 or j >= len(parts):
            continue
        if j in blocked:
            return None
        s = parts[j].text
        a,b = (parts[j],parts[i]) if j<i else (parts[i],parts[j])
        gap = text[a.end:b.start]
        if len(base.LINE_END.findall(gap)) > 1:
            continue
        if _bad_context(s) or (j<i and BAD_PREVIOUS.search(s)) or (j>i and BAD_NEXT.search(s)):
            return None
        if not gap and not (base.END.search(a.text.rstrip(base.CLOSING)) or a.text.endswith(("」","』"))):
            return None
        if j > i and not punctuated and not base.LINE_END.search(gap):
            return None
        neighbors.append(s)
    if not neighbors:
        return None
    stem = _stem(t)
    finite = bool(CLEAR_END.search(stem) or base.PREDICATE.search(stem))
    literal_quote = bool(quoted or m)
    if not finite or len(base.HIRA.findall(stem)) < 2:
        return None
    # Require positive independent evidence in context. Titles in collections
    # of links often read like a complete question when examined on their own.
    companion = any(not _bad_context(s) and (CLEAR_END.search(_stem(s)) or base.PREDICATE.search(_stem(s)))
                    and len(base.HIRA.findall(s)) >= 4 for s in neighbors)
    if not companion:
        return None
    if literal_quote:
        speaking = any(s.startswith(("「","『")) or base.SPEAKER.match(s) or re.search(
            r"言[っうい]|話[しす]|答え|尋ね|聞[きいく]|口を|返事|声を|頷|振り向|つぶや|ほほえ|笑",s) for s in neighbors)
        return "recovery_dialogue" if speaking or EXPERIENCE.search(t) else None
    if expressive and not base.DEPENDENT_HEAD.search(stem) and len(base.HIRA.findall(stem)) >= 3:
        return "recovery_informal"
    if not punctuated and TECH.search(t + " " + " ".join(neighbors)):
        if (coherent.INSTRUCTION.search(t) and any(TECH.search(s) or coherent.INSTRUCTION.search(s) for s in neighbors)
                or TECH.search(t) and CLEAR_END.search(stem) and any(TECH.search(s) for s in neighbors)):
            return "recovery_technical"
    if EXPERIENCE.search(t) and CLEAR_END.search(stem):
        if any(EXPERIENCE.search(s) or base.SPEAKER.match(s)
               or (base.END.search(s.rstrip(base.CLOSING)) and len(base.HIRA.findall(s)) >= 6) for s in neighbors):
            return "recovery_informal"
    return None


def evaluate_document(text, *, is_template=None, withheld_spans=frozenset()):
    parts, initial = coherent.evaluate_document(text, is_template=is_template, withheld_spans=withheld_spans)
    masks = {k:set() for k in ("core", "recovery_dialogue", "recovery_technical", "recovery_informal")}
    hidden = withheld_fragment_indices(text,parts)
    hidden.update(i for i,p in enumerate(parts) if (p.start,p.end) in withheld_spans or
                  (i not in hidden and is_template and is_template(p.text)))
    public = [p.text for i,p in enumerate(parts) if i not in hidden]
    risk = keyword_risk.assess(public)
    # On shorter sources, several repeated terms with little carryover of the
    # remaining vocabulary are also consistent with a substituted source page.
    risk_page = risk and (risk.warrants_review() or risk.sentences >= 15 and (
        risk.concentrated >= .18 and risk.neighboring_overlap <= .16 or
        risk.concentrated >= .30 and risk.neighboring_overlap <= .23))
    if not risk_page:
        tokens = [terms(p.text) if i not in hidden else set() for i,p in enumerate(parts)]
        masks["core"] = {i for i in initial["body_strict"] if _grounded(i,parts,tokens,hidden)}
        repeats = Counter(public)
        blocked = hidden | {i for i,p in enumerate(parts) if repeats[p.text] > 1}
        for i in range(len(parts)):
            if i in blocked or i in masks["core"]:
                continue
            route = _rescue(i,parts,text,blocked)
            if route:
                masks[route].add(i)
    rescue = masks["recovery_dialogue"] | masks["recovery_technical"] | masks["recovery_informal"]
    masks["final"] = masks["core"] | rescue
    masks["body"] = masks["final"]
    masks["body_strict"] = masks["core"]
    return parts,masks
