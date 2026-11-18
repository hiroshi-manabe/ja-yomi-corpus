"""Apply updated privacy and reviewed spam evidence to completed source-shard selections."""

import argparse
import hashlib
import json
import platform
import re
import time
import unicodedata
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import body_length
import passage_methods
import privacy_context
import selection_manifest as manifest
import source_snapshot as source


# Five documents from the same source put unrelated lenders and municipalities
# in the same grammatical slots. Restrict this signal to that source and layout.
LENDING_HOST_SHA256 = "1c6126989aa7b61d006f6597525ed7f5a64bd8ca210af5757c815652e14f13af"
CREDIT_TERMS = re.compile(r"キャッ?シング|カードローン|即日融資|金融|銀行系|ローン")
QUOTE_LINE = re.compile(r"(?m)^\s*>")


def reviewed_campaign(url, parts, hidden):
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    if hashlib.sha256(host.encode()).hexdigest() != LENDING_HOST_SHA256:
        return False
    visible = [p.text for i, p in enumerate(parts) if i not in hidden]
    return (any(QUOTE_LINE.match(s) for s in visible)
            and sum(bool(CREDIT_TERMS.search(s)) for s in visible) >= 3)


@lru_cache(maxsize=1)
def load_matcher(directory):
    from campaign_matcher import CampaignMatcher
    return CampaignMatcher(directory)


REVIEWED_SPAM_FILE = Path(__file__).with_name("reviewed_spam_sha256.json")


@lru_cache(maxsize=1)
def reviewed_spam_digests():
    evidence = json.loads(REVIEWED_SPAM_FILE.read_bytes())
    hashes = evidence["whole_source_sha256"]
    if (evidence["source_revision"] != source.REVISION or not hashes
            or hashes != sorted(set(hashes)) or any(not re.fullmatch(r"[a-f0-9]{64}", h) for h in hashes)):
        raise ValueError("Reviewed source fingerprints do not match the declared source")
    return frozenset(hashes)


def reviewed_spam(text):
    return hashlib.sha256(text.encode()).hexdigest() in reviewed_spam_digests()


def final_source_hold(text):
    from encoding_quality import document_signal
    from personal_source_review import needs_personal_source_review
    from youth_source_review import needs_youth_privacy_review
    if needs_personal_source_review(text) or needs_youth_privacy_review(text):
        return "privacy"
    if reviewed_spam(text) or document_signal(text):
        return "quality"
    return None


def choose(record, entries, *, qualify=False, model_directory=None, final_checks=False):
    """Return a subset of the base entries. No text or suspected private locations are logged."""
    text = record["text"]
    for entry in entries:
        entry.recover(text)
    if qualify:
        from source_qualification import qualifies_source
        if not qualifies_source(text):
            return []
    if final_checks and final_source_hold(text):
        return []
    parts = list(passage_methods.source_fragments(text))
    positions = {(p.start, p.end) for p in parts}
    if any((e.start, e.end) not in positions for e in entries):
        raise ValueError("Original selection no longer matches fragment boundaries")
    hidden = privacy_context.withheld_fragment_indices(text, parts)
    if len(hidden) == len(parts) or reviewed_campaign(record["url"], parts, hidden):
        return []
    if model_directory is not None and load_matcher(model_directory).matches(text):
        return []
    if final_checks:
        import surface_polish
        reasons = surface_polish.reasons(text, parts, hidden)
        hidden = set(hidden) | {i for i, hits in reasons.items() if hits & surface_polish.SELECTED_REASONS}
    if not hidden:
        return entries
    # Withheld material cannot supply evidence for keeping a neighboring sentence.
    blocked = {(parts[i].start, parts[i].end) for i in hidden}
    parts, methods = body_length.evaluate_document(text, withheld_spans=blocked)
    allowed = {(parts[i].start, parts[i].end) for i in methods["guarded"]}
    return [e for e in entries if (e.start, e.end) in allowed]


