# Read the current FineWeb2 sample in context

The sample contains 20 retained sentences and 12 omitted fragments with their complete available neighbors. The Japanese is in the private local file `~/Library/Application Support/ja-yomi-corpus/representative-sample-v2/sample.md`. A sibling `sample.json` has the same material. Entries appear in the order used for the blind quality review. The [portable manifest](representative-filter-sample-v2.json) records decisions and checksums.

A fixed draw selected 48 original pages from each of 12 source groups. The selector retained 397 of the 23,923 fragments on these 576 pages. The two review panels drew from the 397 retained and 23,526 omitted fragments, covered all 12 groups in each panel, and included 32 distinct source pages. Both draws included the original neighbors regardless of subject matter. One AI reviewer judged the writing and boundaries before seeing which fragments the selector kept. These judgments describe text quality. The personal-disclosure decision belongs to the later [reading-annotation workflow](reading-and-review.md#sensitive-disclosures-at-annotation-time).

| Filter decision | Reviewed | Usable in context | Other observations |
| --- | ---: | ---: | --- |
| Retained | 20 | 19 | One webpage prompt |
| Omitted | 12 | 6 | Two boundary problems, two pieces of interface text and two non-sentences |

The fixed group quotas and small panels limit what the ratings say about corpus-wide quality. The earlier [56-example review](representative-filter-sample.md) used a different policy and different pages.

## Rebuild the local reading copy

The reader needs the pinned source-access libraries and the public source groups. Model weights are only needed to rerun selection. Use the [environment setup](reproduce-selection.md#prepare-the-environment), then run the following from the repository root.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
py="$state/runtime/selection-py311/bin/python"
sample="$state/representative-sample-v2"
"$py" -B scripts/read_filter_sample.py \
  --output "$sample/sample.json" --markdown "$sample/sample.md"
```

To verify the original draw as well, run the following command after building the local JSON. It recomputes the sampling decisions on the original pages, then checks the stored review labels and neighboring text. [Reader](../scripts/read_filter_sample.py) · [Selection and blind review](../scripts/representative_filter_sample.py)

```sh
"$py" -B scripts/representative_filter_sample.py \
  --models "$state/models" --local "$sample/sample.json" --verify
```
