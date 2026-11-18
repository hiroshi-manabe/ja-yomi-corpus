"""Survey and review only terminal ぃ, ぅ and ぉ in the two reserved development cohorts."""

import argparse
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import assemble_selection
import audit_colloquial_spellings as spelling
import audit_final_selection as audit
import line_wrap_mask
import precision_policy
import privacy_screen
import refine_selection
import register_audit
import review_terminal_tsu as tsu
import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse
from passage_methods import source_fragments
from projected_parquet import ProjectedShardReader

GLYPHS = ("ぃ", "ぅ", "ぉ")
FORM = "hiragana_plus_small_vowel_at_end"
SEED = "terminal-iuo-20261119-v1"
EARLIER = (
    "genre-supplements",
    "qualified-topic-supplements",
    "spelling-supplements",
    "expressive-ending-supplements",
)
EARLIER_SHA256 = "ec63c77e9150c506f221e685a2b764d8c378ada62c64a42823e849815e4ef784"
OUT = tsu.DOCS / "rare-terminal-vowel-candidates.json"
REPORT = tsu.DOCS / "rare-terminal-vowel-review.json"


def forms(surface):
    stem = spelling.TERMINAL_DECORATION.sub("", surface.rstrip()).rstrip()
    glyph = stem[-1:]
    if glyph in GLYPHS:
        return glyph, bool(spelling.SMALL_VOWEL.search(stem))
    return None, False


def inventory(state):
    q4 = state / "candidate-04-polished/candidates"
    q5 = state / "candidate-05-precision/candidates"
    old, parent = audit.policy(q4)
    settings, policy = audit.policy(q5)
    if (
        policy != spelling.pre.PRECISION
        or settings["base_policy"] != parent
        or precision_policy.rule_hashes() != settings["rules_sha256"]
        or refine_selection.final_recipe() != old["final_checks"]
    ):
        raise ValueError("Unexpected original selection policies")
    earlier = assemble_selection.load_supplements([tsu.DOCS / (name + ".json") for name in EARLIER])
    if spelling.pre.fingerprint(earlier) != EARLIER_SHA256:
        raise ValueError("The four prior supplement inventories have changed")
    sites = {item["source_site_sha256"] for item in earlier["entries"]}
    occupied = defaultdict(set)
    for e in earlier["entries"]:
        occupied[e["row"]].add((e["start"], e["end"]))
    scopes = defaultdict(list)
    seen = set()
    for cohort in ("primary", "additional"):
        for n, groups in spelling.geometry_for(cohort, q5, settings, policy).items():
            for geo, rows in groups:
                if rows & seen:
                    raise ValueError("Duplicate reserved row")
                scopes[n].append((geo, rows))
                seen.update(rows)
    if len(seen) != 11104:
        raise ValueError("Wrong previously reserved population")
    return q4, q5, settings, parent, policy, scopes, sites, occupied, earlier


def collect_shard(args):
    shard_no, groups, q4, q5, settings, parent, policy, old_sites, occupied = args
    shard = source.shards()[shard_no]
    counts = Counter()
    items = []
    public = precision_policy.PrecisionPolicy(None)
    rules = tutoring_reuse.load_registry()
    with (
        ProjectedShardReader(shard) as reader,
        manifest.ShardManifest(q4, shard, parent, readonly=True) as before,
        manifest.ShardManifest(q5, shard, policy, readonly=True) as after,
    ):
        for group, rows in groups:
            if (
                group != reader.groups[group.number]
                or group.number == audit.frame_group(shard, settings, final=True)[0]
            ):
                raise ValueError("Unexpected group or sealed audit group")
            _, old = audit.block(before, group.number)
            _, new = audit.block(after, group.number)
            old_rows = {e.row for e in old}
            baseline = defaultdict(set)
            for e in new:
                baseline[e.row].add((e.start, e.end))
            for row, rec in reader.rows(group.number, ("text", "url")):
                if row not in rows:
                    continue
                counts["documents_scanned"] += 1
                t = rec["text"]
                if not any(glyph in t for glyph in GLYPHS):
                    continue
                parts = list(source_fragments(t))
                hits = defaultdict(list)
                marker_docs = set()
                literal_docs = set()
                for i, part in enumerate(parts):
                    glyph, marker = forms(part.text)
                    if glyph is None:
                        continue
                    counts[glyph, "literal_source_matches"] += 1
                    literal_docs.add(glyph)
                    if marker:
                        marker_docs.add(glyph)
                        counts[glyph, "registered_source_matches"] += 1
                        hits[glyph].append((i, part))
                        if (part.start, part.end) in baseline[row]:
                            counts[glyph, "already_q5"] += 1
                for glyph in literal_docs:
                    counts[glyph, "literal_source_documents"] += 1
                for glyph in marker_docs:
                    counts[glyph, "registered_source_documents"] += 1
                    if row in old_rows:
                        counts[glyph, "registered_matches_on_q4_witness_pages"] += len(hits[glyph])
                if not hits or len(t) > 4500:
                    continue
                if (
                    not audit.allowed_source(t, settings)
                    or privacy_screen.private_spans(t)
                    or public.privacy_hold(t)
                    or refine_selection.final_source_hold(t)
                ):
                    continue
                checked, hidden = audit.evidence(rec)
                if (
                    checked != parts
                    or hidden
                    or refine_selection.reviewed_campaign(rec["url"], parts, hidden)
                ):
                    continue
                host = urlsplit(rec["url"]).hostname
                if not host:
                    continue
                site = tsu.fingerprint(register_audit.name_of_site(host))
                locality = tutoring_reuse.matched_spans(rec, rules)
                prior = occupied.get(row, set()) | baseline[row]
                for glyph, values in hits.items():
                    for i, part in values:
                        counts[glyph, "short_public_source_matches"] += 1
                        if (
                            (part.start, part.end) in prior
                            or (part.start, part.end) in locality
                            or line_wrap_mask.flags(parts, hidden, i, t)
                        ):
                            continue
                        e = manifest.Entry.from_text(row, part.start, part.end, t)
                        rank = spelling.pre.fingerprint([SEED, source.REVISION, glyph, row, e.start, e.end])
                        key = (
                            site in old_sites,
                            len(prior) >= 3,
                            not bool(tsu.KANJI.search(part.text)),
                            len(t) > 2400,
                            row not in old_rows,
                            rank,
                        )
                        items.append((glyph, key, site, e, rec))
    return counts, items


