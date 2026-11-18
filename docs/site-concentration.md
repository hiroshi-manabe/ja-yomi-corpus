# How much of the selection comes from a few sites?

In 12,000 FineWeb2 pages, the ten largest domains supplied 20.34% of the source documents. They supplied 29.09% of the documents contributing to the precision selection and 28.12% of its 6,331 sentences, with the domains ranked separately in each column. Most of the increase in document share was already visible after the initial passage and per-page checks. The ten domains that contributed the most precision sentences supplied 2,409 of the 12,000 original pages (20.08%) when followed as a fixed set. [Counts and policy fingerprints](site-concentration-first12.json)

| Stage | Contributing pages | Distinct coarse domains | Top ten share of pages | Selected sentences | Top ten share of sentences |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original source | 12,000 | 7,213 | 20.34% | — | — |
| Guarded passage checks and per-page cap | 4,359 | 2,635 | 27.16% | 9,471 | 26.04% |
| Polished source and sentence checks | 3,376 | 2,066 | 27.81% | 7,072 | 26.68% |
| Precision checks | 3,025 | 1,830 | 29.09% | 6,331 | 28.12% |

The largest contributor was `fc2.com`. Its 580 precision sentences came from **281 distinct hostnames**. The largest single hostname supplied eight sentences. Second was `hatenablog.com`, with **420 sentences across 195 hostnames**, at most seven from one hostname. The two domains together rose from 11.33% of source pages to 15.80% of precision sentences. Both services host separate blogs. The counts measure hostname diversity; authorship and genre require additional evidence. For these two platforms, a blanket quota on the parent domain would thin hundreds of contributing hosts together. [FC2 Blog](https://blog.fc2.com/) · [Hatena’s explanation of blog subdomains](https://help.hatenablog.com/entry/register)

## The first pass across all 175 shards

In the predetermined group from each of the 175 shards, the ten largest domains supplied **14.43% of 175,000 source pages**. After guarded selection they supplied **18.01% of 59,261 contributing pages** and **17.05% of 128,167 selected sentences**. Concentration increased in the complete audit frame. The absolute shares were lower than the earlier twelve-shard result, where the corresponding sentence share was 26.04%. The first twelve shards therefore overstate the level measured over this broader frame. These are unweighted shares in the 175 selected groups. The full production frame has 6,349 groups. [All-shard audit counts](site-concentration-guarded-all-shards.json)

Among the guarded sentences, FC2 contributed 6,642 across 3,000 hostnames, with at most 60 from one hostname. Hatena Blog’s `hatenablog.com` contributed 5,644 across 2,446 hostnames, with at most 12 from one hostname. The final all-stage command below uses these same 175 source groups for the polished, precision and assembled selections.

## Population and replay

The comparison uses the same predetermined source group as the matched precision study on each of the first twelve shards. They were the earliest complete precision shards. Source totals count one page per original row. Selected documents count each contributing row once, even when it supplies multiple spans. Site grouping follows the existing lexical coverage report. Unknown hosts remain in the denominator and are counted separately. Every page here had a recognizable hostname. The stage-specific top ten can change as the filters change. The JSON also follows the same ten largest precision contributors back through all stages. The two named platforms were examined after their high ranks were observed.

The reader checks selected group payloads against their stored digests and original source geometry and reads only the URL column. The report contains counts without individual URLs or subdomains. The twelve-shard sample precedes the final boundary, campaign, supplementation and duplicate decisions. It describes this sample directly. Regional, temporal and subject-matter balance across the full inventory require other evidence. For the acceptance check, use the fixed group in all 175 shards and include the assembled web selection. The four external books and stories have separate source accounting.

```bash
"$py" -B scripts/site_concentration.py \
  --selection guarded "$base" --selection polished "$polished" --selection precision "$precise" \
  --host-detail fc2.com --host-detail hatenablog.com --shards 0:12 --output "$work/sites-first12.json"
"$py" -B scripts/site_concentration.py \
  --selection guarded "$base" --selection polished "$polished" --selection precision "$precise" \
  --selection assembled "$final" --host-detail fc2.com --host-detail hatenablog.com --output "$work/sites-final.json"
```

Use the directories and interpreter from the production recipe. The second command measures the sampled regular frame at each stage. Supplements from other source groups fall outside its denominator. [Production recipe](reproduce-selection.md) · [Matched marker comparison](matched-precision-coverage.md) · [Site comparison program](../scripts/site_concentration.py)
