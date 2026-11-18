"""Compare independent, offset-preserving eligibility signals for Japanese web sentences."""

import re
from dataclasses import dataclass, replace
from itertools import groupby

import fineweb_pilot as pilot
import kanji_pair_pilot as pairs
import keyword_risk
import prose_passages as passage
import strict_selection as strict


# These are positive signs of a finished utterance. They are particularly useful
# for an unpunctuated line, which otherwise could just be a heading or list item.
FINITE = re.compile(
    r"(?:です|ます|ません|でした|ました|でしょう|だろう|だった|だよ|だね|だな|なのだ|"
    r"ている|でいる|ていた|でいた|てる|てた|かった|した|きた|った|れた|いた|"
    r"ない|たい|ほしい|らしい|やすい|にくい|みたい|ください|下さい|しよう|"
    r"だと思う|買う|行く|行こう|かな|よね|だっけ|なのか|ですか|だ[わぞ]|じゃん|だ)"
    r"(?:よ|ね|な|わ|ぞ|ぜ|か|よね|かな|のかな)?\Z"
)
PARTICLE = re.compile(r"から|まで|より|ので|けど|って|[はがをにへでも]")
HIRAGANA = re.compile(r"[ぁ-ゖ]")
FORM = re.compile(r"(?:（笑）|\(笑\)|[wｗ]{1,4})$")
BAD_TAIL = re.compile(r"(?:かもしれ|ということでの|ですが|ましたが|だったが|としての|における)\Z")
BAD_HEAD = re.compile(r"^(?:を(?:して|する|使|紹介|ご覧)|が(?:あるため|行われ)|という反応[。!?！？]?$)")
LAYOUT = re.compile(
    r"^\s*(?:[-•■□▶▷◆★]\s|【(?:PR|広告|ランキング|商品番号|送料無料)】|"
    r"[0-9０-９]{4}[-/年][0-9０-９]{1,2}[-/月][0-9０-９]{1,2}日?\s+[■□◆▶]|[|｜])|"
    r"(?:https?://|(?:[|｜][^|｜]{0,16}){3}[|｜])", re.I
)
# A sequence of short comma-delimited noun fields is strong list evidence even
# if the last item has a polite ending. Two syntactic fields retain running prose.
LIST_SPLIT = re.compile(r"[,，、]")
EMPHATIC_CLAUSE = re.compile(r"(?:なので|ですので|ますので|ましたので|たら|ならば|だけれども)\Z")
CONTINUING_QUOTE = re.compile(r"^(?:という(?:よう|もの|わけ|反応|言葉|意味|こと)|と(?:言って|いいながら|声を))")
LABEL_PREFIX = re.compile(r"^【[^】]{2,12}(?:について|のご案内|の注意|はこちら)】[ 　]")
SPEAKER = re.compile(r"^(?:[一-鿿ぁ-ゖァ-ヺA-Za-z]{1,10}[：:]\s*|[「『].+[」』]$)")


# A following physical line can complete these syntactically dependent forms.
# A period, intervening blank line or a withheld span takes precedence.
DEPENDENT_LINE_END = re.compile(
    r"(?:にて|における|をめぐる|に基づく|をはじめとする|に伴う|に対する|"
    r"の(?:絶え|尽き|やま|欠かせ|途切れ)ない)$"
)
# A nominal introductory string immediately fused to a temporal reset.
# Match the beginning narrowly so an ordinary date inside a sentence is safe.
FUSED_DURATION = re.compile(
    r"^[一-鿿ぁ-ゖァ-ヺー]{7,28}[一-鿿][0-9０-９]{1,4}年(?:もの間|にわた(?:り|って))、"
)


@dataclass(frozen=True)
class Fragment:
    text: str
    start: int
    end: int


@dataclass
class _Evidence:
    fragment: Fragment
    section: int
    withheld: bool
    baseline: bool
    eligible: bool
    dot: bool
    ending: bool
    finite: bool
    syntax: bool
    spoken: bool


def _source_records(source):
    end = 0
    for text, line, marks in pilot.flagged_candidates(source):
        start = source.index(text, end)
        previous_end = end
        end = start + len(text)
        yield Fragment(text, start, end), line, marks, previous_end


def source_fragments(source):
    """Yield the same stable spans without scoring or a template lookup."""
    for fragment, _, _, _ in _source_records(source):
        yield fragment


