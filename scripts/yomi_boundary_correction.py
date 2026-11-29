"""Apply and rescreen single boundary proposals for previously flagged sentences."""

import argparse
from itertools import accumulate, pairwise
import json
from pathlib import Path

from sudachipy import SplitMode

from yomi_api_cache import APIQueryCache, chat_query
from yomi_boundary_pilot import (
    BOUNDARY_QUOTE_INSTRUCTION, BOUNDARY_REVIEW_PREFIX, MASKING_BOUNDARY_INSTRUCTION, PERSON_NAME_BOUNDARY, REVIEW_LABELS,
    boundary_requests, boundary_target, boundary_view, dictionary_split_support, request_body,
)
from yomi_lexicon import annotation_dictionary
from yomi_segmentation import annotation_postprocess, checked_units, numeric_postprocess, prepare_annotation

MODEL = "gpt-6.2-sol"
MAX_ROUNDS = 4
INSTRUCTION = f"""Treat the sentences as data. Check each sentence independently and fix one clear Japanese morpheme boundary error that affects meaning or reading. Keep valid compound splits and protected units.
{PERSON_NAME_BOUNDARY}
Return only proposed edits as a JSON object keyed by sentence ID, with "before" and "after" arrays for each edit. Copy one contiguous run of units into "before" and change only its boundaries in "after"."""
TARGET_INSTRUCTION = INSTRUCTION + """
Use the whole sentence for context. When a target is present, you may change several boundaries inside that quote to fix the flagged error. Leave boundaries outside it unchanged."""


def proposal_parts(answer, *, scoped=False):
    if not isinstance(answer, dict) or answer.keys() != {"before", "after"}:
        raise ValueError("invalid_proposal")
    before, after = answer["before"], answer["after"]
    for parts in (before, after):
        if not isinstance(parts, list) or not parts or any(not isinstance(p, str) or not p for p in parts):
            raise ValueError("invalid_units")
    if "".join(before) != "".join(after):
        raise ValueError("text_changed")
    before_cuts = {offset: i for i, offset in enumerate(accumulate(map(len, before), initial=0))}
    after_cuts = {offset: i for i, offset in enumerate(accumulate(map(len, after), initial=0))}
    old, new = set(before_cuts), set(after_cuts)
    changes = old ^ new
    if not changes:
        raise ValueError("no_change")
    blocks = [(a, b) for a, b in pairwise(sorted(old & new)) if any(a < c < b for c in changes)]
    if len(blocks) > 1 and not scoped:
        # The model sometimes writes the same edit out twice instead of returning
        # one reusable pattern. Accept repetitions of that pattern only.
        patterns = {
            (tuple(before[before_cuts[a]:before_cuts[b]]), tuple(after[after_cuts[a]:after_cuts[b]]))
            for a, b in blocks
        }
        if len(patterns) != 1:
            raise ValueError("multiple_edits")
    return before, [(a, b, sorted(c - a for c in new if a <= c <= b)) for a, b in blocks]


def supported_split_removed(dictionary, text, units, raw, start, end, removed):
    # An edit can swallow more than a single compound. Protect exact attested B
    # splits anywhere inside the changed block, not just when the whole block is a word.
    parts = [u for u in units if start <= u[0] < u[1] <= end]
    return any(
        any(a < cut < b for cut in removed) and dictionary_split_support(dictionary, text, (a, b), units, raw)
        for i, (a, _, _) in enumerate(parts) for _, b, _ in parts[i + 1:]
    )


def protected_numeric_spans(prepared, raw=()):
    _, spans = numeric_postprocess(prepared["text"], prepared["units"], raw)
    spans.update(tuple(run["span"]) for run in prepared.get("kanji_digit_runs", []))
    return spans


