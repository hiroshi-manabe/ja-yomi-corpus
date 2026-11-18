"""Find passages that share the wording of several known keyword-substitution sentences."""

import difflib
import re
import unicodedata
from collections import defaultdict

from passage_methods import source_fragments
from privacy_context import withheld_fragment_indices


SEED_ROWS = (390285211, 211134516, 108029021, 352333357, 78065946)
VALIDATION_ROWS = (238459651,309339233,323299665,284433235,309859200,52180453)
WINDOW = 14
LAYOUT = re.compile(r'クリック|ログイン|ホームページ|プライバシー|利用規約|JavaScript|無断転載|ショッピングカート|コメントを|メールアドレス|コピーライト|を入力して|お届け|お問い合わせ|このサイト')
JAPANESE = re.compile(r'[ぁ-ゖ]')
LEXICAL = re.compile(r'[一-龯ァ-ヶ]')


def _normalized(surface):
    return ''.join(unicodedata.normalize('NFKC',surface).split())


def _usable_fragments(text):
    parts = list(source_fragments(text))
    hidden = withheld_fragment_indices(text,parts)
    return [(i,_normalized(f.text)) for i,f in enumerate(parts)
            if i not in hidden and 22 <= len(f.text) <= 350 and not LAYOUT.search(f.text)]


class SpinnerIndex:
    def __init__(self, sources):
        from ahocorasick_rs import AhoCorasick, Implementation
        anchors = defaultdict(set)
        self.sentences = []
        for row, text in sources:
            for pos, s in _usable_fragments(text):
                number = len(self.sentences)
                self.sentences.append((row,pos,s))
                for i in range(0,len(s)-WINDOW+1,4):
                    token = s[i:i+WINDOW]
                    if JAPANESE.search(token) and LEXICAL.search(token):
                        anchors[token].add(number)
        # Frequent shared snippets give little evidence of a specific originating sentence.
        tokens = sorted(a for a,ids in anchors.items() if len(ids)<=3)
        self.ids = [sorted(anchors[t]) for t in tokens]
        self.automaton = AhoCorasick(tokens,implementation=Implementation.ContiguousNFA) if tokens else None

    def matches(self,text):
        if not self.automaton:
            return []
        # Avoid tokenizing or privacy-scanning documents that lack any learned wording.
        if not self.automaton.find_matches_as_indexes(_normalized(text)):
            return []
        result=[]
        for i,s in _usable_fragments(text):
            matched = self.automaton.find_matches_as_indexes(s,overlapping=True)
            candidates = {k for anchor,_,_ in matched for k in self.ids[anchor]}
            for k in candidates:
                row,j,other = self.sentences[k]
                if len(s) * 2 < len(other) or len(other) * 2 < len(s):
                    continue
                match = difflib.SequenceMatcher(None,s,other,autojunk=False)
                spans = [b.size for b in match.get_matching_blocks() if b.size>=4]
                count = sum(spans)
                # Two shared clauses around differing material can survive keyword substitution.
                # Exact substantial sentences can also expose a copied paragraph from a seed.
                if count >= 23 and 2*count >= 1.20*(len(s)+len(other)) and (max(spans)>=24 or len(spans)>=2):
                    result.append((i,row,j,s==other,count))
        return result


def warrants_exclusion(matches):
    strong = [(i,row,j,exact,n) for i,row,j,exact,n in matches if n>=28]
    centers = {m[0] for m in strong}
    seeds = {(m[1],m[2]) for m in strong}
    return len(centers)>=3 and len(seeds)>=3


def audit():
    from concurrent.futures import ThreadPoolExecutor
    import json
    from pathlib import Path
    from review_selection_sample import audit_frame
    import source_snapshot as source
    labels = json.loads((Path(__file__).resolve().parents[1]/'docs/document-cap-review.json').read_bytes())
    clean = [int(k) for k,v in labels.items() if set(v['labels']) == {'p'}]
    unseen = audit_frame(20261119491, block_count=12, width=32)
    groups = [list(SEED_ROWS), list(VALIDATION_ROWS), clean] + [unseen[i:i+32] for i in range(0,len(unseen),32)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        docs = {r:d['text'] for part in pool.map(lambda ids:list(source.selected_rows(ids,columns=('text',))),groups) for r,d in part}
    index = SpinnerIndex((r,docs[r]) for r in SEED_ROWS)
    report = {'revision':source.REVISION, 'seed_sentences':len(index.sentences), 'anchors':len(index.ids)}
    for name, rows in [('independent_corrupt',VALIDATION_ROWS),('clean_controls',clean),('fresh',unseen)]:
        matches = [index.matches(docs[r]) for r in rows]
        report[name] = {'documents':len(rows),'any_matching_passages':sum(map(bool,matches)),
                        'would_omit':sum(warrants_exclusion(m) for m in matches)}
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    audit()
