"""Compare original document length ceilings after guarding the actual sentence boundaries."""

import re

import body_recovery
from passage_methods import source_fragments
from selection_manifest import text_digest

GRADES = (35, 50, 80)
LIST_MARK = re.compile(r"^\s*(?:[◇◆□■▲△▽▼◯○●◎▫▪◦•▶▷►☑✓✔☆★※]|[①-⑳]|[-*+]\s|\[[ x✓]\])")
QUOTE_JOIN = re.compile(r"^(?:って|[をが]|には|にも|などと|と(?!ころ|ても|にかく|は[い言]え|りあえず|きどき|んでも))")
TRAILING = re.compile(r"(?:のに|ものの|にしろ|としては|をはじめ|するため|するよう|というのも|ように|"
                      r"けれども|であって|があるため|というのは|において|により)$")
ACTION = re.compile(r"(?:下のボタン|ご自分の責任においてご利用|ポチッとお願い|コメントの投稿|reCAPTCHA).{0,32}", re.I)


def _invalid_edges(parts, text):
    bad = {(p.start,p.end) for p in parts if LIST_MARK.search(p.text) or ACTION.search(p.text)}
    for a,b in zip(parts,parts[1:]):
        gap = text[a.end:b.start]
        if len(body_recovery.base.LINE_END.findall(gap)) > 1:
            continue
        if ((a.text.endswith(("」","』","”")) and QUOTE_JOIN.match(b.text))
                or (TRAILING.search(a.text) and body_recovery.base.LINE_END.search(gap))):
            bad.update(((a.start,a.end),(b.start,b.end)))
    return bad


def evaluate_document(text, *, is_template=None, withheld_spans=frozenset()):
    """Grade names length35/length50/length80 refer to the count of raw source fragments.

    guarded permits a separate, explicitly reviewed supplement from longer documents.
    The length check counts all source fragments before any privacy or quality filtering.
    """
    parts = list(source_fragments(text))
    bad = withheld_spans | _invalid_edges(parts,text)
    parts, quality = body_recovery.evaluate_document(text,is_template=is_template,withheld_spans=bad)
    masks = {k:set(v) for k,v in quality.items()}
    masks["guarded"] = masks["final"]
    for limit in GRADES:
        masks[f"length{limit}"] = masks["guarded"] if len(parts) <= limit else set()
    return parts,masks


def validated_supplements(parts, guarded, receipts):
    """Recover only approved, digest-matched spans still eligible under the guarded policy.

    The caller supplies review receipts for this revision and source row. Every receipt
    must identify an actual source span with exact digest and accepted review verdict.
    """
    lookup = {(parts[i].start,parts[i].end):i for i in guarded}
    approved = set()
    for receipt in receipts:
        span = (receipt["start"],receipt["end"])
        if span not in lookup or receipt.get("verdict") != "usable":
            raise ValueError("Supplement is missing eligible original boundaries or a usable verdict")
        index = lookup[span]
        if text_digest(parts[index].text).hex() != receipt["digest"]:
            raise ValueError("Supplement source digest differs")
        approved.add(index)
    return approved