def _evidence(source, is_template, withheld_spans):
    rows = []
    section = 0
    for part, line, marks, previous_end in _source_records(source):
        text, start, end = part.text, part.start, part.end
        if len(passage.NEWLINE.findall(source, previous_end, start)) > 1:
            section += 1
        private = (start, end) in withheld_spans
        narrow = not private and pairs.passes_targeted_filter(text, line, marks)
        reasons = strict.strict_reasons(text) if narrow else ("layout",)
        matched = bool(is_template and is_template(text)) if narrow else False
        baseline = narrow and not reasons and not matched
        eligible = (not matched and all(reason == "short_without_stop" for reason in reasons)
                    and passage.balanced_delimiters(text)
                    and not passage.DETACHED_ENDING.fullmatch(text)
                    and not passage.GLUED_HEADING.search(text)
                    and not LAYOUT.search(text) and not LABEL_PREFIX.search(text))
        if eligible and len(text) >= 32 and sum(text.count(c) for c in ",，、") >= 6:
            fields = LIST_SPLIT.split(text)
            grammatical = sum(len(HIRAGANA.findall(field)) >= 3 for field in fields)
            if grammatical <= 2 and len(fields) >= 8:
                eligible = False
        ending = strict._end_before_closers(text)
        terminal = ending.endswith(tuple(strict.END_MARKS))
        dot = bool(passage.DOT.search(text))
        # Remove only the visible ending of a sentence for feature extraction;
        # preserve the original text and offsets.
        stem = FORM.sub("", text.rstrip(strict.CLOSERS.replace("）", "").replace(")", "")))
        stem = strict._end_before_closers(stem).rstrip(strict.END_MARKS).rstrip()
        finite = bool(FINITE.search(stem))
        kana = len(HIRAGANA.findall(stem))
        syntax = bool(finite or (kana >= 4 and PARTICLE.search(stem)))
        spoken = bool(SPEAKER.search(text) or (terminal and ending[-1] in "!！?？"))
        eligible = (eligible and (terminal or finite)
                    and not BAD_HEAD.search(text) and not BAD_TAIL.search(stem)
                    and not (ending.endswith(("!", "！")) and EMPHATIC_CLAUSE.search(stem)))
        rows.append(_Evidence(part, section, private or matched, baseline, eligible, dot, terminal, finite, syntax, spoken))

    for a, b in zip(rows, rows[1:]):
        if a.section != b.section or a.withheld or b.withheld:
            continue
        left, right = a.fragment.text, b.fragment.text
        if ((passage.QUOTED_END.search(left) and passage.CONTINUING_PARTICLE.match(right))
                or ((a.spoken or passage.QUOTED_END.search(left)) and CONTINUING_QUOTE.match(right))
                or (left.endswith("かもしれ") and right.startswith(("な", "ま")))):
            a.eligible = b.eligible = False
    return rows


def _select(rows):
    masks = {name: set() for name in ("strict", "consecutive", "local_ratio", "sandwich", "hybrid")}
    consecutive, ratio, sandwich, hybrid = (masks[k] for k in ("consecutive", "local_ratio", "sandwich", "hybrid"))
    masks["strict"] = {i for i, row in enumerate(rows) if row.baseline}
    # Blank lines and every excluded fragment are hard barriers. Ratios are
    # local to this continuous block; long documents do not qualify wholesale.
    for (section, eligible), indices in groupby(range(len(rows)), lambda i: (rows[i].section, rows[i].eligible)):
        if not eligible:
            continue
        block = list(indices)
        lo, hi = block[0], block[-1] + 1
        dots = {i for i in block if rows[i].dot}
        strong = {i for i in dots if rows[i].syntax}
        for i in block:
            row = rows[i]
            if i in dots and i + 1 in dots:
                consecutive.update((i, i + 1))
            if i in strong and i + 1 in strong:
                hybrid.update((i, i + 1))
            looks_complete = row.ending or row.finite
            window = range(max(lo, i - 2), min(hi, i + 3))
            if len(window) >= 3 and 5 * sum(j in dots for j in window) >= 3 * len(window) and looks_complete:
                ratio.add(i)
                if ((row.syntax or row.spoken) and sum(j in strong for j in window) >= 2
                        and (row.ending or lo < i < hi - 1)):
                    hybrid.add(i)
            if i - 1 in dots and i + 1 in dots and looks_complete:
                sandwich.update((i - 1, i, i + 1))
                if i - 1 in strong and i + 1 in strong and (row.syntax or row.spoken):
                    hybrid.update((i - 1, i, i + 1))
            # Dialogue need not end in 。. Two adjacent finished utterances,
            # one with substantive grammatical evidence, support one another.
            if i + 1 < hi:
                other = rows[i + 1]
                if (row.spoken and other.spoken and (row.syntax or other.syntax)
                        and (row.ending or row.finite) and (other.ending or other.finite)):
                    hybrid.update((i, i + 1))
                # Adjacent grammatical, unpunctuated physical lines are another
                # independent source of support (e.g. diaries and tech notes).
                if (row.finite and other.finite and not (row.ending and other.ending)
                        and len(row.fragment.text) >= 8 and len(other.fragment.text) >= 8):
                    hybrid.update((i, i + 1))
    return masks


def evaluate_document(text, *, is_template=None, withheld_spans=frozenset(), fluency_model=None):
    """Return ordered Fragment objects and sets of their indexes for each method.

    is_template(surface) should return true only for an externally confirmed
    substitution. Exact withheld_spans (original start, end) are ineligible and
    break context windows in every method. The scorer receives one document.
    """
    rows = _evidence(text, is_template, withheld_spans)
    masks = _select(rows)
    joined = {i for i, row in enumerate(rows)
              if not row.withheld and FUSED_DURATION.search(row.fragment.text)}
    for i, (a, b) in enumerate(zip(rows, rows[1:])):
        if a.withheld or b.withheld or a.section != b.section or a.ending:
            continue
        if (DEPENDENT_LINE_END.search(a.fragment.text)
                and passage.NEWLINE.search(text, a.fragment.end, b.fragment.start)):
            joined.update((i, i + 1))
    if joined:
        adjusted = [replace(row, eligible=False) if i in joined else row for i, row in enumerate(rows)]
        masks["bounded"] = _select(adjusted)["hybrid"]
    else:
        masks["bounded"] = set(masks["hybrid"])
    risk = keyword_risk.assess(row.fragment.text for row in rows if not row.withheld)
    masks["keyword_screened"] = (set() if risk and risk.warrants_review()
                                 else set(masks["bounded"]))
    if fluency_model is not None:
        # Respect both source section boundaries and privacy holes when using
        # neighboring sentences to corroborate a fluency outlier.
        filtered = set(masks["hybrid"])
        sections = groupby(range(len(rows)), lambda i: (rows[i].section, rows[i].withheld))
        for (_, withheld), indices in sections:
            if withheld:
                continue
            positions = list(indices)
            bad = fluency_model.source_flags([rows[i].fragment.text for i in positions])
            filtered.difference_update(positions[j] for j in bad)
        masks["fluency"] = filtered
    return [r.fragment for r in rows], masks