def report_counts(counts):
    return {
        g: {k: counts[g, k] for k in sorted({key[1] for key in counts if isinstance(key, tuple)})}
        for g in GLYPHS
    }


def review(state, interactive=False):
    q4, q5, settings, parent, policy, scopes, old_sites, occupied, earlier = inventory(state)
    counts = Counter()
    all_hits = defaultdict(list)
    tasks = [
        (n, groups, q4, q5, settings, parent, policy, old_sites, occupied)
        for n, groups in sorted(scopes.items())
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for c, items in pool.map(collect_shard, tasks):
            counts.update(c)
            for g, key, site, e, rec in items:
                all_hits[g].append((key, site, e, rec))
    if counts["documents_scanned"] != 11104:
        raise ValueError("Incomplete frame")
    chooser = precision_policy.load(settings, state / "models/rinna-gpt2-xsmall-int8")
    final = defaultdict(list)
    for glyph in GLYPHS:
        for key, site, e, rec in sorted(all_hits[glyph], key=lambda v: v[0]):
            counts[glyph, "eligible_before_models"] += 1
            if refine_selection.choose(
                rec, [e], qualify=True, final_checks=True, model_directory=state / "models/ruri-v3-30m"
            ) != [e]:
                counts[glyph, "removed_by_polished_model_or_surface"] += 1
                continue
            if chooser.choose(rec, [e]) != [e]:
                counts[glyph, "removed_by_precision"] += 1
                continue
            final[glyph].append((site, e, rec))
        counts[glyph, "model_eligible_occurrences"] = len(final[glyph])
        counts[glyph, "model_eligible_sites"] = len({s for s, _, _ in final[glyph]})
    print("COUNTS", json.dumps(report_counts(counts), ensure_ascii=False, sort_keys=True), flush=True)
    if not interactive:
        return
    approved = []
    blocked = set()
    used = set()
    judgments = {g: Counter() for g in GLYPHS}
    for glyph in GLYPHS:
        for site, e, rec in final[glyph]:
            if e.row in blocked or site in used:
                continue
            j = judgments[glyph]
            if j["accepted"] >= 3 or sum(j.values()) >= 15:
                break
            s = e.recover(rec["text"])
            print(
                f"REVIEW {glyph} {sum(j.values()) + 1}",
                s,
                "SOURCE",
                rec["text"],
                "END SOURCE",
                sep="\n",
                flush=True,
            )
            verdict = json.loads(input("JSON> "))
            if verdict.get("reject") in (
                "boundary",
                "fragment",
                "label",
                "privacy",
                "malformed",
                "generic",
                "uncertain",
            ):
                reason = verdict["reject"]
                j[reason] += 1
                if reason == "privacy":
                    blocked.add(e.row)
                continue
            if set(verdict) != {"reason", "whole_source_purpose"} or not all(
                isinstance(v, str) and v.strip() for v in verdict.values()
            ):
                raise ValueError("Bad review verdict")
            approved.append(
                dict(
                    row=e.row,
                    start=e.start,
                    end=e.end,
                    digest=e.digest.hex(),
                    spoken_ending=FORM,
                    terminal_glyph=glyph,
                    source_site_sha256=site,
                    whole_source_sha256=tsu.fingerprint(rec["text"]),
                    whole_source_review="accepted",
                    automatic_source_qualified=True,
                    **verdict,
                )
            )
            j["accepted"] += 1
            used.add(site)
    evidence = {
        "revision": source.REVISION,
        "whole_source_review_rules": earlier["whole_source_review_rules"],
        "entries": sorted(approved, key=lambda e: (e["row"], e["start"])),
    }
    if approved:
        manifest._publish(
            OUT, (json.dumps(evidence, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
        )
    result = {
        "source": source.REVISION,
        "policy": policy,
        "seed": SEED,
        "rows": counts["documents_scanned"],
        "source_character_limit": 4500,
        "earlier_approved_entries": len(earlier["entries"]),
        "counts": report_counts(counts),
        "judgments": {g: dict(c) for g, c in judgments.items()},
        "new_source_sites": len(used - old_sites),
        "distinct_accepted_sites": len(used),
        "evidence_sha256": spelling.pre.fingerprint(evidence) if approved else None,
    }
    manifest._publish(
        REPORT, (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    )
    print("AUDIT", json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)


def verify(state):
    _, q5, settings, _, policy, scopes, _, occupied, earlier = inventory(state)
    saved = json.loads(OUT.read_bytes())
    if spelling.pre.fingerprint(saved) != json.loads(REPORT.read_bytes())["evidence_sha256"]:
        raise ValueError("Proposal and review record disagree")
    cases = saved["entries"]
    if saved["revision"] != source.REVISION or len({e["source_site_sha256"] for e in cases}) != len(cases):
        raise ValueError("Check the registered source and one-example-per-site requirement")
    by_row = {e["row"]: e for e in cases}
    reserved = {row for group_list in scopes.values() for _, rows in group_list for row in rows}
    if set(by_row) - reserved or len(by_row) != len(cases):
        raise ValueError("Unexpected review source")
    glyphs = Counter()
    mixed = 0
    for row, rec in source.selected_rows(by_row, ("text", "url")):
        item = by_row[row]
        text = rec["text"]
        e = manifest.Entry.from_text(row, item["start"], item["end"], text)
        glyph, valid = forms(e.recover(text))
        if (
            not valid
            or glyph != item["terminal_glyph"]
            or item["spoken_ending"] != FORM
            or e.digest.hex() != item["digest"]
            or tsu.fingerprint(text) != item["whole_source_sha256"]
            or tsu.fingerprint(register_audit.name_of_site(urlsplit(rec["url"]).hostname))
            != item["source_site_sha256"]
            or len(text) > 4500
            or (e.start, e.end) in occupied.get(row, set())
            or not audit.allowed_source(text, settings)
            or privacy_screen.private_spans(text)
        ):
            raise ValueError("The archived source differs from a registered supplementary reading context")
        if refine_selection.choose(
            rec, [e], qualify=True, final_checks=True, model_directory=state / "models/ruri-v3-30m"
        ) != [e]:
            raise ValueError("The proposed occurrence fails original polished-stage replay")
        glyphs[glyph] += 1
        mixed += bool(tsu.KANJI.search(e.recover(text)))
    located, _ = assemble_selection._resolve_supplements(
        OUT,
        q5,
        policy,
        model_directory=state / "models/rinna-gpt2-xsmall-int8",
        boundary_flags=line_wrap_mask.flags,
        locality_rules=tutoring_reuse.load_registry(),
    )
    for (number, g), group_entries in located.items():
        with manifest.ShardManifest(q5, source.shards()[number], policy, readonly=True) as original:
            _, base = audit.block(original, g)
            if set(group_entries) & set(base):
                raise ValueError("A proposed addition is already selected")
    if sum(map(len, located.values())) != len(cases) or sum(glyphs.values()) != len(cases):
        raise ValueError("Incomplete reading-context replay")
    return {
        "source": source.REVISION,
        "policy": policy,
        "evidence_sha256": spelling.pre.fingerprint(saved),
        "terminal_glyphs": {g: glyphs[g] for g in GLYPHS},
        "original_q5_matches": 0,
        "verified_in_assembly": len(cases),
        "sites": len(by_row),
        "kanji_centers": mixed,
        "earlier_approved_entries": len(earlier["entries"]),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("state", type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--review", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.verify:
        print(json.dumps(verify(args.state), ensure_ascii=False, sort_keys=True, indent=2))
    else:
        review(args.state, interactive=args.review)
