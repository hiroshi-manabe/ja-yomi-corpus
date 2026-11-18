"""Select adjacent Japanese prose sentences without joining or rewriting source text."""

import re
from dataclasses import dataclass

import fineweb_pilot as pilot
import kanji_pair_pilot as pairs
import strict_selection as strict


CLOSE = {"「": "」", "『": "』", "（": "）", "(": ")", "【": "】", "［": "］",
         "[": "]", "〈": "〉", "《": "》", "〔": "〕"}
RIGHT = frozenset(CLOSE.values())
DOT = re.compile(r"(?<![。｡.!?．！？…‥])。[" + re.escape(strict.CLOSERS) + r"]*$")
QUESTION_OR_EXCLAMATION = re.compile(r"[!?！？][" + re.escape(strict.CLOSERS) + r"]*$")
QUOTED_END = re.compile(r"[。！!？?][」』]+$")
CONTINUING_PARTICLE = re.compile(r"^(?:と[い言呼思話尋答書]|って|[をにはがのへ]|から|まで|など)")
DETACHED_ENDING = re.compile(r"^(?:しております|ております|ています|ました|ません|ます)[。!?！？]+$")
GLUED_HEADING = re.compile(r"(?:ます|です|ください|ました|でした|ません)【[^】]{1,12}】\S")
NEWLINE = re.compile(r"\r\n|[\r\n]")


@dataclass
class PassageMembership:
    strict: set
    document_gate: set
    local_runs: set
    anchored: set
    reasons: dict


def balanced_delimiters(text):
    stack = []
    for char in text:
        if char in CLOSE:
            stack.append(CLOSE[char])
        elif char in RIGHT and (not stack or stack.pop() != char):
            return False
    return not stack


def passage_membership(text, url, *, repeated=frozenset(), extra_reasons=None):
    """Return sets of zero-based indices in the original flagged_candidates(text) sequence.

    A blank physical line is a hard boundary. One newline keeps its original
    adjacency. Failed candidates remain in the sequence, where they break a run.
    extra_reasons(fragment) optionally supplies more blockers, e.g. local advertising.
    """
    fragments = []
    blank_before = []
    reasons = {}
    baseline = set()
    end = 0
    for i, (fragment, line, marks) in enumerate(pilot.flagged_candidates(text)):
        # The splitter emits every nonempty candidate in order, preserving its
        # surface. Only trimmed whitespace can intervene at these exact offsets.
        start = text.index(fragment, end)
        gap = text[end:start]
        newlines = len(NEWLINE.findall(gap))
        blank_before.append(newlines > 1)
        end = start + len(fragment)
        if (pairs.passes_targeted_filter(fragment, line, marks)
                and not strict.selection_reasons(fragment, url, repeated=repeated)):
            baseline.add(i)
            problems = list(extra_reasons(fragment)) if extra_reasons else []
            if not balanced_delimiters(fragment):
                problems.append("unbalanced_delimiters")
            if DETACHED_ENDING.fullmatch(fragment):
                problems.append("detached_ending")
            if GLUED_HEADING.search(fragment):
                problems.append("embedded_section_heading")
            if problems:
                reasons[i] = tuple(problems)
        if i and newlines <= 1:
            previous = fragments[-1]
            # A quoted title or utterance followed by its particle is part of
            # one sentence. Neither half is safe as an independent item.
            quoted_split = QUOTED_END.search(previous) and CONTINUING_PARTICLE.match(fragment)
            auxiliary_split = previous.endswith("かもしれ") and fragment.startswith(("な", "ま"))
            if quoted_split or auxiliary_split:
                reason = "split_after_quoted_text" if quoted_split else "split_auxiliary"
                for j in (i - 1, i):
                    if j in baseline:
                        reasons[j] = (*reasons.get(j, ()), reason)
        fragments.append(fragment)

    # The document comparator deliberately uses only the earlier strict rules
    # and the literal ending. Its other fragments can be anywhere on the page.
    literal_dots = {i for i in baseline if strict._end_before_closers(fragments[i]).endswith("。")}
    qualifying_page = any(i - 1 in literal_dots and not blank_before[i] for i in literal_dots)
    usable = baseline.difference(reasons)
    dots = {i for i in usable if DOT.search(fragments[i])}
    run = set()
    for i in dots:
        if i - 1 in dots and not blank_before[i]:
            run.update((i - 1, i))
    anchored = set(run)
    for i in usable.difference(run):
        if not QUESTION_OR_EXCLAMATION.search(fragments[i]):
            continue
        left = i - 1 in run and not blank_before[i]
        right = i + 1 in run and not blank_before[i + 1]
        if left or right:
            anchored.add(i)
    return PassageMembership(baseline, baseline.copy() if qualifying_page else set(), run, anchored, reasons)


def final_membership(text, url, *, repeated=frozenset(), repeated_places=frozenset(), apply_page_filter=True):
    """Apply the working prose profile and its place-template blockers together."""
    from geographic_context import place_filter_for_page
    from locality_templates import geographic_page_reasons

    page_reasons = geographic_page_reasons(text) if apply_page_filter else ()
    fragment_reasons = place_filter_for_page(text, url, repeated=repeated, repeated_places=repeated_places)

    def location_reasons(fragment):
        return page_reasons + fragment_reasons(fragment)

    return passage_membership(text, url, repeated=repeated, extra_reasons=location_reasons)
