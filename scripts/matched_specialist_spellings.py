"""Retrospective spelling counts on the 33 source groups used in the precision loss study.

Run `python -B scripts/matched_specialist_spellings.py "$state"` with the private selection
environment. The output distinguishes literal matches anywhere on an original page from
matches in actual selected centers. Controls have the same per-group volumes as precision.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import bccwj_exploratory_spellings
import compare_precision_coverage as matched
import explain_matched_precision_losses as original
import precision_policy
from coverage_final import FORM_PROBES

TERMS = bccwj_exploratory_spellings.FORMS
PROBES = {term: FORM_PROBES["follow_up_spelling/" + term] for term in TERMS}


@dataclass
class WitnessPage(matched.Page):
    ids: list[bytes]


class Support(matched.Counts):
    """Record document support for the ten new forms and commit to exact sampled members."""

    def __init__(self):
        super().__init__()
        self.term_documents = Counter()
        self.members = hashlib.sha256()

    def add(self, page, indices):
        super().add(page, indices)
        seen = set()
        for i in indices:
            self.members.update(page.ids[i])
            seen.update(PROBES.keys() & page.markers[i])
        self.term_documents.update(seen)

    def support(self, key):
        count, sites = super().support(key)
        return [count, self.term_documents[key], sites] if key in PROBES else [count, sites]


def group_pages(reader, geometry, originals, survivors, privacy, raw):
    by_row = defaultdict(list)
    for entry in originals:
        by_row[entry.row].append(entry)
    pages = []
    held = visited = 0
    for row, record in reader.rows(geometry.number, columns=("text", "url")):
        if row != geometry.first_row + visited:
            raise ValueError("Original source is incomplete or unordered")
        visited += 1
        text = record["text"]
        raw.update(term for term, pattern in PROBES.items() if pattern.search(text))
        entries = by_row.pop(row, ())
        if not entries:
            continue
        kept = [i for i, entry in enumerate(entries) if entry in survivors]
        if privacy.privacy_hold(text):
            if kept:
                raise ValueError("A privacy-held source contributed to the precision stage")
            held += 1
            continue
        markers = []
        for entry in entries:
            try:
                surface = entry.recover(text)
            except ValueError:
                raise ValueError("A selected span differs from the pinned source") from None
            labels = matched.REFERENCE.intersection(matched.forms(surface))
            labels.update(
                "probe/" + k for k, rx in matched.MATCHED_FORM_PROBES.items() if rx.search(surface)
            )
            labels.update(term for term, rx in PROBES.items() if rx.search(surface))
            markers.append(labels)
        ids = [hashlib.sha256(e.sentence_id.encode("ascii")).digest() for e in entries]
        pages.append(WitnessPage(matched.site_hash(record["url"]), markers, kept, ids))
    if by_row or visited != geometry.rows:
        raise ValueError("Source geometry differs from the saved selection")
    return pages, held


def assess(state):
    published = json.loads(original.REFERENCE.read_bytes())
    fingerprint = precision_policy.fingerprint
    if (
        fingerprint(published) != original.REFERENCE_DIGEST
        or published["seed"] != matched.SEED
        or published["shards"] != list(range(33))
        or published["control_draws"] != matched.CONTROLS
    ):
        raise ValueError("Expected the original first-33 study")
    q4, q5 = (state / n / "candidates" for n in ("candidate-04-polished", "candidate-05-precision"))
    old, parent = matched.policy(q4)
    settings, child = matched.policy(q5)
    if (
        (parent, child) != (published["before_policy"], published["after_policy"])
        or settings["base_policy"] != parent
        or old["frame_recipe"] != settings["frame_recipe"]
        or settings["rules_sha256"] != precision_policy.rule_hashes()
    ):
        raise ValueError("Production settings differ from the matched study")
    privacy = precision_policy.PrecisionPolicy(None)
    raw = Counter()
    before, after = Support(), Support()
    controls = [Support() for _ in range(matched.CONTROLS)]
    original_controls = [Support() for _ in controls]
    held = rows = 0
    groups = []
    catalog = matched.source.shards()
    for n in published["shards"]:
        sh = catalog[n]
        g = matched.group_number(sh, settings)
        with (
            matched.manifest.ShardManifest(q4, sh, parent, readonly=True) as left,
            matched.manifest.ShardManifest(q5, sh, child, readonly=True) as right,
            matched.ProjectedShardReader(sh) as reader,
        ):
            geo, candidates = matched.block(left, g)
            other, keep = matched.block(right, g)
            if geo != other or geo != reader.groups[g] or not set(keep) <= set(candidates):
                raise ValueError("Production and original source geometry or membership differ")
            group, count = group_pages(reader, geo, candidates, set(keep), privacy, raw)
        groups.append([n, g, geo.first_row, geo.rows])
        held += count
        rows += geo.rows
        matched.observe(group, before, after, controls, n, g)
        for page in group:
            for labels in page.markers:
                labels.difference_update(PROBES)
        matched.observe(group, matched.Counts(), matched.Counts(), original_controls, n, g)
    compare = matched.marker_comparison
    historical = {key: compare(key, before, after, controls) for key in matched.MARKERS}
    if (
        historical != published["markers"]
        or rows != published["source_rows"]
        or held != published["held_pages_excluded_from_all_arms"]
        or {"documents": before.documents, "sentences": before.sentences} != published["before"]
        or any(
            {"documents": arm.documents, "sentences": arm.sentences} != published["after_and_each_control"]
            for arm in [after, *controls]
        )
        or any(
            a.members.digest() != b.members.digest()
            for a, b in zip(controls, original_controls, strict=True)
        )
    ):
        raise ValueError("The original study totals, markers or equal-volume control identities differ")
    terms = {}
    for term in TERMS:
        columns = list(zip(*(arm.support(term) for arm in controls), strict=True))
        terms[term] = {
            "raw_documents": raw[term],
            "polished": before.support(term),
            "precision": after.support(term),
            "control_min": [min(c) for c in columns],
            "control_median": [median(c) for c in columns],
            "control_max": [max(c) for c in columns],
        }
    return {
        "source_revision": matched.source.REVISION,
        "matched_study_sha256": original.REFERENCE_DIGEST,
        "polished_policy": parent,
        "precision_policy": child,
        "group_seed": matched.SEED,
        "groups": len(groups),
        "group_geometry_sha256": fingerprint(groups),
        "source_rows": rows,
        "held_pages_excluded_from_selected_arms": held,
        "polished": published["before"],
        "precision_and_each_control": published["after_and_each_control"],
        "control_draws": len(controls),
        "ordered_control_members_sha256": fingerprint([v.members.hexdigest() for v in controls]),
        "original_markers_reproduced": len(historical),
        "columns": ["selected_centers_containing_spelling", "source_documents", "distinct_coarse_sites"],
        "scope": "retrospective_same_33_discovery_groups_before_assembly",
        "spellings": terms,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    args = parser.parse_args()
    print(json.dumps(assess(args.state), ensure_ascii=False, sort_keys=True, indent=2))
