"""Experimental structural guards for whole Japanese sentence occurrences in original context."""

import re
import unicodedata
from collections import defaultdict

TERMINATED = re.compile(r'[。！？!?][」』”）)]*$')
REPORTING = re.compile(r'^(?:[」』”]\s*)?(?:(?:って|と)(?:言(?:っ|い|う|わ|え)|思(?:っ|い|う|え)|感じ|発言|述べ|語(?:っ|り|る)|'
                       r'興奮|叫(?:ん|び|ぶ)|笑(?:っ|い|う)|喜(?:ん|び|ぶ)|尋ね|答え|伝え|書(?:い|き|く)|指摘|聞(?:い|き|く))|'
                       r'など(?:と|を)?(?:想定|考え|解釈|紹介|列挙|挙げ|説明|感じ))')
INNER_TURN = re.compile(r'(?:ました|だった|でした|ですね|です|ます|だったよ|だよね|かな|だな)[ 　]*'
                        r'(?:[（(][笑泣汗爆][）)]|[wｗ]{2,}|[~～〜]+[ 　]+)[ 　]*(?P<next>[^\s、。！？!?」』]{4,})')
ATTACHED = re.compile(r'^(?:と(?:いう|い[っわ]|思)|って|だ(?:け|し|けど)|で(?:は|す|も)|か(?:ら|と)|け[どれ]|し(?:かしながら|ながら)|の[でには]|なら|[をがもに、。])')
ENUM = re.compile(r'^\s*(?:\([0-9一二三四五六七八九十]{1,3}\)|[0-9]{1,2}[.)．、]|[0-9]{1,2}\s+)(?=\s*[ぁ-んァ-ヺ一-龯「])')
SHOP = re.compile(r'送料|発送|配送|決済|代金引換|お支払[いい]|ご注文|お買い上げ|購入手続')
TRANSACTION_ACTION = re.compile(r'(?:選択(?:欄|で)|プルダウン|フォーム|入力欄|チェック欄|選択肢).{0,22}(?:お選び|を選択|ご入力|チェックを入れ)')
SALES_HEADING = re.compile(r'(?:を(?:集め|まとめ|紹介し|ピックアップし)ました|を一挙紹介|を徹底紹介)[。！!]?$')
PARTICLE = re.compile(r'(?:だけ|のみ)でに(?=[一-龯ァ-ヺ])|を(?:経験|利用|確認|検討|説明|提案|紹介|設定|作成|実施|選択|練習|研究|比較|観察|分析|登録|報告)を(?:する|すれ|した|して|しま|しな|しよ)')
WARRANTY_CUES = re.compile(r'保証|保障|アフターサービス|新品交換|交換|領収書|納品書|修理')
WARRANTY_PARTICLE = re.compile(
    r'アフターサービスと連絡して[、,]?解決できない場合|'
    r'(?:製品|機器|商品)(?:故障|不具合)ござい(?:ましたら|ます場合)|'
    r'(?:領収書|納品書|レシ[ー–−-]ト)[^。!?\n]{0,28}のご?(?:提供|提示)必要(?:になります|となります|です)'
)


def reasons(text,parts,hidden=()):
    hidden=set(hidden)
    values=['' if j in hidden else unicodedata.normalize('NFKC',p.text).strip() for j,p in enumerate(parts)]
    gaps=[text[a.end:b.start] for a,b in zip(parts,parts[1:])]
    assigned=defaultdict(set)
    for i,s in enumerate(values):
        if not s:
            continue
        if i and values[i-1] and len(re.findall(r'\r\n|[\n\r\u2028\u2029]',gaps[i-1]))<=1:
            if REPORTING.match(s) and TERMINATED.search(values[i-1]):
                assigned[i-1].add('attached_report')
                assigned[i].add('attached_report')
        if any(not ATTACHED.match(m['next']) for m in INNER_TURN.finditer(s)):
            assigned[i].add('internal_turn')
        if ENUM.match(s):
            siblings=[values[j] for j in range(max(0,i-4),min(len(parts),i+5)) if j!=i]
            if any(ENUM.match(v) for v in siblings):
                assigned[i].add('numbered_clause' if TERMINATED.search(s) else 'numbered_heading')
        if TRANSACTION_ACTION.search(s) and SHOP.search(' '.join(values[max(0,i-1):i+2])):
            assigned[i].add('transaction_prompt')
        if (0<i<len(parts)-1 and not gaps[i-1] and not gaps[i] and len(s)<=18 and s.endswith(('!','?'))
                and values[i-1].endswith(('!','?')) and SALES_HEADING.search(values[i+1])):
            assigned[i].add('heading_cluster')
        if PARTICLE.search(s):
            assigned[i].add('duplicate_particle')
        if WARRANTY_PARTICLE.search(s):
            nearby = ' '.join(values[max(0, i-2):i+3])
            if len(set(WARRANTY_CUES.findall(nearby))) >= 2:
                assigned[i].add('warranty_particle')
    return dict(assigned)


CORE=frozenset({'attached_report','internal_turn','numbered_heading','transaction_prompt','heading_cluster'})
BROAD=CORE|{'numbered_clause','duplicate_particle','warranty_particle'}

# Both rules identified genuinely fused turns outside the development frame.
SELECTED_REASONS=frozenset({'attached_report','internal_turn'})
