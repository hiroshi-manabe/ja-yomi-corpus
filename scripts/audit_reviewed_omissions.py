"""Replay two previously reviewed omissions separately from the fresh contextual audit."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import precision_preflight as preflight
import selection_manifest as manifest
import source_snapshot as source


FIELD = "prior_reviewed_occurrence_omissions"
EVIDENCE_SHA256 = "3efd9cb64be825171372023531c62a1b817fe768de1114af605a7f97295ba049"
REFERENCE_SHA256 = "ce0ac584ea3de358cbca4a62f34f4b8caf27b8100ac021c6f2fa752ed6b28f4c"
REREAD_SHA256 = "83145aa550b607eda49d4be2065a5e58e3be782ecabfb97ab2e580aee86fbccd"
DOCS = Path(__file__).resolve().parents[1] / "docs"


def reference():
    data = json.loads((DOCS / "precision-production-preflight.json").read_bytes())
    if preflight.fingerprint(data) != REFERENCE_SHA256:
        raise ValueError("The original preflight receipt differs")
    return data


def checked_evidence(settings):
    evidence = settings["reviewed_omissions"]
    if (preflight.fingerprint(evidence) != EVIDENCE_SHA256 or settings.get("reviewed_omissions_sha256") != EVIDENCE_SHA256
            or settings.get("base_policy") != evidence["precision_policy_sha256"]):
        raise ValueError("Previously reviewed omissions do not match the two approved commitments")
    return evidence


def commitment(entry):
    return (entry.digest.hex(), hashlib.sha256(entry.sentence_id.encode("utf-8")).hexdigest())


def original_targets(state, evidence, original):
    preflight.verify_aggregate(state, original)
    meta, drawn, contexts = state
    if (evidence["review_frame_sha256"] != meta["frame_sha256"] or evidence["source_revision"] != meta["source_revision"]
            or evidence["precision_policy_sha256"] != meta["child_policy"]):
        raise ValueError("Reviewed omissions belong to a different preflight")
    wanted = {(item["surface_blake2b128"], item["sentence_id_sha256"]) for item in evidence["entries"]}
    targets = set()
    for row, index in drawn["retained"]:
        parts, hidden = contexts[row]
        part = parts[index]
        entry = manifest.Entry(row, part.start, part.end, manifest.text_digest(part.text))
        if commitment(entry) in wanted:
            if index in hidden:
                raise ValueError("Previously reviewed occurrence fails the current privacy check")
            targets.add(entry)
    if len(targets) != len(wanted) or len({entry.row for entry in targets}) != len(targets):
        raise ValueError("Expected distinct, visible occurrences in the original retained draw")
    return targets


def check_priors_and_holdings(precision, final, original_inventory, targets, historical, mask_omissions, approvals):
    """Verify each original occurrence and count its surface across all inputs to the repetition cap."""
    import audit_final_selection as audit
    q5_settings, q5_policy = audit.policy(precision)
    _, final_policy = audit.policy(final)
    digests = {entry.digest for entry in targets}
    if targets & mask_omissions or any(bytes.fromhex(item["digest"]) in digests for item in approvals):
        raise ValueError("An earlier mask or a supplement overlaps a reviewed omission")
    counts = Counter()
    fixed = set()
    matched_shards = []
    absent = set()
    for shard, saved in zip(source.shards(), original_inventory["shards"], strict=True):
        sampled = preflight.selected_groups(shard, q5_settings)
        n = scanned = 0
        with (manifest.ShardManifest(precision, shard, q5_policy, readonly=True) as old,
              manifest.ShardManifest(final, shard, final_policy, readonly=True) as new):
            for group, entries, _ in old.blocks():
                hits = [e for e in entries if e.digest in digests]
                counts.update(e.digest for e in hits)
                scanned += len(entries)
                if group.number not in sampled:
                    continue
                rows = preflight.document_frame(shard.number, group)
                fixed.update(rows)
                here = targets.intersection(hits)
                if not here:
                    continue
                other, kept = audit.block(new, group.number)
                retained_positions = {(e.row, e.start, e.end) for e in kept}
                if (other != group or any(e.row not in rows or (e.row,e.start,e.end) in retained_positions for e in here)):
                    raise ValueError("Prior reviewed occurrence was retained or belongs outside the preflight frame")
                absent.update(here)
                n += len(here)
        if shard.number != saved["number"] or scanned != saved["sentences"]:
            raise ValueError("Reviewed omission census differs from the verified precision inventory")
        matched_shards.append(n)
    if absent != targets or counts != {digest: 1 for digest in digests}:
        raise ValueError("Could not confirm that the original masks and repetition cap would have kept each target")
    if not fixed.issubset(historical) or not {e.row for e in targets}.issubset(fixed):
        raise ValueError("Previously reviewed source rows remain eligible for the fresh review")
    return fixed, matched_shards


def expected_summary(settings, original):
    evidence = checked_evidence(settings)
    n = len(evidence["entries"])
    reread = json.loads((DOCS / "preflight-sentence-fluency.json").read_bytes())
    if (preflight.fingerprint(reread) != REREAD_SHA256 or reread["frame_sha256"] != original["frame_sha256"]
            or reread["consensus_verdicts"]["retained"]["both_malformed"] != n):
        raise ValueError("Prior blinded consensus differs from its sealed report")
    return {"evidence_sha256": EVIDENCE_SHA256, "review_frame_sha256": original["frame_sha256"],
            "sealed_reread_report_sha256": REREAD_SHA256,
            "original_retained_draw_sha256": original["panels"]["retained"]["whole_draw_sha256"],
            "preflight_reserved_documents": original["counts"]["source_rows"],
            "matched_original_retained": n, "distinct_target_documents": n, "overlap_with_earlier_masks": 0,
            "singleton_surfaces_before_repetition_cap": n, "assembled_absent": n,
            "matched_by_shard_sha256": preflight.fingerprint(settings["reviewed_omissions_by_shard"])}


def verify_live(polished, precision, final, settings, inventory, historical, mask_omissions, approvals):
    original = reference()
    state = preflight.prepare(polished, precision)
    targets = original_targets(state, checked_evidence(settings), original)
    del state
    fixed, counts = check_priors_and_holdings(precision, final, inventory, targets, historical, mask_omissions, approvals)
    if (preflight.fingerprint(sorted(fixed)) != original["frame_sha256"]
            or preflight.fingerprint(counts) != preflight.fingerprint(settings["reviewed_omissions_by_shard"])):
        raise ValueError("Prior review geometry or observed omission counts differ from the assembled policy")
    return expected_summary(settings, original)


def verify_portable(settings, assembly, context):
    """Check the separate, source-free historical result against the actual assembly receipt."""
    if "reviewed_omissions" not in settings:
        if FIELD in context:
            raise ValueError("Unexpected prior reviewed omissions for this selection")
        return
    original = reference()
    expected = expected_summary(settings, original)
    counts = settings["reviewed_omissions_by_shard"]
    n = expected["matched_original_retained"]
    if (type(counts) is not list or len(counts) != len(source.shards())
            or any(type(i) is not int or i < 0 for i in counts) or sum(counts) != n
            or context.get("precision_policy_sha256") != settings["base_policy"]
            or not context.get("global_retained_draw") or not context.get("prior_source_rows_sha256")
            or FIELD in context["panels"] or "reviewed_omissions" in context["panels"]
            or assembly.get("reviewed_omissions_sha256") != EVIDENCE_SHA256
            or type(assembly.get("reviewed_occurrences_excluded")) is not int or assembly["reviewed_occurrences_excluded"] != n
            or preflight.fingerprint(context.get(FIELD)) != preflight.fingerprint(expected)):
        raise ValueError("Missing or inconsistent historical verification of the reviewed omissions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("polished", type=Path)
    parser.add_argument("precision", type=Path)
    parser.add_argument("--private-rereads", type=Path, help="Independently verify both sealed verdict lists when available")
    args = parser.parse_args()
    evidence = json.loads((DOCS / "reviewed-malformed-omissions.json").read_bytes())
    if preflight.fingerprint(evidence) != EVIDENCE_SHA256:
        raise ValueError("Unexpected reviewed omission evidence")
    state = preflight.prepare(args.polished, args.precision)
    targets = original_targets(state, evidence, reference())
    if args.private_rereads:
        import blind_selection_review as blind
        from preflight_sentence_fluency import locked_ratings
        failures = []
        _, chosen, contexts = state
        for reader in locked_ratings(args.private_rereads):
            order = blind.ordered_positions(chosen, reader["seed"])
            positions = {pos for (arm, _, pos), code in zip(order, reader["codes"], strict=True)
                         if arm == "retained" and blind.CODES[code] == "malformed"}
            failures.append(positions)
        agreement = set()
        for row, index in set.intersection(*failures):
            part = contexts[row][0][index]
            agreement.add(manifest.Entry(row,part.start,part.end,manifest.text_digest(part.text)))
        if agreement != targets:
            raise ValueError("Sealed joint judgments do not match the two originally reviewed occurrences")
    print(json.dumps({"original_retained_verified": len(targets), "evidence_sha256": EVIDENCE_SHA256,
                      "private_rereads_checked": bool(args.private_rereads)}, sort_keys=True))


if __name__ == "__main__":
    main()
