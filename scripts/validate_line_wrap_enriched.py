"""Run the preregistered second blinded transition validation on verified precision blocks."""
import argparse
import hashlib
import json
import socket
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, redirect_stdout
from dataclasses import dataclass
from pathlib import Path

import audit_final_selection as audit
import blind_selection_review as blind
import coverage_final
import line_wrap_candidate as rule
import line_wrap_enriched_frame as frame
import line_wrap_study as discovery
import passage_methods
import precision_policy
import precision_preflight as pre
import privacy_context
import privacy_screen
import selection_manifest as manifest
import source_snapshot as source
import validate_line_wrap as prior
from projected_parquet import ProjectedShardReader


@dataclass
class Case:
    row: int
    start: int
    index: int
    context: tuple
    site: str | None


def arm(left, center, gap):
    label = prior.stratum(left, center, gap)
    if label in ("rule_positive", "heading_or_label", "independent_turn"):
        return label
    if label == "other_unpunctuated" and discovery.transition(left, gap) == "case_or_connective":
        return "other_case_or_connective"
    return None


def summarize_source(record, entries, settings, overlay, counts):
    text = record["text"]
    counts["saved_occurrences"] += len(entries)
    parts = list(passage_methods.source_fragments(text))
    positions = {(p.start, p.end): i for i, p in enumerate(parts)}
    gaps = [""] + [text[a.end:b.start] for a, b in zip(parts, parts[1:])]
    candidates = defaultdict(list)
    for e in entries:
        e.recover(text)
        i = positions[e.start, e.end]
        if i and (label := arm(parts[i - 1].text, parts[i].text, gaps[i])):
            candidates[label].append((e, i))
    if not candidates:
        return {}
    if (not audit.allowed_source(text, settings) or overlay.privacy_hold(text)
            or privacy_screen.private_spans(text) or privacy_context.withheld_fragment_indices(text, parts)):
        counts["withheld_documents_with_candidate"] += 1
        return {}
    site = coverage_final.site_hash(record.get("url") or "")
    result = {}
    for label, items in candidates.items():
        counts[f"{label}_occurrences"] += len(items)
        if label == "rule_positive":
            for _, index in items:
                previous = parts[index - 1].text
                if previous in ("こんにちは", "こんばんは"):
                    counts[f"postreview_standalone_{previous}"] += 1
        counts[f"{label}_documents"] += 1
        e, i = min(items, key=lambda pair: frame.rank("occurrence", label, pair[0].row,
                                                      pair[0].start, pair[0].end))
        start = max(0, i - 2)
        stop = min(len(parts), i + 3)
        result[label] = Case(e.row, e.start, i - start, (parts[start:stop], set(), gaps[start:stop]), site)
    return result


def read_shard(args):
    directory, settings, policy, shard, groups = args
    overlay = precision_policy.PrecisionPolicy(None)
    counts = Counter()
    pool = defaultdict(dict)
    reserved = audit.frame_group(shard, settings, final=True)[0]
    if not (directory / "provenance" / f"{shard.number:03d}.json").is_file():
        raise ValueError("Enriched validation requires a completed upstream shard")
    with (ProjectedShardReader(shard) as reader,
          manifest.ShardManifest(directory, shard, policy, readonly=True) as saved):
        for g in groups:
            if g.number == reserved:
                raise ValueError("The reserved final rejection group cannot enter validation")
            geo, entries = audit.block(saved, g.number)
            if geo != g or geo != reader.groups[g.number]:
                raise ValueError("Source and saved group geometry differ")
            byrow = defaultdict(list)
            for e in entries:
                byrow[e.row].append(e)
            key = (shard.number, g.number)
            seen = 0
            for row, record in reader.rows(g.number, columns=("text", "url")):
                if row != g.first_row + seen:
                    raise ValueError("Source row stream is incomplete")
                seen += 1
                selected = byrow.pop(row, ())
                if selected:
                    counts["saved_documents"] += 1
                    for label, item in summarize_source(record, selected, settings, overlay, counts).items():
                        pool[label].setdefault(key, []).append(item)
            if seen != g.rows or byrow:
                raise ValueError("Incomplete production group replay")
            counts["source_documents"] += seen
            counts["groups"] += 1
    return counts, pool


def choose(pool, caps=frame.CAPS):
    selected = {}
    used = set()
    for label, cap in caps.items():
        by_shard = defaultdict(dict)
        for (n, g), cases in pool.get(label, {}).items():
            docs = sorted((c for c in cases if c.row not in used),
                          key=lambda c: frame.rank("document", label, c.row))
            if docs:
                by_shard[n][g] = deque(docs)
        queues = {n: deque(sorted(groups, key=lambda g: frame.rank("group-order", label, n, g)))
                  for n, groups in by_shard.items()}
        shards = deque(sorted(queues, key=lambda n: frame.rank("shard-order", label, n)))
        result = []
        while shards and len(result) < cap:
            n = shards.popleft()
            g = queues[n].popleft()
            case = by_shard[n][g].popleft()
            result.append(((n, g), case))
            used.add(case.row)
            if by_shard[n][g]:
                queues[n].append(g)
            if queues[n]:
                shards.append(n)
        selected[label] = result
    return selected