def recipe(settings, *, qualify=False, model_directory=None, final_checks=False):
    import body_coherence, body_recovery, body_selection, fineweb_pilot, keyword_risk
    import kanji_pair_pilot, privacy_screen, prose_passages, strict_selection
    if settings.get("method") != "guarded" or settings.get("templates") != "none":
        raise ValueError("Refinement expects a guarded base with its declared rules")
    if settings["source"] != source.REVISION or settings["unicode"] != unicodedata.unidata_version:
        raise ValueError("Source revision or Unicode tables differ from the base")
    modules = (body_length, body_coherence, body_recovery, body_selection, fineweb_pilot,
               kanji_pair_pilot, keyword_risk, passage_methods, privacy_screen, prose_passages, strict_selection)
    hashes = {Path(m.__file__).name: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in modules}
    if any(settings["rule_files_sha256"].get(k) != v for k, v in hashes.items()):
        raise ValueError("Base boundary or body rules changed; intersection would need a full replay")
    result = {"method": "refine_guarded", "source": source.REVISION, "frame_recipe": settings["frame_recipe"],
            "base_policy": hashlib.sha256(manifest.canonical(settings)).hexdigest(),
            "implementation_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "privacy_context_sha256": hashlib.sha256(Path(privacy_context.__file__).read_bytes()).hexdigest(),
            "python": platform.python_version(), "unicode": unicodedata.unidata_version,
            "requires_quality_review": True}

    if qualify:
        import source_qualification
        result["source_qualification_sha256"] = hashlib.sha256(Path(source_qualification.__file__).read_bytes()).hexdigest()
    if model_directory is not None:
        import campaign_matcher, semantic_prefilter, semantic_spam_study, spun_text
        config = campaign_matcher.settings()
        for file, digest in (("tokenizer.json", config["tokenizer_sha256"]), ("model_int8.onnx", config["model_sha256"])):
            semantic_spam_study.checked(model_directory / file, digest)
        modules = (campaign_matcher, semantic_prefilter, semantic_spam_study, spun_text)
        config["rules_sha256"] = {Path(m.__file__).name:hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in modules}
        result["semantic_campaigns"] = config
    if final_checks:
        if not qualify:
            raise ValueError("Final checks require source qualification")
        reviewed_spam_digests()
        result["final_checks"] = final_recipe()
    return result


def final_recipe():
    import encoding_quality, personal_source_review, surface_polish, youth_source_review
    modules = (encoding_quality, personal_source_review, surface_polish, youth_source_review)
    return {
        "rules_sha256": {Path(m.__file__).name: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
                         for m in modules},
        "surface_reasons": sorted(surface_polish.SELECTED_REASONS),
        "reviewed_spam_file_sha256": hashlib.sha256(REVIEWED_SPAM_FILE.read_bytes()).hexdigest(),
    }


def checked_entries(reader, group, entries, *, qualify=False, model_directory=None, final_checks=False):
    by_row = defaultdict(list)
    for e in entries:
        by_row[e.row].append(e)
    result = []
    visited = 0
    for row, record in reader.rows(group.number, columns=("text", "url")):
        if row != group.first_row + visited:
            raise ValueError("Source rows out of order")
        visited += 1
        wanted = by_row.pop(row, None)
        if wanted:
            result.extend(choose(record, wanted, qualify=qualify, model_directory=model_directory, final_checks=final_checks))
    if by_row or visited != group.rows:
        raise ValueError("Source group incomplete during refinement")
    return result