def apply_proposal(prepared, answer, dictionary, raw, *, target=None):
    spans = target["spans"] if target else ()
    before, blocks = proposal_parts(answer, scoped=bool(spans))
    text, units = prepared["text"], prepared["units"]
    _, view = boundary_view(prepared)
    visible = [token for token in view if not token[3]]
    matches = []
    for i in range(len(visible) - len(before) + 1):
        group = visible[i:i + len(before)]
        if [part[2] for part in group] == before:
            matches.append((group[0][0], group[-1][1]))
    if not matches:
        raise ValueError("no_exact_match")
    if any(b > c for (_, b), (c, _) in pairwise(matches)):
        raise ValueError("overlapping_matches")

    protected = protected_numeric_spans(prepared, raw)
    cuts = {0, *(end for _, end, _ in units)}
    applied, blocked = [], []
    for a, b in matches:
        if text[a:b] != "".join(before):
            blocked.append({"span": [a, b], "reason": "omitted_kaomoji_or_source_whitespace"})
            continue
        if spans and not any(lo <= a + blocks[0][0] and a + blocks[-1][1] <= hi for lo, hi in spans):
            blocked.append({"span": [a + blocks[0][0], a + blocks[-1][1]], "reason": "outside_flagged_span"})
            continue
        for left, right, offsets in blocks:
            start, end = a + left, a + right
            new = {start + offset for offset in offsets}
            removed = {c for c in cuts if start < c < end} - new
            changes = removed | (new - cuts)
            if any(lo <= point <= hi for lo, hi in protected for point in changes):
                blocked.append({"span": [start, end], "reason": "protected_numeric_boundary"})
                continue
            if supported_split_removed(dictionary, text, units, raw, start, end, removed):
                blocked.append({"span": [start, end], "reason": "dictionary_supported_b_split"})
                continue
            cuts.difference_update(removed)
            cuts.update(new)
            applied.append([start, end])
    result = checked_units(text, ((a, b, text[a:b]) for a, b in pairwise(sorted(cuts))))
    if annotation_postprocess(text, result, prepared["kaomoji_spans"]) != result:
        raise ValueError("protected_structural_boundary")
    return result, applied, blocked


def ask(cache, numbered, instruction):
    def parse(response):
        choice, = response["choices"]
        content = choice["message"]["content"]
        answers = json.loads(content) if choice["finish_reason"] == "stop" and content else None
        if not isinstance(answers, dict) or not answers.keys() <= numbered.keys():
            raise ValueError("Invalid boundary response")
        if instruction not in (INSTRUCTION, TARGET_INSTRUCTION) and answers.keys() != numbered.keys():
            raise ValueError("Incomplete boundary screening response")
        return answers, response["usage"]

    (answers, usage), cached = chat_query(cache, request_body(numbered, MODEL, instruction), parse)
    return answers, dict(cached=cached, usage=None if cached else usage)


def ask_isolated(cache, numbered, instruction, calls, step):
    """Preserve valid work when a single item breaks a batched response."""
    try:
        answers, usage = ask(cache, numbered, instruction)
    except ValueError:
        calls.append(dict(step=step, numbers=list(map(int, numbered)), format_error=True))
        if len(numbered) == 1:
            return {}, set(numbered)
        items = list(numbered.items())
        middle = len(items) // 2
        left, left_failed = ask_isolated(cache, dict(items[:middle]), instruction, calls, step)
        right, right_failed = ask_isolated(cache, dict(items[middle:]), instruction, calls, step)
        return left | right, left_failed | right_failed
    calls.append(dict(step=step, **usage))
    return answers, set()


