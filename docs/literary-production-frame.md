# Published fiction platforms in the production selection

The complete production frame contained **1,822 documents with recognized literary reader, work or publisher URLs** across 1,239 of its 6,349 groups. All 175 shards participated, covering 6,347,929 original source documents. Kakuyomu supplied 1,156 matching documents and Hoshizora Bunko 147. No URL in this frame matched the Novel18 patterns or the mapped specialist domains. Literary works on general platforms can cover any subject or age rating. [Full-frame counts and source identity](literary-production-baseline.json)

| Recognized URL | Full-frame source documents | Source documents in first six shards | Documents retained in those six | Retained sentence occurrences |
| --- | ---: | ---: | ---: | ---: |
| Kakuyomu episode (カクヨム) | 1,156 | 28 | 16 | 43 |
| Hameln reader | 305 | 8 | 3 | 8 |
| Everystar reader (エブリスタ) | 203 | 4 | 3 | 9 |
| Hoshizora Bunko work (星空文庫) | 147 | 7 | 3 | 7 |
| AlphaPolis episode | 11 | 1 | 0 | 0 |
| All other mapped paths or domains | 0 | 0 | 0 | 0 |
| **Total** | **1,822** | **48** | **25** | **67** |

The last three columns compare the same 264,000 documents on the first six completed precision-stage shards. Those 264 groups preceded the global limit on repeated surfaces. The complete assembled inventory will give the final counts. A document is one original FineWeb2 row. Repeated captures of a work may count more than once. The URL counts cannot determine how many retained sentences are narrative body text or are intended for adults. [Six-shard comparison](literary-precision-six-shards.json) · [First-shard cross-check](literary-production-shard-000.json)

The Kakuyomu publisher page has an episode heading and body under `/works/{number}/episodes/{number}`. Its work landing page has a separate path. Hoshizora publishes a work under a single numeric path, with its author, synopsis and body on the same page. The added URL patterns identify these page types independently of genre and age rating. The earlier 350,000-document study retains its original classifier. [Kakuyomu episode](https://kakuyomu.jp/works/2912051602642898150/episodes/2912051602642920173) · [Hoshizora work](https://slib.net/90053) · [Earlier chapter search](literary-chapter-search.md)

The production baseline covers 6,349 declared source groups across all 175 shards of pinned FineWeb2 Japanese. It uses the same expanded patterns for the baseline and the final count. Some legacy patterns identify specific reader or text-file paths, whereas the specialist-domain pattern identifies any page on an included site. Work landing pages, author notes and reader interfaces can therefore match. The baseline reads only the URL column. Each private shard checkpoint contains aggregate counts and the group numbers needed to revisit its matches. [Current recognizer and replay](../scripts/chapter_frame.py)

One independently reviewed web supplement with a fictional ballroom scene came from a Kakuyomu episode. Its group belongs to the original frame. The final join therefore counts this approved addition with the other accepted in-frame occurrences. The source review establishes fictional content for that passage; its adult-fiction status is unverified. [Whole-source review](genre-supplements.json)

Run the following in the pinned selection environment. For a bounded check add `--shards 0:1` to both commands. The second command can use the completed precision candidate for a provisional comparison, or the assembled directory for the final occurrence counts.

```sh
python -B scripts/chapter_frame.py "$PRECISION_DIR/policy.json" "$PRIVATE_CHAPTER_CACHE" \
  --workers 3 --output "$REPORTS/production-frame.json"
python -B scripts/chapter_frame.py "$PRECISION_DIR/policy.json" "$PRIVATE_CHAPTER_CACHE" \
  --selection "$FINAL_DIR" --workers 3 --output "$REPORTS/final-chapter-counts.json"
```

For the final comparison, the program verifies each complete selection shard, then rereads only URL groups with a baseline match. A page with multiple selected sentences counts once under documents and contributes all its occurrences under sentences. Both reports carry the source and frame fingerprints. The reconciled report also binds the ordered selection shard hashes. Counts apply to the original production frame. The approved web additions outside that frame and the three externally published works have separate provenance. [Counting and replay](../scripts/chapter_frame.py)

### What the upstream URL filter can explain

FineWeb2 applied an adult-content URL filter before extracting article text. The baseline for this project consequently measures the published FineWeb2 snapshot, after that upstream decision. [FineWeb2 paper, section 4.1](https://arxiv.org/html/2506.20920v1#S4.SS1) · [Published processing order](https://github.com/huggingface/fineweb-2/blob/7ee60b3693872b2fde3a6cfbd2cf2b24fbbc5f48/fineweb-2-pipeline.py#L43-L49)

We checked five specific hostnames in two versioned DataTrove filter archives. The hosts were `slib.net`, `kakuyomu.jp`, `syosetu.com`, `novel18.syosetu.com` and `ncode.syosetu.com`. The July 2023 and December 2024 lists each yielded zero exact domain entries and zero listed URLs on those hosts. Their word rules also gave zero hits on the five bare hostnames. Individual URL paths can trigger a word rule. Explaining the absence of a particular work would require evidence of its crawl and its disposition during processing. [July 2023 archive](https://github.com/huggingface/datatrove/blob/9a88bebc86a554f8521faa70b12ad4fa0c227537/src/datatrove/assets/url_filterblacklists.tar.gz) · [December 2024 archive](https://github.com/huggingface/datatrove/blob/842775976f1b16e296bdfed425b37f3df83af94e/src/datatrove/assets/url_filterblacklistsv0_3_0.tar.gz) · [Matching rules](https://github.com/huggingface/datatrove/blob/842775976f1b16e296bdfed425b37f3df83af94e/src/datatrove/pipeline/filters/url_filter.py#L80-L132)

The first 20 shards also have a work-level rating check. It distinguishes Kakuyomu’s sexual-content notice from an adult category and compares missing Hoshizora ratings with the publisher and dated copies of the same stories. [Work ratings in the fixed 880,000-page frame](literary-ratings-first20.md)
