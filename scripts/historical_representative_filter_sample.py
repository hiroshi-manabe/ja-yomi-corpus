"""Historical (privacy-screened) blind, bounded review of the native sentence filter across the pinned Japanese source."""

import argparse
import hashlib
import json
import os
import random
from collections import Counter, defaultdict
from pathlib import Path

import assemble_selection as assembly
import audit_final_selection as audit
import blind_selection_review as blind
import collect_selection
import compare_precision_coverage as matched
import filter_sample_display as display
import line_wrap_mask as boundary
import precision_policy
import review_matched_precision_losses as repeat
import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse
from projected_parquet import ProjectedShardReader

SEED = 20261120231
ARMS = {"retained": 32, "passage_quality": 8, "downstream_quality": 8, "capacity": 8}
STRATA, PAGES = 12, 64
DOCS = Path(__file__).resolve().parents[1] / "docs"
UPSTREAM = (
    (
        "candidate-02",
        "5d67c860405d6630a9f5aa07cf94f5239a65ff80",
        "0ba57edd3cd41e23d5c22c6afd62268532e8c952ed8ded0c1aa961cca3343d81",
    ),
    (
        "candidate-04-polished",
        "f0b91db7e8832c5c2d74347a79a24a98a99ef6b2",
        "0d611c12eb4a380c646fee01ee07a08bcd7b572a8ebda8324e206e27d518195d",
    ),
    (
        "candidate-05-precision",
        "47ee5f1a3ff2472ebc263a39a9d8b5b95a5d21e1",
        "b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6",
    ),
)
OMISSION_SHA = "3efd9cb64be825171372023531c62a1b817fe768de1114af605a7f97295ba049"


