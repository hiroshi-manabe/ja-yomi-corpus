"""Replay the missing occurrences for three registered cues on the fixed 33-group matched frame."""
import argparse
from itertools import groupby
import json
from pathlib import Path

import compare_precision_coverage as matched
from collect_precision_nospin import disable_spinning
import precision_policy
import selection_manifest as manifest
import source_snapshot as source

REFERENCE = Path(__file__).resolve().parents[1] / "docs/matched-precision-first33.json"
REFERENCE_DIGEST = "292160b6d857566f46a2b833cb0c4371dd098cd768cdd7097692dba69443084e"
PROBES = ("technical", "public_affairs", "fiction")
PATTERNS = {key: matched.MATCHED_FORM_PROBES["topic_cue/" + key] for key in PROBES}
ARMS = ("polished", "precision", "lost", "restored_without_fluency", "still_lost_without_fluency",
        "counterfactual_precision")
UNION = "any_of_three"


class NeverFlag:
    def flags(self, _text):
        return False


class Support:
    def __init__(self):
        self.occurrences = 0
        self.documents = 0
        self.sites = set()

    def add(self, count, site):
        if count:
            self.occurrences += count
            self.documents += 1
            if site:
                self.sites.add(site)

    def report(self):
        return {"occurrences": self.occurrences, "documents": self.documents, "coarse_sites": len(self.sites)}


class Attribution:
    def __init__(self, actual, alternative):
        self.actual = actual
        self.alternative = alternative
        self.support = {name: {arm: Support() for arm in ARMS} for name in (*PROBES, UNION)}
        self.held = self.input_docs = self.input_spans = self.kept_docs = self.kept_spans = 0
        self.replayed_docs = self.replayed_spans = 0

    def observe(self, record, entries, saved):
        text = record["text"]
        if self.actual.privacy_hold(text):
            if saved:
                raise ValueError("A held page contributed an occurrence to precision selection")
            self.held += 1
            return
        self.input_docs += 1
        self.input_spans += len(entries)
        self.kept_docs += bool(saved)
        self.kept_spans += len(saved)
        marked = {name: set() for name in PROBES}
        try:
            for entry in entries:
                surface = entry.recover(text)
                for name, pattern in PATTERNS.items():
                    if pattern.search(surface):
                        marked[name].add(entry)
        except ValueError:
            raise ValueError("A source occurrence differs from the pinned surface") from None
        marked[UNION] = set().union(*marked.values())
        if not marked[UNION]:
            return
        kept = set(saved)
        missing = marked[UNION] - kept
        counterfactual = kept
        if missing:
            try:
                replay = self.actual.choose(record, entries)
                without = self.alternative.choose(record, entries)
            except Exception as error:
                raise ValueError(f"Policy replay failed ({type(error).__name__})") from None
            if replay != saved:
                raise ValueError("Production decisions differ from the ordered stored complete page")
            counterfactual = set(without)
            if (without != [e for e in entries if e in counterfactual] or
                    not kept <= counterfactual <= set(entries)):
                raise ValueError("Disabling fluency did not return an ordered superset of production")
            self.replayed_docs += 1
            self.replayed_spans += len(entries)

        site = matched.site_hash(record["url"])
        for name, tagged in marked.items():
            lost = tagged - kept
            counts = {"polished": len(tagged), "precision": len(tagged & kept), "lost": len(lost),
                      "restored_without_fluency": len(lost & counterfactual),
                      "still_lost_without_fluency": len(lost - counterfactual),
                      "counterfactual_precision": len(tagged & counterfactual)}
            for arm, count in counts.items():
                self.support[name][arm].add(count, site)


def assess(state):
    reference = json.loads(REFERENCE.read_bytes())
    if (precision_policy.fingerprint(reference) != REFERENCE_DIGEST or reference["seed"] != matched.SEED
            or reference["source_revision"] != source.REVISION or reference["shards"] != list(range(33))):
        raise ValueError("The published matched frame or its source version changed")
    before = state / "candidate-04-polished/candidates"
    after = state / "candidate-05-precision/candidates"
    old, prior = matched.policy(before)
    settings, policy = matched.policy(after)
    if ((prior, policy) != (reference["before_policy"], reference["after_policy"])
            or settings["base_policy"] != prior or old["frame_recipe"] != settings["frame_recipe"]):
        raise ValueError("Unexpected production policies")
    model = state / "models/rinna-gpt2-xsmall-int8"
    chooser = precision_policy.load(settings, model)
    disable_spinning(chooser.fluency_screen.model, model)
    audit = Attribution(chooser, precision_policy.PrecisionPolicy(NeverFlag()))
    input_rows = 0
    for number in reference["shards"]:
        shard = source.shards()[number]
        group = matched.group_number(shard, settings)
        with (manifest.ShardManifest(before, shard, prior, readonly=True) as upstream,
              manifest.ShardManifest(after, shard, policy, readonly=True) as downstream):
            old_group, original = matched.block(upstream, group)
            new_group, kept = matched.block(downstream, group)
        if old_group != new_group or not set(kept) <= set(original):
            raise ValueError("Stored stages disagree about source membership")
        originals = {row: list(items) for row, items in groupby(original, key=lambda e: e.row)}
        kept_by_row = {row: list(items) for row, items in groupby(kept, key=lambda e: e.row)}
        with matched.ProjectedShardReader(shard) as reader:
            if reader.groups[group] != old_group:
                raise ValueError("Source row-group geometry changed")
            visited = 0
            for row, record in reader.rows(group, columns=("text", "url")):
                if row != old_group.first_row + visited:
                    raise ValueError("Missing or unordered source row")
                visited += 1
                entries = originals.pop(row, [])
                if entries:
                    audit.observe(record, entries, kept_by_row.pop(row, []))
            if visited != old_group.rows or originals or kept_by_row:
                raise ValueError("Source replay omitted part of a study group")
            input_rows += visited
    if ((input_rows, audit.held) != (reference["source_rows"], reference["held_pages_excluded_from_all_arms"])
            or {"documents": audit.input_docs, "sentences": audit.input_spans} != reference["before"]
            or {"documents": audit.kept_docs, "sentences": audit.kept_spans} != reference["after_and_each_control"]):
        raise ValueError("Matched-study denominators differ")
    results = {name: {arm: support.report() for arm, support in counters.items()}
               for name, counters in audit.support.items()}
    for name in PROBES:
        limits = reference["markers"]["probe/topic_cue/" + name]
        for arm, old_arm in (("polished", "before"), ("precision", "after")):
            found = results[name][arm]
            if [found["occurrences"], found["coarse_sites"]] != limits[old_arm]:
                raise ValueError("A registered probe or its stage/site support differs from the matched study")
    return {"source_revision": source.REVISION, "matched_study_sha256": REFERENCE_DIGEST,
            "before_policy": prior, "after_policy": policy, "group_seed": matched.SEED, "groups": len(reference["shards"]),
            "source_rows": input_rows, "held_pages_excluded_from_all_arms": audit.held,
            "polished_public_occurrences": audit.input_spans, "precision_public_occurrences": audit.kept_spans,
            "production_decisions_replayed": {"documents": audit.replayed_docs, "all_polished_occurrences_on_those_pages": audit.replayed_spans},
            "support": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = assess(args.state)
    except Exception as error:
        # Exceptions from third-party transport and model code can contain raw URLs or source offsets.
        raise SystemExit(f"Matched precision counterfactual failed ({type(error).__name__})") from None
    manifest._publish(args.output, json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2).encode() + b"\n")
