"""Independent source and inventory checks for the confirmed locality campaign in final QA."""
from collections import Counter, defaultdict

import selection_manifest as manifest
import source_snapshot as source

REASONS = ("localized_introduction", "repeated_later_promotion")


def verified_omissions(mask_dir, precision, precision_hash, final, proof, boundary, expected_overlap, *, inventory=None):
    import audit_final_selection as audit
    import locality_mask
    import tutoring_reuse

    if inventory is None:
        inventory = manifest._inventory(precision, precision_hash, False)
    if locality_mask.verify(mask_dir, precision, precision_hash, inventory) != proof:
        raise ValueError("Locality evidence differs from the final policy")
    _, final_hash = audit.policy(final)
    actual = set()
    candidates = defaultdict(list)
    expected_reasons = {}
    row_shards = {}
    overlap = []
    catalog = source.shards()
    if len(proof["shard_summaries"]) != len(catalog) or len(expected_overlap) != len(catalog):
        raise ValueError("Incomplete locality proof or overlap geometry")
    for shard, receipt in zip(catalog, proof["shard_summaries"], strict=True):
        shard_hits = set()
        with (locality_mask.open_shard(mask_dir, shard.number, proof=proof) as mask,
              manifest.ShardManifest(precision, shard, precision_hash, readonly=True) as before,
              manifest.ShardManifest(final, shard, final_hash, readonly=True) as after):
            if mask.receipt != receipt:
                raise ValueError("Locality shard receipt differs from the verified proof")
            for number in mask.nonempty_groups():
                group, original = audit.block(before, number)
                ordinals = mask.for_group(number, original)
                if (not ordinals or any(type(i) is not int or not 0 <= i < len(original) for i in ordinals)):
                    raise ValueError("Locality mask contains invalid original ordinals")
                removed = {original[i] for i in ordinals}
                out_group, kept = audit.block(after, number)
                if group != out_group or not removed.isdisjoint(kept):
                    raise ValueError("Locality omission conflicts with the assembled inventory")
                shard_hits.update(removed)
                rows = {e.row for e in removed}
                for e in original:
                    if e.row in rows:
                        candidates[e.row].append(e)
                        row_shards[e.row] = shard.number
        if len(shard_hits) != receipt["matched_occurrences"]:
            raise ValueError("Locality omission count differs from the precision shard")
        expected_reasons[shard.number] = Counter({name: receipt[name] for name in REASONS})
        overlap.append(len(shard_hits & boundary))
        actual.update(shard_hits)
    if overlap != expected_overlap:
        raise ValueError("Measured locality and boundary overlap differs from the assembled policy")

    records = audit.load_spans(set(candidates)) if candidates else {}
    if set(records) != set(candidates):
        raise ValueError("Original source omitted a corroborated campaign document")
    matched = set()
    reasons = defaultdict(Counter)
    rules = tutoring_reuse.load_registry()
    for row, entries in candidates.items():
        record = records[row]
        direct = tutoring_reuse.matched_spans(record, rules)
        for e in entries:
            try:
                e.recover(record["text"])
            except ValueError:
                raise ValueError("Locality audit source differs from the verified occurrence") from None
            reason = direct.get((e.start, e.end))
            if reason is not None:
                if reason not in REASONS:
                    raise ValueError("Unknown locality omission reason")
                matched.add(e)
                reasons[row_shards[row]][reason] += 1
    if actual != matched or any(counts != reasons[n] for n, counts in expected_reasons.items()):
        raise ValueError("Exact original locality evidence differs from the saved q5 mask")
    return actual


def draw(gross, boundary, historical, seed, *, limit=36):
    import audit_final_selection as audit
    import tutoring_reuse

    net = gross - boundary
    known_gross = {e for e in gross if tutoring_reuse.reviewed_public_row(e.row)}
    previously_reviewed = known_gross & net
    other_reserved = {e for e in net - previously_reviewed if e.row in historical}
    fresh = sorted(net - previously_reviewed - other_reserved, key=lambda e: (e.row, e.start, e.end))
    members = audit.random_draw(fresh, limit, seed)
    counts = {"gross_omitted": len(gross), "already_removed_by_boundary": len(gross & boundary),
              "prior_campaign_in_gross_occurrences": len(known_gross),
              "prior_campaign_in_boundary_overlap": len(known_gross & boundary),
              "net_locality_omitted": len(net), "known_prior_campaign_occurrences": len(previously_reviewed),
              "known_prior_campaign_documents": len({e.row for e in previously_reviewed}),
              "other_prior_or_reserved_occurrences": len(other_reserved),
              "other_prior_or_reserved_documents": len({e.row for e in other_reserved}),
              "fresh_eligible_occurrences": len(fresh), "fresh_eligible_documents": len({e.row for e in fresh}),
              "drawn": len(members), "exhaustive_fresh_panel": len(members) == len(fresh), "draw_seed": seed}
    return members, counts