def prepare(directory):
    settings, policy = audit.policy(directory)
    plan = frame.load_plan()
    if (policy != plan["policy"] or settings["rules_sha256"] != precision_policy.rule_hashes()
            or hashlib.sha256(Path(rule.__file__).read_bytes()).hexdigest() != frame.RULE):
        raise ValueError("Study requires the original unmodified rule and precision inventory")
    catalog = source.shards()
    geometry = defaultdict(list)
    for n, g, start, size in plan["groups"]:
        geometry[n].append(source.Group(g, start, size))
    args = [(directory, settings, policy, catalog[n], groups) for n, groups in sorted(geometry.items())]
    totals = Counter()
    pool = defaultdict(dict)
    with ThreadPoolExecutor(max_workers=2) as workers:
        for counts, items in workers.map(read_shard, args):
            totals.update(counts)
            for label, groups in items.items():
                pool[label].update(groups)
    if totals["source_documents"] != plan["source_documents"] or totals["groups"] != plan["groups_count"]:
        raise ValueError("Incomplete replay of preregistered source")
    selected = choose(pool)
    refs = {label: [(case.row, case.index) for _, case in items] for label, items in selected.items()}
    contexts = {case.row: case.context for items in selected.values() for _, case in items}
    if len(contexts) != sum(map(len, refs.values())):
        raise ValueError("Document reused in two panels")
    support = {}
    for label, items in selected.items():
        support[label] = {"documents": len(items), "coarse_sites": len({c.site for _, c in items if c.site}),
                          "unknown_site": sum(c.site is None for _, c in items),
                          "groups": len({group for group, _ in items}),
                          "shards": len({n for (n, _), _ in items})}
    meta = {"frame_sha256": plan["groups_sha256"], "rule_sha256": frame.RULE, "policy": policy,
            "draw_seed": frame.SEED, "blind_seeds": list(frame.BLIND_SEEDS),
            "counts": dict(totals), "selected_support": support}
    return (meta, refs, contexts), selected


def reservation(selected, votes):
    geometry = {(n, g): source.Group(g, start, size) for n, g, start, size in frame.load_plan()["groups"]}
    windows = defaultdict(set)
    whole = set()
    for label, items in selected.items():
        for j, (key, case) in enumerate(items):
            g = geometry[key]
            windows[key].add((case.row - g.first_row) // frame.BLOCK)
            if any(v[label][j] == "privacy" for v in votes):
                whole.add(key)
    blocks = [[n, g, None if (n, g) in whole else sorted(windows[n, g])] for n, g in sorted(windows)]
    return {"frame_sha256": frame.load_plan()["groups_sha256"], "block_size": frame.BLOCK,
            "blocks": blocks, "blocks_sha256": pre.fingerprint(blocks)}


def results(state, votes):
    meta, refs, _ = state
    independent = {"independent_turn", "independent_paragraph_or_sentence", "new_sentence_after_heading_or_label"}
    panels = {}
    for name in refs:
        a, b = [v[name] for v in votes]
        pairs = list(zip(a, b, strict=True))
        panels[name] = {"documents": len(pairs), "first": dict(Counter(a)), "second": dict(Counter(b)),
                        "agree_dependent": sum(x == y == "dependent_continuation" for x, y in pairs),
                        "agree_independent": sum(x in independent and y in independent for x, y in pairs),
                        "different_dependency_verdict": sum((x == "dependent_continuation") !=
                                                             (y == "dependent_continuation") for x, y in pairs)}
    return dict(meta, panels=panels)


def write_json(path, values):
    path.write_text(json.dumps(values, indent=2, sort_keys=True) + "\n")


def review(listener, state, number, seed):
    while True:
        conn, _ = listener.accept()
        with (conn, conn.makefile("r", encoding="utf-8") as receive,
              conn.makefile("w", encoding="utf-8", buffering=1) as send, redirect_stdout(send)):
            def read(prompt=""):
                print(prompt, flush=True)
                line = receive.readline()
                if not line:
                    raise EOFError
                return line.rstrip("\r\n")
            print(f"Reviewer {number}. Type start. Judge if the center continues the previous line. "
                  "Use b for grammatical dependency. Use h for an independent center after a heading, "
                  "d for an independent turn, r for an independent sentence, x for other damage, "
                  "? for uncertainty or p for privacy.", flush=True)
            try:
                if read().strip() != "start":
                    continue
                values = blind.rate(state, prior.show, seed=seed, codes=prior.LABELS, read=read)
                if values is not None:
                    print("This review is locked.", flush=True)
                    return values
            except (BrokenPipeError, EOFError, ConnectionResetError):
                pass


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--private-dir", required=True, type=Path)
    cli.add_argument("--output", required=True, type=Path)
    cli.add_argument("--reservation", required=True, type=Path)
    args = cli.parse_args()
    if args.private_dir.stat().st_mode & 0o077:
        raise ValueError("Use a private review directory")
    state, selected = prepare(args.directory)
    with ExitStack() as stack:
        votes = []
        for number, seed in enumerate(frame.BLIND_SEEDS, 1):
            path = args.private_dir / f"review{number}.sock"
            listener = stack.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
            listener.bind(str(path))
            path.chmod(0o600)
            stack.callback(path.unlink, missing_ok=True)
            listener.listen(1)
            print(f"Private review {number} ready", flush=True)
            votes.append(review(listener, state, number, seed))
            path.unlink(missing_ok=True)
    write_json(args.output, results(state, votes))
    write_json(args.reservation, reservation(selected, votes))
    print("Two reviews committed to aggregate results.", flush=True)


if __name__ == "__main__":
    main()