def fp(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def stage_inputs(state):
    paths = []
    for name, rev, digest in UPSTREAM:
        directory = state / name / "candidates"
        settings, actual = audit.policy(directory)
        if actual != digest:
            raise ValueError("Unexpected archived upstream selection")
        paths.append((directory, state / name / rev / "scripts", settings, digest))
    return paths


def frame(state):
    stages = stage_inputs(state)
    base, _, settings, _ = stages[0]
    supplements = assembly.load_supplements([DOCS / (n + ".json") for n in repeat.SUPPLEMENTS])
    if fp(supplements) != repeat.SUPPLEMENT_DIGEST:
        raise ValueError("Previously reviewed sources changed")
    history = audit.final_review_history(
        base, settings, {"pre_cap_locality": True, "pre_cap_line_wrap": True}, supplements["entries"]
    )
    if fp(sorted(history)) != "dd65a39155e6bcfd72f89f193020ef424b696f6988a15af3ffd79ae895a25a6c":
        raise ValueError("Unexpected historical reservations")
    catalog = source.shards()
    blocks = []
    for stratum in range(STRATA):
        rng = random.Random(f"representative:{SEED}:{source.REVISION}:{stratum}")
        # Some tiny terminal shards have no unreviewed group. Advance within the
        # original stratum, before any lookup of text or selection outcomes.
        first, last = stratum * len(catalog) // STRATA, (stratum + 1) * len(catalog) // STRATA
        initial = rng.randrange(first, last)
        for number in (*range(initial, last), *range(first, initial)):
            sh = catalog[number]
            known = {
                audit.frame_group(sh, settings, **kind)[0]
                for kind in ({}, {"prospective": True}, {"final": True})
            }
            known.update((audit.register_group(sh)[0], matched.group_number(sh, settings)))
            known.update(collect_selection.frame_groups(sh, 2026111917, 1000000))
            candidates = manifest.expected_frame(settings, sh) - known
            if candidates:
                break
        else:
            raise ValueError("Stratum has no fresh group")
        group_id = rng.choice(sorted(candidates))
        with manifest.ShardManifest(base, sh, stages[0][3], readonly=True) as db:
            group, _ = audit.block(db, group_id)
        fresh = [r for r in range(group.first_row, group.first_row + group.rows) if r not in history]
        rows = set(rng.sample(fresh, PAGES))
        blocks.append((sh, group, rows))
    return stages, blocks


def document_candidates(state):
    stages, blocks = frame(state)
    inputs, metadata, status = {}, {}, Counter()
    stored = [defaultdict(list) for _ in stages]
    geometries = []
    for sh, group, rows in blocks:
        geometries.append([sh.number, group.number, fp(sorted(rows))])
        for j, (directory, _, _, policy) in enumerate(stages):
            if j == 2 and sh.number >= 96:
                continue
            with manifest.ShardManifest(directory, sh, policy, readonly=True) as db:
                geometry, entries = audit.block(db, group.number)
            if geometry != group:
                raise ValueError("Stored stage and geometry disagree")
            for e in entries:
                if e.row in rows:
                    stored[j][e.row].append(e)
        with ProjectedShardReader(sh) as reader:
            if reader.groups[group.number] != group:
                raise ValueError("Source and geometry disagree")
            seen = set()
            for row, rec in reader.rows(group.number, columns=("text", "url")):
                if row in rows:
                    seen.add(row)
                    inputs[row] = rec
                    metadata[row] = sh.number
            if seen != rows:
                raise ValueError("Source omitted part of the fixed frame")
    q2, _, q5 = stages
    eligibility = audit.base_eligible(q2[0], q2[1], inputs)
    projected = audit.precision_replay(
        q5[0], q5[1], state / "models/rinna-gpt2-xsmall-int8", None, inputs, stored[1]
    )
    signed = json.loads((DOCS / "reviewed-malformed-omissions.json").read_bytes())
    if fp(signed) != OMISSION_SHA:
        raise ValueError("Review evidence mismatch")
    exact = assembly._reviewed_targets(signed, q5[3])
    rules = tutoring_reuse.load_registry()
    group_by_digest = defaultdict(list)
    contexts, hosts, pools = {}, {}, {k: [] for k in ARMS}
    deferred = []
    source_screen = precision_policy.PrecisionPolicy(None)
    for row, rec in inputs.items():
        text = rec["text"]
        qualifying, base = eligibility[row]
        s2, s4, s5 = ([e for e in lookup[row]] for lookup in stored)
        for e in s2 + s4 + s5:
            e.recover(text)
        if {(e.start, e.end) for e in s2} != base or not set(s4) <= set(s2):
            raise ValueError("Guarded replay or polished subset differs")
        held, model = projected[row]
        if not model <= {(e.start, e.end) for e in s4}:
            raise ValueError("Precision replay is not a subset")
        if metadata[row] < 96:
            status["rows_with_saved_precision_comparison"] += 1
            if {(e.start, e.end) for e in s5} != model:
                raise ValueError("Precision replay differs from saved precision")
        parts, hidden = audit.evidence(rec)
        # Whole-page source checks additionally govern what this review may display.
        showable = not held and display.page_is_displayable(rec, hidden, source_screen)
        if showable:
            contexts[row] = parts, set()
            hosts[row] = display.source_host(rec["url"])
        else:
            status["pages_withheld_by_display_checks"] += 1
        local = tutoring_reuse.matched_spans(rec, rules)
        positions = {(p.start, p.end): i for i, p in enumerate(parts)}
        if not model <= positions.keys():
            raise ValueError("Precision accepted a span outside the source segmentation")
        for i, p in enumerate(parts):
            span = p.start, p.end
            e = manifest.Entry(row, p.start, p.end, manifest.text_digest(p.text))
            if (
                span in model
                and not boundary.flags(parts, hidden, i, text)
                and span not in local
                and (
                    e.digest not in exact
                    or hashlib.sha256(e.sentence_id.encode()).hexdigest() not in exact[e.digest]
                )
            ):
                group_by_digest[e.digest].append(assembly._coordinate(e))
                deferred.append((row, i, e))
                continue
            if span not in qualifying:
                arm = "passage_quality"
            elif span not in base:
                arm = "capacity"
            else:
                arm = "downstream_quality"
            if showable:
                pools[arm].append((row, i))
    capped = set()
    for same in group_by_digest.values():
        capped.update(assembly._select_contexts(same, set(), 3, assembly.SEED) if len(same) > 3 else same)
    for row, i, e in deferred:
        if row in contexts:
            pools["retained" if assembly._coordinate(e) in capped else "capacity"].append((row, i))
    # Apply the same display hygiene to all arms before drawing.
    for arm, pool in pools.items():
        safe = []
        for row, i in pool:
            fs, _ = contexts[row]
            if not display.window_is_displayable(fs, i):
                status["windows_withheld_by_display_checks"] += 1
            else:
                safe.append((row, i))
        pools[arm] = safe
    return (
        pools,
        contexts,
        hosts,
        metadata,
        {
            "source_revision": source.REVISION,
            "seed": SEED,
            "strata": STRATA,
            "pages_per_stratum": PAGES,
            "source_pages": len(inputs),
            "source_shards": [x[0] for x in geometries],
            "source_groups": [x[:2] for x in geometries],
            "geometry_sha256": fp(geometries),
            "stage_policies": [s[3] for s in stages],
            "omissions_sha256": OMISSION_SHA,
            "eligible_by_arm": {k: len(v) for k, v in pools.items()},
            "pre_cap_candidates": len(deferred),
            "corpus_cap_omissions_on_this_input": len(deferred) - len(capped),
            "screening": dict(status),
        },
    )


def prepare(state):
    pools, contexts, hosts, metadata, meta = document_candidates(state)
    chosen = {}
    for arm, n in ARMS.items():
        rng = random.Random(f"representative-draw:{SEED}:{arm}")
        by_sh = defaultdict(list)
        for pos in sorted(pools[arm]):
            by_sh[metadata[pos[0]]].append(pos)
        shards = sorted(by_sh)
        rng.shuffle(shards)
        for members in by_sh.values():
            rng.shuffle(members)
        slots = []
        while len(slots) < n and any(by_sh.values()):
            for j in shards:
                if by_sh[j] and len(slots) < n:
                    slots.append(by_sh[j].pop())
        chosen[arm] = slots
    meta["draws"] = {
        k: {
            "n": len(v),
            "distinct_pages": len({r for r, _ in v}),
            "shards": len({metadata[r] for r, _ in v}),
            "whole_draw_sha256": fp(v),
        }
        for k, v in chosen.items()
    }
    return (meta, chosen, contexts), hosts


def show(state, arm, first, last):
    for j, (row, i) in enumerate(state[1][arm][first:last], first + 1):
        left, center, right = display.brief(state[2][row][0], i)
        print(j, json.dumps([left, center, right], ensure_ascii=False), flush=True)


def outputs(state, hosts, labels):
    meta, chosen, contexts = state
    portable, local = [], []
    totals = defaultdict(Counter)
    withheld_rows = {
        r
        for arm, positions in chosen.items()
        for (r, _), code in zip(positions, labels[arm], strict=True)
        if code == "privacy"
    }
    order = blind.ordered_positions(chosen, SEED + 17)
    for arm, rank, (row, i) in order:
        verdict = labels[arm][rank]
        totals[arm][verdict] += 1
        if row in withheld_rows:
            continue
        parts = contexts[row][0]
        left, text, right = display.brief(parts, i)
        f = parts[i]
        e = manifest.Entry(row, f.start, f.end, manifest.text_digest(text))
        summary = {
            "example_id": f"S{len(local) + 1:02d}",
            "decision": "retained" if arm == "retained" else "rejected",
            "stage": arm,
            "quality": verdict,
            "sentence_id_sha256": hashlib.sha256(e.sentence_id.encode()).hexdigest(),
        }
        local.append({**summary, "previous": left, "text": text, "next": right, "source_host": hosts[row]})
        portable.append(summary)
    base = {
        **meta,
        "panels": {k: dict(totals[k]) for k in chosen},
        "safe_display_count": len(local),
        "suppressed_drawn_centers": len(order) - len(local),
    }
    base["examples_with_context_sha256"] = fp(local)
    return {**base, "examples": portable}, {**base, "examples": local}


def verify(state, hosts, public, private):
    metadata, chosen, contexts = state
    if any(public.get(key) != value for key, value in metadata.items()):
        raise ValueError("Source frame, original selection, or sample membership differs")
    if {key: value for key, value in public.items() if key != "examples"} != {
        key: value for key, value in private.items() if key != "examples"
    }:
        raise ValueError("Private and portable sample metadata differ")
    if fp(private["examples"]) != public["examples_with_context_sha256"]:
        raise ValueError("Private contexts differ from the approved commitment")
    known = {}
    for arm, _, (row, index) in blind.ordered_positions(chosen, SEED + 17):
        part = contexts[row][0][index]
        entry = manifest.Entry(row, part.start, part.end, manifest.text_digest(part.text))
        identity = hashlib.sha256(entry.sentence_id.encode("ascii")).hexdigest()
        known[identity] = arm, row, index
    if len(known) != sum(map(len, chosen.values())):
        raise ValueError("The draw contains a repeated center")
    fields = {"example_id", "decision", "stage", "quality", "sentence_id_sha256"}
    seen = set()
    counts = {arm: Counter() for arm in chosen}
    disclosed = set()
    for n, (item, detail) in enumerate(zip(public["examples"], private["examples"], strict=True), 1):
        identity = item["sentence_id_sha256"]
        if identity not in known or identity in seen:
            raise ValueError("Unrecognized or repeated public example")
        arm, row, index = known[identity]
        expected_action = "retained" if arm == "retained" else "rejected"
        if (
            set(item) != fields
            or item["example_id"] != f"S{n:02d}"
            or item["stage"] != arm
            or item["decision"] != expected_action
            or item["quality"] not in set(blind.CODES.values()) - {"privacy"}
        ):
            raise ValueError("Stored review annotation does not match the original decision")
        left, center, right = display.brief(contexts[row][0], index)
        if detail != {**item, "previous": left, "text": center, "next": right, "source_host": hosts[row]}:
            raise ValueError("A displayed source context differs")
        seen.add(identity)
        disclosed.add(row)
        counts[arm][item["quality"]] += 1
    if (
        len(seen) != public["safe_display_count"]
        or len(known) - len(seen) != public["suppressed_drawn_centers"]
    ):
        raise ValueError("Disclosed or suppressed counts differ")
    if [key for key in known if key in seen] != [item["sentence_id_sha256"] for item in public["examples"]]:
        raise ValueError("Disclosed examples differ from the mixed review order")
    if any(row in disclosed for key, (_, row, _) in known.items() if key not in seen):
        raise ValueError("A withheld source was partially disclosed")
    panels = public["panels"]
    if set(panels) != set(chosen):
        raise ValueError("Decision arms differ")
    for arm, measured in counts.items():
        total = panels[arm]
        if (
            not set(total) <= set(blind.CODES.values())
            or not all(type(n) is int and n > 0 for n in total.values())
            or sum(total.values()) != len(chosen[arm])
            or any(n > total.get(label, 0) for label, n in measured.items())
        ):
            raise ValueError("Contextual panel counts differ")
    withheld = public["suppressed_drawn_centers"]
    if bool(withheld) != any("privacy" in panel for panel in panels.values()):
        raise ValueError("Withholding is inconsistent with the review dispositions")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("state", type=Path)
    cli.add_argument("--portable", type=Path, required=True)
    cli.add_argument("--local", type=Path, required=True)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    os.umask(0o077)
    st, hosts = prepare(args.state)
    if args.verify:
        public = json.loads(args.portable.read_bytes())
        private = json.loads(args.local.read_bytes())
        verify(st, hosts, public, private)
        print("Verified original draw and every disclosed center and context.")
        return
    labels = blind.rate(st, show, page_size=7, seed=SEED + 17)
    if labels is None:
        raise ValueError("Review cancelled without saving")
    public, private = outputs(st, hosts, labels)
    verify(st, hosts, public, private)
    args.local.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
    if args.local.parent.stat().st_mode & 0o077:
        raise ValueError("Private output requires an owner-only directory")
    manifest._publish(args.local, manifest.canonical(private) + b"\n")
    manifest._publish(args.portable, manifest.canonical(public) + b"\n")
    print(
        json.dumps(
            {k: public[k] for k in ("panels", "safe_display_count", "suppressed_drawn_centers")},
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