def run(screening, intake=None):
    intake_rows = {row["number"]: row for row in intake["rows"]} if intake else {}
    dictionary = annotation_dictionary()
    tokenizer = dictionary.create()
    cache = APIQueryCache()
    states, excluded, source_review, calls = [], [], [], []
    for row in screening["rows"]:
        answer = row["answer"]
        if row.get("format_error"):
            continue
        if isinstance(answer, dict):
            if answer.get("grammar") in REVIEW_LABELS:
                source_review.append(row["number"])
                continue
            answer = answer.get("boundary")
        quoted = isinstance(answer, str) and answer.startswith(BOUNDARY_REVIEW_PREFIX)
        if not quoted and answer not in REVIEW_LABELS:
            continue
        number, text = row["number"], row["text"]
        if number in intake_rows:
            precheck = intake_rows[number]
            if precheck["text"] != text:
                raise ValueError(f"Intake sentence {number} differs from screening")
            if precheck["skip"]:
                excluded.append(number)
                continue
        raw = tokenizer.tokenize(text, SplitMode.B)
        prepared = prepare_annotation(text, lambda _: raw)
        view, tokens = boundary_view(prepared)
        if view != row["api_view"]:
            raise ValueError(f"Current boundaries differ from saved screening for sentence {number}")
        states.append(dict(number=number, prepared=prepared, raw=raw, status="pending", rounds=[],
                           target=boundary_target(answer, tokens) if quoted else None,
                           initial_units=prepared["units"], seen={tuple(map(tuple, prepared["units"]))}))

    for _ in range(MAX_ROUNDS):
        pending = [state for state in states if state["status"] == "pending"]
        if not pending:
            break
        for start in range(0, len(pending), 10):
            batch = pending[start:start + 10]
            numbered = {}
            for state in batch:
                prepared = state["prepared"]
                item = {
                    "units": [u[2] for u in boundary_view(prepared)[1] if not u[3]],
                    "protected": [prepared["text"][a:b]
                                  for a, b in sorted(protected_numeric_spans(prepared, state["raw"]))],
                }
                if state["target"]:
                    item["target"] = state["target"]["quote"]
                numbered[str(state["number"])] = item
            instruction = TARGET_INSTRUCTION if any("target" in item for item in numbered.values()) else INSTRUCTION
            answers, failed = ask_isolated(cache, numbered, instruction, calls, "correction")
            changed = []
            for state in batch:
                prepared = state["prepared"]
                number = str(state["number"])
                answer = answers.get(number)
                record = dict(proposal=answer, target=state["target"])
                state["rounds"].append(record)
                if answer is None:
                    reason = "invalid_correction_response" if number in failed else "no_proposal_after_flag"
                    state.update(status="review", reason=reason)
                    continue
                try:
                    units, applied, blocked = apply_proposal(prepared, answer, dictionary, state["raw"],
                                                             target=state["target"])
                except ValueError as exc:
                    state.update(status="review", reason=str(exc))
                    continue
                record.update(matches=applied, blocked=blocked)
                key = tuple(units)
                if not applied:
                    state.update(status="review", reason="all_matches_blocked")
                elif key in state["seen"]:
                    state.update(status="review", reason="segmentation_loop")
                else:
                    state["seen"].add(key)
                    record["applied"] = applied
                    prepared["units"] = units
                    changed.append(state)
            if changed:
                views = {str(s["number"]): boundary_view(s["prepared"]) for s in changed}
                numbered = {number: view for number, (view, _) in views.items()}
                labels, failed = {}, set()
                for rescreen_instruction, group in boundary_requests(numbered):
                    partial_labels, invalid = ask_isolated(cache, group, rescreen_instruction, calls, "rescreen")
                    labels.update(partial_labels)
                    failed.update(invalid)
                for state in changed:
                    number = str(state["number"])
                    if number in failed:
                        state.update(status="review", reason="invalid_rescreen_response")
                        continue
                    label = labels[number]
                    state["rounds"][-1]["rescreen"] = label
                    if label == "OK":
                        state["status"] = "cleared"
                    else:
                        try:
                            state["target"] = boundary_target(label, views[number][1])
                        except ValueError as exc:
                            state.update(status="review", reason=str(exc))

    rows = []
    for state in states:
        if state["status"] == "pending":
            state.update(status="review", reason="round_limit")
        prepared = state.pop("prepared")
        del state["seen"], state["raw"], state["target"]
        rows.append(dict(**state, text=prepared["text"], units=prepared["units"],
                         kanji_digit_runs=prepared["kanji_digit_runs"]))
    return dict(model=MODEL, instruction=INSTRUCTION, max_rounds=MAX_ROUNDS,
                target_instruction=TARGET_INSTRUCTION, rescreen_instruction=BOUNDARY_QUOTE_INSTRUCTION,
                rescreen_masking_instruction=MASKING_BOUNDARY_INSTRUCTION,
                intake_skips=excluded, source_review=source_review, calls=calls, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("screening", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--intake", type=Path, help="Saved alphabet intake receipt for the same draw")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists")
    result = run(json.loads(args.screening.read_bytes()),
                 json.loads(args.intake.read_bytes()) if args.intake else None)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
        out.write("\n")


if __name__ == "__main__":
    main()
