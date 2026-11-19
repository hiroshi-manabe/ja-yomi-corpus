# Replaying the contextual review of matched precision losses

Two independent readers judged whether a center was usable in its original context. Both accepted the same 23 of 24 removed centers and all 12 retained controls. On the remaining removed center one reader chose malformed and the other chose uncertain. [Aggregate verdicts and sample commitments](matched-precision-loss-context-first33.json)

The sampling population began with 67 distinct polished occurrences containing a registered technical, public-affairs or fiction expression that disappeared under the precision policy. The diagnostic used the original 33 groups, omitted the two groups whose losses had already been inspected, and omitted the group reserved for final rejection review. Only pages with zero precision selections, outside the historical review reservations and all 63 approved supplementary web pages, were considered. Both the line-wrap and locality review pools start from precision occurrences. A wholly omitted page cannot contribute a center to either pool. [Counterfactual and source population](matched-precision-fluency-losses-first33.json)

These checks left 56 occurrences. Whole-page qualification, privacy and withheld-fragment checks removed three. A display check removed one more window containing a potential locator or control character. The resulting 52 occurrences came from 40 pages on 38 coarse sites. Seed 20261120041 drew 24 occurrences without replacement from the original row and span order, giving 21 pages and 21 sites. Each rate applies to this eligible population. The eligible cue counts overlap when a single occurrence contains several expressions.

The blinding arm used 12 retained occurrences on ten pages from nine coarse sites. They were drawn from 19 eligible, similarly marked occurrences in nine predetermined groups of the earlier 6,912-row validation reservation. Every control page belonged to the actual final historical exclusion set. These controls could have been familiar to a reader. Their role was to conceal which centers production had retained. They do not estimate the quality of the wider retained selection.

## Run the sampler

Use the original completed guarded and polished inventories, the first 33 completed precision shards, the production Python environment, and sampler revision `1090492`. Start the following command in the repository root. It writes the aggregate eligibility proof before accepting readers and keeps each source window in memory. Use a fresh local directory with owner-only permissions.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
python="$state/runtime/selection-py311/bin/python"
private=$(mktemp -d /tmp/yomi-loss-context.XXXXXX)
/usr/bin/nice -n 10 "$python" -B scripts/review_matched_precision_losses.py \
    serve "$state" "$private" --eligibility "$private/eligibility.json" \
    --output "$private/ratings.json"
```

Pass the private directory to each reader. Reader 1 uses `reader1.sock` and reader 2 uses `reader2.sock`. Both see the same centers in different seeded orders, with up to two fragments before and after. The entire ordered commitment for each reader appears in `eligibility.json`. No arm label, URL or source identifier is shown. The client commands below go in a separate terminal. Set `private` to the directory the sampler created.

```sh
python="$HOME/Library/Application Support/ja-yomi-corpus/runtime/selection-py311/bin/python"
socket="$private/reader1.sock"
"$python" -B scripts/review_matched_precision_losses.py client "$socket" show 1 6
"$python" -B scripts/review_matched_precision_losses.py client "$socket" rate 1 "$codes"
```

`show START COUNT` returns up to eight neutral ranks. Set `codes` to one letter per displayed rank. The options are `u` usable, `s` spam, `b` boundary, `i` interface, `n` non-sentence, `m` malformed, `e` encoding, `q` uncertain and `p` privacy. Once all 36 ranks have been judged, each reader runs the same client with `lock` in place of `rate 1 "$codes"`. The sampler closes both sockets and publishes only aggregate verdict counts. [Sampler and protocol](../scripts/review_matched_precision_losses.py)