def refine_shard(base, out, settings, policy, shard, qualify=False, model_directory=None, final_checks=False):
    base_digest = hashlib.sha256(manifest.canonical(settings)).hexdigest()
    frame = manifest.expected_frame(settings, shard)
    receipt_path = out / "provenance" / f"{shard.number:03d}.json"
    with manifest.ShardManifest(base, shard, base_digest, readonly=True) as src:
        origin = src.summary(frame=frame)
        with manifest.ShardManifest(out, shard, policy) as dst:
            if receipt_path.exists():
                result = json.loads(receipt_path.read_bytes())
                if result != {"base": origin, "refined": dst.summary(frame=frame)}:
                    raise ValueError("A completed refinement disagrees with its provenance")
                return result
            outside = []
            with source.open_shard(shard, read_ahead=0) as reader:
                for group, entries, _, phase in src.blocks(with_disposition=True):
                    if group != reader.groups[group.number]:
                        raise ValueError("Base geometry disagrees with the source")
                    if phase == "outside_frame":
                        outside.append(group)
                    elif not dst.has_group(group, expected="assessed"):
                        refined = checked_entries(reader, group, entries, qualify=qualify, model_directory=model_directory, final_checks=final_checks) if entries else []
                        dst.write_group(group, refined, visited_rows=group.rows)
            dst.mark_outside_frame(outside)
            result = {"base": origin, "refined": dst.summary(frame=frame)}
            manifest._publish(receipt_path, manifest.canonical(result) + b"\n")
            return result


def ready(base, base_digest, shard):
    handle = manifest.ShardManifest(base, shard, base_digest, readonly=True)
    if not handle.path.exists():
        return False
    with handle:
        return handle.db.execute("SELECT COUNT(*) FROM groups").fetchone() == (shard.groups,)


def refine(base, destination, *, workers=2, follow=False, qualify=False, model_directory=None, final_checks=False):
    if workers < 1 or base.resolve() == destination.resolve() or (destination / "freeze.json").exists():
        raise ValueError("Use a separate unfrozen destination and at least one worker")
    settings = json.loads((base / "policy.json").read_bytes())
    setup = recipe(settings, qualify=qualify, model_directory=model_directory, final_checks=final_checks)
    policy = manifest.initialize(destination, setup)
    manifest._publish(destination / "base-policy.json", manifest.canonical(settings) + b"\n")
    provenance = destination / "provenance"
    provenance.mkdir(exist_ok=True)
    catalog = source.shards()
    waiting = list(catalog)
    with ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext(None) as pool:
        while waiting:
            available = [s for s in waiting if ready(base, setup["base_policy"], s)]
            if available:
                args = [(base, destination, settings, policy, s, qualify, model_directory, final_checks) for s in available]
                jobs = [pool.submit(refine_shard, *a) for a in args] if pool else ()
                for i, s in enumerate(available):
                    result = jobs[i].result() if pool else refine_shard(*args[i])
                    waiting.remove(s)
                    print(json.dumps({"shard": s.number, "before": result["base"]["sentences"],
                                      "after": result["refined"]["sentences"]}), flush=True)
            if waiting:
                if not follow:
                    return {"state":"candidate", "policy_sha256": policy, "remaining_shards":len(waiting)}
                time.sleep(20)
    base_inventory = manifest._inventory(base, setup["base_policy"], False)
    inventory = manifest._inventory(destination, policy, False)
    result = {"state":"candidate", "policy_sha256":policy, "base_policy": setup["base_policy"],
              "base_inventory_sha256": hashlib.sha256(manifest.canonical(base_inventory)).hexdigest(),
              "inventory_sha256": hashlib.sha256(manifest.canonical(inventory)).hexdigest(),
              "base_sentences": base_inventory["sentences"], "sentences": inventory["sentences"],
              "shards": len(catalog)}
    manifest._publish(destination / "refinement.json", manifest.canonical(result) + b"\n")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--follow", action="store_true", help="Wait for each upstream shard to complete")
    p.add_argument("--qualify-sources", action="store_true", help="Omit ambiguous personal sources from automatic selection")
    p.add_argument("--semantic-model", type=Path, help="Directory with the pinned Japanese tokenizer and ONNX model")
    p.add_argument("--final-checks", action="store_true", help="Apply reviewed privacy and text-quality checks")
    args = p.parse_args()
    print(json.dumps(refine(args.base, args.destination, workers=args.workers, follow=args.follow,
                            qualify=args.qualify_sources, model_directory=args.semantic_model, final_checks=args.final_checks)))


if __name__ == "__main__":
    main()
