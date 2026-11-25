"""Japanese body-passage selection using only textual quality and adjacent source structure."""
from collections import Counter
from dataclasses import replace
import re

from bccwj_manual_cleanup import faces
import body_coherence as coherence
import body_length
import body_selection as body
import keyword_risk
import passage_methods

from prose_passages import balanced_delimiters
from strict_selection import _end_before_closers, strict_reasons


# Cyrillic (including extensions and modifiers), Hangul syllables and jamo,
# Hangul tone marks, and compatibility forms of Hangul letters.
EXCLUDED_SCRIPT = re.compile(
    r"[\u0400-\u052f\u1c80-\u1c8f\u2de0-\u2dff\ua640-\ua69f\U0001e030-\U0001e08f"
    r"\u1100-\u11ff\u302e-\u302f\u3130-\u318f\u3200-\u321e\u3260-\u327e"
    r"\ua960-\ua97f\uac00-\ud7ff\uffa0-\uffdc]"
)

RELATED_CARDS = re.compile(
    r"(?m)^[ \t]*(?:この記事の編集者は以下の記事も(?:オススメ|おすすめ)しています|"
    r"関連記事|おすすめ記事|あわせて読みたい)[。:：]?[ \t]*\r?\n"
    r"(?:[ \t]*[^\r\n]{2,199}[^\r\n。 \t][ \t]*(?:\r?\n|$)){2,}"
)
SHARE_CARD = re.compile(
    r"(?m)^[ \t]*この記事が気に入ったら[ \t]*\r?\n"
    r"[ \t]*いいね[！!]しよう[。！!]?[ \t]*(?:\r?\n|$)"
    r"(?:[ \t]*[^\r\n。]{2,30}の最新情報をお届けします。[ \t]*(?:\r?\n|$))?"
)
CLIPPED_PRICE_OPENING = re.compile(
    r"^[0-9０-９][0-9０-９,，]*[.．][0-9０-９]+(?:ドル|円|ユーロ|ポンド|ポイント)[、，,]"
    r"\s*[^。？！!?、，,\s]{2,20}(?:は|が)"
)


def _sentence_form(text):
    tail = _end_before_closers(body.FORM.sub("", text))
    punctuation = body.END.search(tail)
    stem = tail[:punctuation.start()].rstrip() if punctuation else tail
    if (not 3 <= len(text) <= 210 or EXCLUDED_SCRIPT.search(text) or not balanced_delimiters(text)
            or body.LAYOUT.search(text) or body.INTERFACE.search(text) or body.FUSION.search(text)
            or coherence.CONTROL.search(text) or coherence.BAD_START.search(text)
            or body.DEPENDENT_HEAD.search(text) or body.INCOMPLETE.search(stem)
            or any(flag != "short_without_stop" for flag in strict_reasons(text))):
        return False, False
    if punctuation:
        return True, False
    # Require evidence of a complete utterance before considering its neighbors.
    return False, bool(len(body.HIRA.findall(stem)) >= 2 and body.PREDICATE.search(stem)
                       and not coherence.SECTION.search(text))


class Document:
    def __init__(self, text):
        self.text = text
        self.records = list(passage_methods._source_records(text))
        self.parts = [p for p, _, _, _ in self.records]
        self.surfaces = [p.text for p in self.parts]
        # Use the ending before a recognized emoticon for grammar and context.
        # Selection still returns the original fragments and coordinates.
        self.checking_parts = []
        for part in self.parts:
            surface = part.text.rstrip()
            if surface.endswith((")", "）", "ノ", "丿", "ﾉ", "彡", "☆", "°")):
                for start, end in faces(surface):
                    if end == len(surface) and surface[:start].strip():
                        part = replace(part, text=surface[:start].rstrip())
                        break
            self.checking_parts.append(part)
        edge_spans = body_length._invalid_edges(self.checking_parts, text)
        self.edges = {i for i, p in enumerate(self.parts) if (p.start, p.end) in edge_spans}
        navigation = [m.span() for rule in (RELATED_CARDS, SHARE_CARD) for m in rule.finditer(text)]
        if navigation:
            self.edges.update(i for i, p in enumerate(self.parts)
                              if any(p.start < end and start < p.end for start, end in navigation))
        if self.parts and not text[:self.parts[0].start].strip() and CLIPPED_PRICE_OPENING.match(self.parts[0].text):
            self.edges.add(0)
        self.risks = {}

    def risk(self, blocked):
        key = frozenset(blocked)
        if key not in self.risks:
            self.risks[key] = keyword_risk.assess(s for i,s in enumerate(self.surfaces) if i not in key)
        return self.risks[key]

    def candidates(self, extra_barriers=()):
        blocked = self.edges.union(extra_barriers)
        risk = self.risk(blocked)
        if risk and (risk.warrants_review() or risk.sentences >= 15 and
                     (risk.concentrated >= .18 and risk.neighboring_overlap <= .16 or
                      risk.concentrated >= .30 and risk.neighboring_overlap <= .23)):
            return set()
        repeats = Counter(s for i, s in enumerate(self.surfaces) if i not in blocked)
        eligible, borderline = set(), set()
        for i, (part, _, marks, _) in enumerate(self.records):
            if i in blocked or marks or repeats[part.text] > 1:
                continue
            strong, weak = _sentence_form(self.checking_parts[i].text)
            if strong:
                eligible.add(i)
            elif weak:
                borderline.add(i)

        # Only independently accepted neighbors can support a borderline line.
        rescued = set()
        for i in borderline:
            if i - 1 not in eligible or i + 1 not in eligible:
                continue
            previous, current, following = self.parts[i-1:i+2]
            before = self.text[previous.end:current.start]
            after = self.text[current.end:following.start]
            if (len(body.LINE_END.findall(before)) == len(body.LINE_END.findall(after)) == 1
                    and not before.strip() and not after.strip()):
                rescued.add(i)
        return eligible | rescued
