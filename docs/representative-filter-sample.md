# Historical representative FineWeb2 sample

This page records the earlier privacy-screened selection. The [current contextual sample](representative-filter-sample-v2.md) draws directly from the original source pages.

The sample pairs the filter’s decision with a reviewer’s judgment of the Japanese in context. A sentence can be usable and still be left out because its document already supplied enough examples. An imperfect sentence can pass the filter. Both kinds of result are visible in the sample.

## What survived

We drew 768 previously unreviewed pages from twelve parts of FineWeb2 Japanese. The filter kept 353 sentence occurrences on those pages. Of those, 340 were eligible for display after screening the surrounding text. We drew and reviewed 56 examples across four groups. One AI reviewer saw the Japanese in shuffled order with neighboring text and assigned a verdict before seeing the filter decision. The ratings concern the wording and sentence boundaries. Reading annotation has its own benchmark.

Replaying the local filter on those same 768 complete pages counted **353 retained sentences out of 34,072 input fragments (1.04%)**. Input fragments include headings, menus and pieces split off by punctuation or a line break. **177 of the 768 pages (23.05%)** supplied at least one sentence. The initial passage checks passed 1,373 fragments (4.03%). The three-per-page limit then left 562, and subsequent quality checks reduced these to 353. These rates describe the sampled pages before screening excerpts for display.

Across all **400,138,563** pages of the pinned Japanese snapshot, a planning estimate is **about 195 million sentence occurrences before corpus-wide duplicate removal**. We scaled the saved counts in each shard by its total pages divided by its sampled pages. In the first 105 shards, 2,255,506 occurrences survived precision and line-break checks out of 2,551,498 polished occurrences. These shards project to 142.3 million. The remaining 70 project to 59.5 million at the polished stage. Assuming the same subsequent survival rate for those shards adds 52.6 million. The estimate includes the three-per-page limit. A simpler cross-check using 353 sentences per 768 pages gives 184 million. [Source population and sampled inventory](guarded-polished-frame.json)

The final count also depends on how often identical sentences recur across the whole dataset. In a six-shard trial the three-copy limit removed 353 of 133,119 eligible occurrences (0.27%). Its effect at full scale is unknown. [Six-shard duplicate counts](reviewed-omission-prefix.md)

| Decision | Reviewed | Judged usable | What the review found |
| --- | ---: | ---: | --- |
| Retained | 32 | 29 | One detached continuation, one garbled product specification and one possible advertising template |
| Dropped by the passage rules | 8 | 5 | One broken boundary and two fragments or non-sentences |
| Dropped by later quality checks | 8 | 6 | Two detached continuations |
| Left out by a sampling limit | 8 | 8 | All eight lost a place to the three-sentence limit for their page |

The retained examples include fiction dialogue (S21), an informal gaming comment ending in ｗ (S51), and a technical account using the initials VM (S50). A preceding question makes it clear why the retained S01 begins in mid-thought. The technical wording in S18 is garbled even with both neighbors present. S06 reads like a local used-car sales pitch. The sample supplied no verified place-substituted copy of it. All three are included so the reader can inspect the evidence.

Usable sentences also fell out. S34 gives a keyboard instruction without a final 。, and S54 is a complete sentence with an internal space. The first section of the local sample groups the 29 retained sentences judged usable. The later sections keep every reviewed disagreement and omission visible under its original decision.

For a physical line break that splits one sentence, an earlier sample has 終始笑顔の絶えない on one line and 楽しい卒業式でした on the next. The first line modifies the second. The same study found a complete farewell, 元気でね, among the unpunctuated lines that were dropped. [Passages in context](passage-comparison.md) · [Line-break rule and validation](line-wrap-validation.md)

## Open the original Japanese

On the project PC, open `~/Library/Application Support/ja-yomi-corpus/representative-sample/sample.md` to read the sentences. The sibling `sample.json` contains the same examples as UTF-8 records. Each includes the public source hostname, previous fragment, center, next fragment, selection stage and quality verdict. Neighboring fragments are clipped to 70 Unicode characters on each side. The center preserves the original sentence.

From another checkout, the command below reconstructs both files from the pinned FineWeb2 snapshot. Use Python 3.11 with `pyarrow==18.1.0` and `requests==2.34.2` installed. The reader requests byte ranges for twelve source groups, verifies each sample identity and its displayed context, and writes the reviewed examples locally. It requires no model weights, BCCWJ archive, cloud credentials or paid API. Run it from the repository root. [Reader](../scripts/historical_read_filter_sample.py) · [Reviewed sample manifest](representative-filter-sample.json)

```sh
python3 -B scripts/historical_read_filter_sample.py \
  --output ./local-sample/sample.json \
  --markdown ./local-sample/sample.md
```

Opening the saved files on this PC requires no download. A verified rebuild on a fresh installation read 128.49 MiB from the public dataset and reproduced all 56 records byte for byte. Selection and review made no paid model API calls and created no new cloud objects.

## Draw and interpretation

The sampling frame divides the 175 original Japanese training shards into twelve intervals. In each interval a fixed seed chooses a shard, one eligible source group and 64 previously unreviewed documents. The filter evaluates the 768 sampled pages. Source and context screening withholds suspected personal disclosures. The remaining pool is sampled separately by decision stage, spreading each draw across contributing shards. A reviewer judges the mixed centers with their original neighbors before seeing the filter decisions. [Bounded draw and review](../scripts/historical_representative_filter_sample.py) · [Filter](select-documents.md)

The draw covers the breadth of the source files. Some genres and uncommon spellings occur too rarely to appear in a sample of this size. The stage quotas and shard sampling affect the mixture, so pooling these examples would give a misleading estimate of either the retention rate or the corpus-wide error rate. Earlier studies measured [dialogue and expressive endings](expressive-ending-selection.md), [literary source coverage](literary-publisher-body-coverage.md) and [kanji-pair and katakana distributions](production-lexical-thinning.md).
