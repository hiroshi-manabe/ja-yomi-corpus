# Direct boundary checks before the final repetition limit

The original rule detects a single physical break between a dependent Japanese phrase and its continuation. The selected center on the right is omitted if the immediate left and center are both visible under the pinned fragment privacy check. An exact preceding fragment of `こんにちは` is exempt. No text is normalized or repaired and the preceding fragment remains eligible in its own right. Protected supplements pass the same check against their original source context during assembly. [Validation](line-wrap-enriched-validation.md)

The bound profile has SHA-256 `2de73536f1dfe985cbfb997a11e0f2b41dbc6f7f6c20efb492107cc9758abb89`. It records the original direct rule, the decision and fast precheck, source segmentation and privacy code. A bounded production replay compared all 2,905 saved occurrences in six earlier diagnostic groups against literal segmentation and full privacy checks. One group had a real removal and five had none. Every ordinal agreed. [Parity receipt](line-wrap-mask-parity.json) · [Parity diagnostic](../scripts/check_line_wrap_mask_parity.py)

The following command uses one low-priority reader. Use a fresh private directory for this profile. Existing verified shards resume from their checkpoints.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
python="$state/runtime/selection-py311/bin/python"
nice -n 12 "$python" -B scripts/line_wrap_mask.py \
  "$state/candidate-05-precision/candidates" "$state/line-wrap-mask-v1" --follow --workers 1
```

`--limit 1` restricts an invocation to one new shard. Without `--follow`, the collector stops after checking currently completed q5 shards. `--replay` reopens pinned source bytes and compares independently recomputed ordinals with immutable checkpoints. At most two network readers are allowed. Source reads require a matching HTTP byte range and retry up to five times. After an exhausted retry, rerun the command. Earlier complete shards are verified locally. An interrupted shard restarts at its first assessed group. There is no persistent process lock. Temporary files from an abrupt termination are ignored, and completed checkpoints are published atomically. Competing identical publications agree; conflicting bytes stop the run.

Private `shard-NNN.json` files bind each group's exact encoded q5 block, count and zero-based omitted ordinals to the shard's logical hash and the rule profile. Keep these files in local private storage. A complete `proof.json` binds the entire q5 inventory, per-shard logical and mask hashes, group counts and selection totals. Assembly can publish this small proof. It contains no row identifiers, group-level decisions, excluded ordinals, URLs or passages. The original q5 database and its provenance can regenerate the private masks from the pinned source.

The read-only assembly API is `line_wrap_mask.verify(mask_dir, q5_root, q5_policy_sha, inventory)`. Its proof exposes aggregate totals under `groups`, `upstream`, `excluded` and `remaining`. Inside `open_shard(mask_dir, q5_root, shard, q5_policy_sha)`, `receipt` equals the corresponding public proof entry, `nonempty_groups()` supports private audit draws, and `for_group(group, original_q5_entries)` returns the surviving entries in original order after checking the entire input block. For an already available source context, `flags(parts, hidden, index, source_text)` computes the direct decision.

## Replay of the first completed production shard

A separate source replay reconstructed all original fragment boundaries and privacy decisions on the 44 assessed groups of shard 0. It compared the expected survivors with the actual saved mask in source order. All 22,350 occurrences across the 44,000 source documents agreed, including the 17 marked for omission. This checks the implementation and stored decisions. The blind reviews assess whether the underlying linguistic rule made good choices. [Production shard counts and checksums](line-wrap-production-shard-000.json)

```sh
python -B scripts/check_line_wrap_mask_parity.py "$PRECISION_DIR" --mask-directory "$MASK_DIR" \
  --shard 0 --output boundary-shard-000-replay.json
```
