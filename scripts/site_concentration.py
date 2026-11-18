"""Compare site shares before and after selection in one fixed production group per shard."""
import argparse
import hashlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import audit_final_selection as audit
import compare_precision_coverage as matched
import selection_manifest as manifest
import source_snapshot as source
from collect_selection import _shard_range
from coverage_final import site_hash
from register_audit import name_of_site


def digest(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def rank(counter):
    return sorted((site for site in counter if site is not None),
                  key=lambda site: (-counter[site], site))


def distribution(counts):
    order = rank(counts)
    return {"total": counts.total(), "unknown_site": counts[None], "distinct_sites": len(order),
            "largest_site": sum(counts[s] for s in order[:1]),
            "largest_ten_sites": sum(counts[s] for s in order[:10])}


def site_totals(buckets):
    result = Counter()
    for (site, host), count in buckets.items():
        result[site] += count
    return result


def hosts_at_site(buckets, site):
    counts = [count for (domain, host), count in buckets.items() if domain == site]
    return {"total": sum(counts), "distinct_hostnames": len(counts), "largest_hostname": max(counts, default=0)}


def measure_group(shard, frame, stages, detail):
    number = matched.group_number(shard, frame)
    multiplicities = []
    expected_group = None
    bindings = []
    for name, directory, policy in stages:
        with manifest.ShardManifest(directory, shard, policy, readonly=True) as db:
            group, entries = audit.block(db, number)
            if expected_group is not None and group != expected_group:
                raise ValueError("Compared stages refer to different source rows")
            expected_group = group
            payload, count = manifest._encode(group, entries)
            bindings.append([name, count, hashlib.sha256(payload).hexdigest()])
            multiplicities.append(Counter(e.row for e in entries))
    inputs = Counter()
    documents = [Counter() for _ in stages]
    sentences = [Counter() for _ in stages]
    with source.open_shard(shard, read_ahead=0) as reader:
        if reader.groups[number] != expected_group:
            raise ValueError("Stored and pinned source group bounds differ")
        seen = 0
        for row, record in reader.rows(number, columns=("url",)):
            if row != expected_group.first_row + seen:
                raise ValueError("Missing or reordered source row")
            seen += 1
            domain = site_hash(record["url"])
            # Hostnames of the requested shared services are used only for anonymous aggregate counts.
            host = urlsplit(record["url"]).hostname.lower().rstrip(".") if domain in detail else None
            bucket = (domain, host)
            inputs[bucket] += 1
            for counts, docs, spans in zip(multiplicities, documents, sentences, strict=True):
                n = counts.pop(row, 0)
                if n:
                    docs[bucket] += 1
                    spans[bucket] += n
    if seen != expected_group.rows or any(multiplicities):
        raise ValueError("A source row was not supplied")
    return inputs, documents, sentences, [shard.number, number, seen, bindings]


def assess(directories, numbers=None, workers=3, host_detail=()):
    if workers < 1 or not directories:
        raise ValueError("At least one selection and one reader are required")
    frame = None
    stages = []
    for name, path in directories:
        directory = Path(path)
        settings, policy = audit.policy(directory)
        if (not name or name == "source" or any(s[0] == name for s in stages)
                or settings.get("source") != source.REVISION or not settings.get("frame_recipe")):
            raise ValueError("Use distinct stage labels and pinned Japanese selections")
        regular = {"frame_recipe": settings["frame_recipe"]}
        if frame is not None and regular != frame:
            raise ValueError("Compared stages must use the same regular production frame")
        frame = regular
        stages.append((name, directory, policy))
    detail = {site_hash("https://" + name): name for name in host_detail}
    if (len(detail) != len(host_detail) or None in detail or
            any(name_of_site(name) != name or urlsplit("https://"+name).hostname != name for name in host_detail)):
        raise ValueError("Hostname details require unique coarse site names")
    catalog = source.shards()
    numbers = list(range(len(catalog))) if numbers is None else list(numbers)
    if not numbers or numbers != sorted(set(numbers)) or not 0 <= numbers[0] <= numbers[-1] < len(catalog):
        raise ValueError("Expected a nonempty ordered subset of the source shards")
    inputs = Counter()
    selected_docs = [Counter() for _ in stages]
    selected_spans = [Counter() for _ in stages]
    bindings = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = pool.map(lambda i: measure_group(catalog[i], frame, stages, detail), numbers)
        for rows, docs, spans, binding in results:
            inputs.update(rows)
            for total, group in zip(selected_docs, docs, strict=True):
                total.update(group)
            for total, group in zip(selected_spans, spans, strict=True):
                total.update(group)
            bindings.append(binding)

    hostname_detail = {}
    for site, name in detail.items():
        hostname_detail[name] = {"source_documents": hosts_at_site(inputs, site), "stages": {
            label: {"documents": hosts_at_site(ds, site), "sentences": hosts_at_site(ss, site)}
            for (label, _, _), ds, ss in zip(stages, selected_docs, selected_spans, strict=True)}}
    inputs = site_totals(inputs)
    selected_docs = list(map(site_totals, selected_docs))
    selected_spans = list(map(site_totals, selected_spans))
    # Rank by the final supplied stage, then trace exactly those sites through earlier stages.
    largest = []
    for site in rank(selected_spans[-1])[:10]:
        by_stage = {name: {"documents": ds[site], "sentences": ss[site]}
                    for (name, _, _), ds, ss in zip(stages, selected_docs, selected_spans, strict=True)}
        row = {"source_documents": inputs[site], "stages": by_stage}
        if site in detail:
            row["coarse_site"] = detail[site]
        largest.append(row)
    return {"source_revision": source.REVISION, "group_seed": matched.SEED, "shards": numbers,
            "frame_recipe": frame["frame_recipe"], "ordered_groups_and_decisions_sha256": digest(bindings),
            "ranked_by": stages[-1][0], "source_documents": distribution(inputs),
            "stages": {name: {"policy_sha256": policy, "documents": distribution(ds), "sentences": distribution(ss)}
                       for (name, _, policy), ds, ss in zip(stages, selected_docs, selected_spans, strict=True)},
            "ten_largest_selected_sites": largest, "requested_hostname_detail": hostname_detail}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", action="append", nargs=2, metavar=("LABEL", "DIRECTORY"), required=True)
    parser.add_argument("--shards", help="Half-open range. By default one group from each of all 175 shards")
    parser.add_argument("--host-detail", action="append", default=[], metavar="DOMAIN",
                        help="Report anonymous hostname counts within a named coarse site")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = assess(args.selection, _shard_range(args.shards, len(source.shards())), args.workers, args.host_detail)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    manifest._publish(args.output, manifest.canonical(result) + b"\n")
