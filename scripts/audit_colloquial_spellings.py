"""Measure conversational orthography on an already reserved, published 6,912-document frame."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import audit_final_selection as audit
import coverage_final
import line_wrap_enriched_frame as second
import line_wrap_validation_frame as frame
import precision_policy
import precision_preflight as pre
import privacy_screen
import selection_manifest as manifest
import source_snapshot as source
from projected_parquet import ProjectedShardReader

SEED = 20261119921
CLOSERS = "」』）)】］]\u201d\u2019"
PUNCT = "。｡．.!?！？…‥、"
TERMINAL_DECORATION = re.compile(r"(?:[（(]\s*笑\s*[）)]|[wｗ\s。｡．.!?！？…‥、」』）)】］\]”’])+$", re.I)
ONLY_PUNCT = re.compile(r"[\s。｡．.!?！？…‥、」』）)】］\]”’]+")
LAUGH = re.compile(r"[(（]\s*笑\s*[）)]")
FINAL_W = re.compile(r"[ぁ-んァ-ヶ一-龯々、。!！?？]([wｗ]+)$", re.I)
QUOTED_ALT = re.compile(r"[!?！？][」』]")
EXPRESSIVE_STOP = re.compile(r"っ[っッ]*$")
HIRAGANA_LENGTH = re.compile(r"[ぁ-ゖ][ー〜～]+$")
SMALL_VOWEL = re.compile(r"[ぁ-ゖ][ぁぃぅぇぉ]+$")
INTERIOR = r"(?=[、，,。！？!?…‥「」『』\s]|$)"
CLAUSE_STOP = re.compile("っ+" + INTERIOR)
CLAUSE_LENGTH = re.compile("[ぁ-ゖ][ー〜～]+" + INTERIOR)
CLAUSE_VOWEL = re.compile("[ぁ-ゖ][ぁぃぅぇぉ]+" + INTERIOR)
RARE = ("small_tsu_at_end", "hiragana_plus_length_mark_at_end", "hiragana_plus_small_vowel_at_end")
CLAUSE = ("small_tsu_before_pause", "hiragana_plus_length_mark_before_pause", "hiragana_plus_small_vowel_before_pause")
PANEL = ("small_tsu_at_end", "hiragana_plus_length_mark_at_end", "hiragana_plus_small_vowel_at_end",
         "parenthesized_laughter", "terminal_laughter_w", "question_exclamation_before_close_quote",
         "question_end", "exclamation_end")


def labels(surface):
    s = surface.rstrip()
    end = s.rstrip(CLOSERS).rstrip()
    stem = TERMINAL_DECORATION.sub("", s).rstrip()
    tests = {"punctuation_only": bool(ONLY_PUNCT.fullmatch(s)), "contains_small_tsu": "っ" in s, "small_tsu_at_end": bool(EXPRESSIVE_STOP.search(stem)),
             "small_tsu_before_pause": bool(CLAUSE_STOP.search(s)),
             "hiragana_plus_length_mark_before_pause": bool(CLAUSE_LENGTH.search(s)),
             "hiragana_plus_small_vowel_before_pause": bool(CLAUSE_VOWEL.search(s)),
             "contains_kanji_laugh": "笑" in s, "parenthesized_laughter": bool(LAUGH.search(s)),
             "terminal_laughter_w": bool(FINAL_W.search(end.rstrip(PUNCT).rstrip())),
             "hiragana_plus_length_mark_at_end": bool(HIRAGANA_LENGTH.search(stem)),
             "hiragana_plus_small_vowel_at_end": bool(SMALL_VOWEL.search(stem)),
             "contains_quote_pair": bool(re.search("「[^」]*」|『[^』]*』", s)),
             "question_exclamation_before_close_quote": bool(QUOTED_ALT.search(s)),
             "question_end": end.endswith(("?", "？")), "exclamation_end": end.endswith(("!", "！")),
             "japanese_period_end": end.endswith("。")}
    return [name for name, keep in tests.items() if keep]


def key(row, item, label):
    return hashlib.sha256(manifest.canonical([SEED, source.REVISION, label, row, item.start, item.end])).hexdigest()


def geometry_for(which, q5, settings, policy):
    geometry = defaultdict(list)
    if which == "primary":
        for n, g in frame.geometry():
            geometry[n].append((g, frame.sampled_rows(n, g)))
        return geometry
    if which != "additional":
        raise ValueError("Unknown reserved development cohort")
    reserved = second.reserved_by_shard()
    for n, g, start, size in second.load_plan()["groups"]:
        rows = reserved.get(n, set()).intersection(range(start, start + size))
        if rows:
            geometry[n].append((source.Group(g, start, size), rows))
    for sh in source.shards()[:pre.SHARDS]:
        with manifest.ShardManifest(q5, sh, policy, readonly=True) as saved:
            for g in pre.selected_groups(sh, settings):
                first, size = saved.db.execute("SELECT first_row, rows FROM groups WHERE group_id=?", (g,)).fetchone()
                geo = source.Group(g, first, size)
                geometry[sh.number].append((geo, pre.document_frame(sh.number, geo)))
    return geometry


def measure(state, *, show=False, which="primary"):
    q4 = state / "candidate-04-polished/candidates"
    q5 = state / "candidate-05-precision/candidates"
    settings, policy = audit.policy(q5)
    _, parent = audit.policy(q4)
    if policy != pre.PRECISION or parent != settings["base_policy"] or settings["rules_sha256"] != precision_policy.rule_hashes():
        raise ValueError("The orthography check requires the pinned precision and polished policies")
    catalog = source.shards()
    overlay = precision_policy.PrecisionPolicy(None)
    geometry = geometry_for(which, q5, settings, policy)
    totals = Counter()
    tallies = defaultdict(Counter)
    doc_support = defaultdict(lambda: defaultdict(set))
    site_support = defaultdict(lambda: defaultdict(set))
    panel = defaultdict(dict)
    def store(name, row, e, parts, i):
        rank = key(row, e, name)
        if row not in panel[name] or rank < panel[name][row][0]:
            left = parts[i - 1].text[-110:] if i else ""
            right = parts[i + 1].text[:110] if i + 1 < len(parts) else ""
            panel[name][row] = (rank, (left, parts[i].text, right))

    def tally(stage, names, row, site):
        for name in ("all", *names):
            tallies[stage][name] += 1
            doc_support[stage][name].add(row)
            if site:
                site_support[stage][name].add(site)
    for n, groups in sorted(geometry.items()):
        shard = catalog[n]
        reserved = audit.frame_group(shard, settings, final=True)[0]
        with (ProjectedShardReader(shard) as reader, manifest.ShardManifest(q4, shard, parent, readonly=True) as before,
              manifest.ShardManifest(q5, shard, policy, readonly=True) as after):
            for group, chosen in groups:
                if group.number == reserved:
                    raise ValueError("Unexpected overlap with a sealed final rejection group")
                old_geo, old = audit.block(before, group.number)
                new_geo, new = audit.block(after, group.number)
                if old_geo != new_geo or old_geo != group or group != reader.groups[group.number]:
                    raise ValueError("Source geometry in the saved policy or validation frame differs")
                old_by_row = defaultdict(list)
                kept = {entry for entry in new if entry.row in chosen}
                for e in old:
                    if e.row in chosen:
                        old_by_row[e.row].append(e)
                if not kept.issubset(set(old)):
                    raise ValueError("Q5 is not a subset of the polished inventory in this group")
                totals["q4_saved_occurrences"] += sum(map(len, old_by_row.values()))
                totals["q5_saved_occurrences"] += len(kept)
                visited = set()
                for row, record in reader.rows(group.number, columns=("text", "url")):
                    if row not in chosen:
                        continue
                    visited.add(row)
                    entries = old_by_row.pop(row, ())
                    if not entries:
                        continue
                    text = record["text"]
                    if not audit.allowed_source(text, settings) or overlay.privacy_hold(text) or privacy_screen.private_spans(text):
                        continue
                    parts, hidden = audit.evidence(record)
                    if hidden:
                        continue
                    indices = {(p.start, p.end): i for i, p in enumerate(parts)}
                    site = coverage_final.site_hash(record["url"])
                    for i, part in enumerate(parts):
                        observed = labels(part.text)
                        tally("source_on_q4_contributing_pages", observed, row, site)
                        for name in set(observed).intersection(RARE):
                            store("source_" + name, row, part, parts, i)
                    for e in entries:
                        s = e.recover(text)
                        matches = labels(s)
                        if e in kept:
                            i = indices[e.start, e.end]
                            for name in set(matches).intersection((*PANEL, *CLAUSE)):
                                store(name, row, e, parts, i)
                        for stage in (("q4", "q5") if e in kept else ("q4",)):
                            tally(stage, matches, row, site)
                if visited != chosen or old_by_row:
                    raise ValueError("Reserved source frame was incomplete")
                totals["assessed_rows"] += len(chosen)
                totals["groups"] += 1
    rows = set.union(*(set(rows) for groups in geometry.values() for group, rows in groups))
    if (totals["assessed_rows"] != len(rows) or which == "primary" and
            (rows != frame.reserved_rows() or totals["q5_saved_occurrences"] != 3740)):
        raise ValueError("The reserved cohort did not reproduce")
    names = sorted(set.union(set(PANEL), *(set(tally) for tally in tallies.values())))
    summary = {stage:{name:[tallies[stage][name], len(doc_support[stage][name]), len(site_support[stage][name])]
                      for name in names} for stage in ("source_on_q4_contributing_pages", "q4", "q5")}
    selected = defaultdict(list)
    used = set()
    review_arms = (*PANEL, *CLAUSE, *("source_" + name for name in RARE))
    for name in review_arms:
        ordered = sorted((rank, row, context) for row, (rank, context) in panel[name].items() if row not in used)
        for rank, row, context in ordered[:2]:
            selected[name].append(context)
            used.add(row)
    if show:
        for name in review_arms:
            for i, context in enumerate(selected[name], 1):
                print(name, i, json.dumps(context, ensure_ascii=False))
        quote_rows = sorted(panel["question_exclamation_before_close_quote"].values())
        for index, (_, context) in enumerate(quote_rows, 1):
            print("closing_quote_census", index, json.dumps(context, ensure_ascii=False))
    return {"source":source.REVISION, "q4": parent, "q5":policy, "frame":which, "frame_sha256":pre.fingerprint(sorted(rows)),
            "seed":SEED, "totals": dict(totals), "shards":len(geometry),
            "columns":["occurrences","distinct_documents","coarse_sites"], "stages":summary,
            "context_draw":{name:len(selected[name]) for name in review_arms},
            "quote_census_documents":len(panel["question_exclamation_before_close_quote"])}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("state", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--frame", choices=("primary","additional"), default="primary")
    cli.add_argument("--show", action="store_true", help="Show only the small development review in this terminal")
    opts = cli.parse_args()
    opts.output.write_text(json.dumps(measure(opts.state, show=opts.show, which=opts.frame), indent=2, sort_keys=True) + "\n")
