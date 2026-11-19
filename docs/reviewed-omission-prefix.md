# Two reviewed omissions on the first six precision shards

Adding the two reviewed omissions changed 132,768 selected sentence occurrences to 132,766. Comparing the native assembly output entry by entry found exactly the two signed occurrences missing. All 33 other preflight sentences present in the baseline and all 32 approved additions in these shards survived. One of the 36 original preflight sentences was already absent from the baseline after earlier assembly checks. [Aggregate counts and input fingerprints](reviewed-omission-prefix.json) · [Signed review evidence](reviewed-malformed-omissions.json)

Both arms started from the same 133,210 precision occurrences across 264 assessed groups. The completed line-wrap masks excluded 121. The exact registered locality surface index found zero candidates across the full six-shard input. The program rechecked the 32 previously approved additions against their original sources and ran the native indexing pass and ordered selection pass for each arm. Both arms limited the same number of repeated surfaces (67) and omitted 353 excess copies. The cap of three applied across these six shards. The complete release has its own cap and inventory.

Run from the repository root with the production data and the interpreter used for selection. The check writes an aggregate receipt. Its temporary duplicate index and buckets are discarded at completion. [Prefix comparison program](../scripts/reviewed_omission_prefix.py)

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
py="$state/runtime/selection-py311/bin/python"
/usr/bin/nice -n 10 "$py" -B scripts/reviewed_omission_prefix.py \
    "$state" --output /tmp/reviewed-omission-prefix.json
```
