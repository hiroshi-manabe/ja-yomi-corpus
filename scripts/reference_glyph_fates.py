"""Trace the original 摑/鉉 hits from the published 175-group frame, without exporting source rows."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


BASELINE = "677b8ae689c290f1a8e26a4498460c7560ce686cdd9027188903919b4743658d"
GUARDED = "5d67c860405d6630a9f5aa07cf94f5239a65ff80"
PRECISION = "47ee5f1a3ff2472ebc263a39a9d8b5b95a5d21e1"
HIT = re.compile("[摑鉉]")
OKURIGANA = re.compile("摑(?:ま|み|む|め|も|ん)")
VESSEL = ("鉄瓶の鉉", "鉄瓶用の鉉", "土瓶の鉉", "鍋の鉉", "鉉（つる）", "鉉(つる)")
FATES = ("all_fragments_privacy_masked", "local_privacy_masked", "outside_any_fragment",
         "fragment_ineligible", "eligible_omitted_by_cap", "selected")


def form(text, hit):
    i = hit.start()
    if hit[0] == "摑":
        return "specified_okurigana" if OKURIGANA.match(text, i) else "other"
    if i and text[i-1:i+1] in ("武鉉", "世鉉"):
        return "one_of_two_reference_given_name_spellings"
    if any(text.startswith(s, i-s.index("鉉")) for s in VESSEL if i >= s.index("鉉")):
        return "specified_vessel_expression"
    return "other"


def classify(index, fragment_count, hidden, eligible, capped):
    if index is None:
        return "outside_any_fragment"
    if index in hidden:
        return "all_fragments_privacy_masked" if len(hidden) == fragment_count else "local_privacy_masked"
    if index not in eligible:
        return "fragment_ineligible"
    return "selected" if eligible[index] in capped else "eligible_omitted_by_cap"


def replacement(text, parts, eligible, evaluate):
    alternative = text.replace("摑", "掴")
    if len(text) != len(alternative) or text.count("摑") != 1:
        raise ValueError("This fixed comparison requires exactly one one-code-point change per page")
    before = set(eligible.values())
    changed_parts, changed_masks = evaluate(alternative)
    after = {(changed_parts[i].start, changed_parts[i].end) for i in changed_masks["guarded"]}
    original_geometry = [(p.start, p.end) for p in parts]
    changed_geometry = [(p.start, p.end) for p in changed_parts]
    position = text.index("摑")
    enclosing = next((s for s in original_geometry if s[0] <= position < s[1]), None)
    if enclosing is None:
        raise ValueError("A target lacks an original fragment for paired comparison")
    status = ("eligible" if enclosing in before else "ineligible",
              "eligible" if enclosing in after else "ineligible")
    return {"changed_pages": 1, "unchanged_all_fragment_boundaries": original_geometry == changed_geometry,
            "unchanged_entire_precap_eligibility": before == after,
            "changed_targets_in_any_eligible_fragment": any(a <= position < b for a,b in after),
            "original_span_" + "_to_".join(status): 1}


def guarded_replay(rules, directory):
    # Run this mode in its own interpreter, before importing any selection modules.
    sys.path.insert(0, str(rules))
    import body_length
    import collect_selection
    import privacy_context
    settings = json.loads((directory / "policy.json").read_bytes())
    cap = settings["document_cap"]
    recipe = collect_selection._selection_recipe(directory, settings["frame_identity"], "guarded",
                                                "none", None, settings["frame_recipe"], cap["limit"], cap["seed"])
    if recipe != settings:
        raise ValueError("Guarded rule files, runtime or cap differ from the stored policy")
    results, paired = [], Counter()
    for row, text, before in json.load(sys.stdin):
        parts, masks = body_length.evaluate_document(text)
        hidden = privacy_context.withheld_fragment_indices(text, parts)
        eligible = {i: (parts[i].start, parts[i].end) for i in sorted(masks["guarded"])}
        if hidden.intersection(eligible):
            raise ValueError("Archived guarded policy emitted a withheld fragment")
        capped = collect_selection._cap_spans(row, list(eligible.values()), cap["limit"], cap["seed"])
        if [list(span) for span in capped] != before:
            raise ValueError("Saved and independently replayed Q2 page selections differ")
        if "摑" in text:
            paired.update(replacement(text, parts, eligible, body_length.evaluate_document))
        local = []
        for hit in HIT.finditer(text):
            index = next((i for i,p in enumerate(parts) if p.start <= hit.start() < p.end), None)
            fate = classify(index, len(parts), hidden, eligible, capped)
            local.append([hit[0], fate, form(text, hit)])
        results.append(local)
    selected_shapes = Counter(shape for page in results for _, fate, shape in page if fate == "selected")
    print(json.dumps({"pages": results, "selected_shapes": selected_shapes, "replacement": paired}))


def match_mask(texts):
    import pyarrow.compute as pc
    return pc.or_(pc.match_substring(texts, "摑"), pc.match_substring(texts, "鉉"))


def measure_group(shard, settings, stages, prefix):
    import reference_glyph_stages as baseline
    import selection_manifest as manifest
    number = baseline.group_number(shard, settings)
    saved, bindings = {}, []
    selected_group = None
    for name, directory, policy in stages:
        if name == "precision" and shard.number >= prefix:
            break
        with manifest.ShardManifest(directory, shard, policy, readonly=True) as db:
            group, entries = baseline.block(db, number)
        if selected_group is not None and selected_group != group:
            raise ValueError("Saved stages differ on source geometry")
        selected_group = group
        if saved and not set(entries) <= set(previous):
            raise ValueError("Saved decisions are not a subset at their original coordinates")
        previous = entries
        raw, count = manifest._encode(group, entries)
        bindings.append([name, count, hashlib.sha256(raw).hexdigest()])
        by_row = defaultdict(list)
        for entry in entries:
            by_row[entry.row].append(entry)
        saved[name] = by_row
    matches = []
    with baseline.ProjectedShardReader(shard) as reader:
        if reader.groups[number] != selected_group:
            raise ValueError("Original row group differs from the saved decisions")
        visited = 0
        for row, record in reader.rows(number, columns=("text",), text_mask=match_mask):
            if row != selected_group.first_row + visited:
                raise ValueError("Unexpected source order")
            visited += 1
            if not record:
                continue
            selections = {}
            for name in ("guarded", "polished"):
                entries = saved[name].get(row, ())
                for e in entries:
                    try:
                        e.recover(record["text"])
                    except ValueError:
                        raise ValueError("Original span or digest mismatch on a matching page") from None
                selections[name] = entries
            matches.append((row, record, selections))
        if visited != selected_group.rows:
            raise ValueError("Incomplete source group")
    return [shard.number, number, visited, bindings], matches


def archive(state, directory, revision):
    live = directory.parent / revision / "scripts"
    return live if live.is_dir() else state / "code" / revision[:7] / "scripts"


def assess(state, workers):
    import audit_final_selection as audit
    import reference_glyph_stages as baseline
    import source_snapshot as source
    if not 1 <= workers <= 4:
        raise ValueError("Choose one to four bounded readers")
    published = json.loads((baseline.DOCS / "reference-glyph-stages.json").read_bytes())
    if baseline.digest(published) != BASELINE or published["source"] != source.REVISION:
        raise ValueError("Different baseline")
    settings, stages = baseline.load_stages(state)
    if {name: policy for name, _, policy in stages} != published["policies"]:
        raise ValueError("Different production policy")
    results, bindings = [], []
    prefix = published["precision_prefix_shards"]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for binding, matches in pool.map(lambda s: measure_group(s, settings, stages, prefix), source.shards()):
            bindings.append(binding)
            results.extend(matches)
    if baseline.digest(bindings) != published["ordered_groups_and_decisions_sha256"]:
        raise ValueError("Different 175 source groups or stored decisions")
    if sum(binding[2] for binding in bindings) != published["full_matched_frame"]["original_pages"]["documents"]:
        raise ValueError("Different source-document denominator")
    counts = defaultdict(Counter)
    hit_pages = defaultdict(Counter)
    forms = defaultdict(Counter)
    payload = [[row, rec["text"], [(e.start,e.end) for e in kept["guarded"]]] for row,rec,kept in results]
    base = stages[0][1]
    run = subprocess.run([sys.executable, "-B", __file__, "--guarded", str(archive(state,base,GUARDED)), str(base)],
                         input=json.dumps(payload).encode(), capture_output=True, check=True)
    by_glyph, polished_hits, records, polished_entries = Counter(), Counter(), {}, {}
    polished_shapes = Counter()
    guarded = json.loads(run.stdout)
    for occurrence_info, (row, rec, kept) in zip(guarded["pages"], results, strict=True):
        local = defaultdict(set)
        for glyph, fate, shape in occurrence_info:
            counts[glyph][fate] += 1
            forms[glyph][shape] += 1
            local[glyph].add(fate)
        for glyph, fates in local.items():
            by_glyph[glyph] += 1
            hit_pages[glyph].update(fates)
        for e in kept["polished"]:
            hits = list(HIT.finditer(rec["text"], e.start, e.end))
            if hits:
                polished_hits.update(hit[0] for hit in hits)
                polished_shapes.update(form(rec["text"], hit) for hit in hits)
                records[row], polished_entries[row] = rec, kept["polished"]
    expected = published["full_matched_frame"]
    for glyph in ("摑","鉉"):
        raw = expected["original_pages"]["forms"][glyph]
        if (sum(counts[glyph].values()) != raw["occurrences"] or by_glyph[glyph] != raw["matching_documents"]
                or counts[glyph]["selected"] != expected["guarded"]["forms"][glyph]["occurrences"]
                or polished_hits[glyph] != expected["polished"]["forms"][glyph]["occurrences"]):
            raise ValueError("The target glyph census differs from the published comparison")
    if len(records) != 1 or set(polished_hits) != {"鉉"}:
        raise ValueError("Different precision-replay scope")
    same_shape = polished_shapes == guarded["selected_shapes"]
    if not same_shape or sum(polished_shapes.values()) != 1:
        raise ValueError("Different original glyph or lexical shape survived in the two stages")
    precision_dir = stages[-1][1]
    result = audit.precision_replay(precision_dir, archive(state,precision_dir,PRECISION),
                                    state/"models/rinna-gpt2-xsmall-int8", None, records, polished_entries)
    survivors = Counter()
    for row, (_, spans) in result.items():
        for a,b in spans:
            survivors.update(HIT.findall(records[row]["text"][a:b]))
    return {"baseline_sha256": BASELINE, "source": source.REVISION, "group_seed": baseline.SEED,
            "sole_polished_glyph_surface_shape": next(iter(polished_shapes)),
            "counterfactual_replace_only_摑_with_掴_before_q2_cap": guarded["replacement"],
            "ordered_groups_and_decisions_sha256": baseline.digest(bindings), "groups": len(bindings),
            "source_documents": sum(b[2] for b in bindings), "distinct_matching_documents": len(results),
            "policies": published["policies"],
            "notes": ["Privacy labels describe masked fragments under archived Q2, without adjudicating a disclosure.",
                      "Page counts in different fates can overlap. Raw occurrences have one fate each.",
                      "Shape labels count only specified surface strings and do not infer readings.",
                      "Precision is a direct policy replay on all Q4 spans of the sole glyph-positive Q4 page."],
            "explicit_surface_patterns": {"specified_okurigana": OKURIGANA.pattern,
                        "one_of_two_reference_given_name_spellings": ["武鉉","世鉉"],
                        "specified_vessel_expression": list(VESSEL)},
            "glyphs": {g: {"raw_occurrences": sum(counts[g].values()), "raw_pages": by_glyph[g],
                           "q2_occurrence_fates": {f:counts[g][f] for f in FATES},
                           "q2_page_fates": {f:hit_pages[g][f] for f in FATES},
                           "surface_shape_occurrences": dict(forms[g]), "saved_q4_occurrences": polished_hits[g],
                           "replayed_q5_occurrences": survivors[g]} for g in ("摑","鉉")}}


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--guarded":
        guarded_replay(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("state", type=Path)
        parser.add_argument("--workers", type=int, default=2)
        parser.add_argument("--output", type=Path, required=True)
        args = parser.parse_args()
        result = assess(args.state, args.workers)
        from selection_manifest import _publish
        _publish(args.output, json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True).encode()+b"\n")
