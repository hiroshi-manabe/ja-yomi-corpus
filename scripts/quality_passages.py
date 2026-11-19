"""Japanese body-passage selection using only textual quality and adjacent source structure."""
from collections import Counter
import re

import body_coherence as coherence
import body_length
import body_recovery as recovery
import body_selection as body
import keyword_risk
import passage_methods

def _supports(index, width, signals, breaks, text):
    left, right = index - width, index + width
    if left < 0 or right >= len(signals) or any(breaks[left+1:right+1]):
        return False
    local = signals[left:right+1]
    if all(s.body for s in local):
        return True
    if (not signals[index].informal or not all(s.informal or s.body for s in local)
            or sum(s.informal for s in local) < width + 1):
        return False
    return all(s.punctuated or j == len(local)-1 or body.LINE_END.search(text, s.part.end, local[j+1].part.start)
               for j, s in enumerate(local))


class Document:
    def __init__(self, text):
        self.text = text
        self.records = list(passage_methods._source_records(text))
        self.parts = [p for p, _, _, _ in self.records]
        self.surfaces = [p.text for p in self.parts]
        edge_spans = body_length._invalid_edges(self.parts, text)
        self.edges = {i for i, p in enumerate(self.parts) if (p.start, p.end) in edge_spans}
        self.risks = {}

    def risk(self, blocked):
        key = frozenset(blocked)
        if key not in self.risks:
            self.risks[key] = keyword_risk.assess(s for i,s in enumerate(self.surfaces) if i not in key)
        return self.risks[key]

    def strict_centers(self, blocked, risk):
        parts, text = self.parts, self.text
        if risk and risk.sentences >= 30 and risk.concentrated >= .18 and risk.neighboring_overlap <= .16:
            return set()
        barrier = blocked | {i for i,s in enumerate(self.surfaces)
                             if coherence.CONTROL.search(s) or coherence.SECTION.search(s) or coherence.BAD_START.search(s)}
        for j in range(1, len(parts)-1):
            if any(i in blocked for i in (j-1, j, j+1)):
                continue
            tail = body.FORM.sub("", parts[j].text).rstrip(body.CLOSING).rstrip()
            if not body.END.search(tail) and not coherence._unpunctuated_is_supported(self.surfaces, j):
                barrier.add(j)
        usable_risk = self.risk(barrier)
        if usable_risk and usable_risk.warrants_review():
            return set()
        occurrences = Counter(s for i,s in enumerate(self.surfaces) if i not in barrier)
        signals = [body._signal(p, marks, i not in barrier, occurrences[p.text] > 1)
                   for i,(p, _, marks, _) in enumerate(self.records)]
        breaks = [True] * (len(parts) + 1)
        for i, (a,b) in enumerate(zip(parts,parts[1:]), start=1):
            gap = text[a.end:b.start]
            broken = ((a.text.endswith(("!", "！")) and not gap and re.search(r"[A-Za-zＡ-Ｚａ-ｚ][!！]$", a.text))
                      or (a.text.endswith(("」","』")) and body.QUOTE_CONTINUATION.match(b.text)))
            breaks[i] = bool(broken or len(body.LINE_END.findall(gap)) > 1 or i-1 in barrier or i in barrier)
            if broken:
                signals[i-1].body = signals[i-1].informal = False
                signals[i].body = signals[i].informal = False
        return {i for i in range(2,len(parts)-2)
                if _supports(i, 1, signals, breaks, text) and _supports(i, 2, signals, breaks, text)}

    def candidates(self, extra_barriers=()):
        blocked = self.edges.union(extra_barriers)
        risk = self.risk(blocked)
        if risk and (risk.warrants_review() or risk.sentences >= 15 and
                     (risk.concentrated >= .18 and risk.neighboring_overlap <= .16 or
                      risk.concentrated >= .30 and risk.neighboring_overlap <= .23)):
            return set()
        tokens = [recovery.terms(s) if i not in blocked else set() for i,s in enumerate(self.surfaces)]
        core = {i for i in self.strict_centers(blocked, risk)
                if recovery._grounded(i,self.parts,tokens,blocked)}
        repeats = Counter(s for i,s in enumerate(self.surfaces) if i not in blocked)
        barriers = blocked | {i for i,s in enumerate(self.surfaces) if repeats[s] > 1}
        for i in range(len(self.parts)):
            if i not in barriers and i not in core and recovery._rescue(i,self.parts,self.text,barriers):
                core.add(i)
        return core
