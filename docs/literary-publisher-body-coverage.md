# Story text on four literary publishers in the polished selection

**842 documents on the four publishers contributed 2,245 polished sentence occurrences.** They account for 0.066% of the 3,402,114 polished web occurrences in the unsealed frame. This stage precedes precision filtering, the subsequent campaign and line-break checks, and the final identical-surface cap. A reader URL can contain navigation, work information and story text on the same page. [Counts and fingerprints](literary-publisher-body-coverage.json)

The original URL survey covered 6,347,929 documents in 6,349 groups across all 175 shards. The new join used 6,172,929 source documents after setting aside the 175 reserved QA groups. Of 1,239 groups with any recognized publication URL, 44 were reserved and 1,195 supplied the URL comparison. The original frame also contained 147 Hoshizora pages, covered by a separate work-level study. Repeat captures of a work can contribute more than once. [Production survey](literary-production-frame.md) · [Hoshizora work checks](hoshizora-work-search.md)

| Publisher | Full-frame matching documents | Matching documents outside sealed groups | Contributing polished documents | Polished occurrences |
| --- | ---: | ---: | ---: | ---: |
| Kakuyomu | 1,156 | 1,120 | 634 | 1,714 |
| Hameln | 305 | 289 | 129 | 371 |
| Éverystar | 203 | 190 | 76 | 156 |
| AlphaPolis | 11 | 11 | 3 | 4 |
| **Total** | **1,675** | **1,610** | **842** | **2,245** |

The source check reproduced all **92** sampled occurrences from **39** documents. All 39 passed the additional whole-source privacy check. The extracted pages had zero matches for the work-rating, sexual-content, R15 or adult-narrative signals in the existing check. The other 803 contributing documents were outside this source-text sample.

| Publisher | Sampled documents | Sampled occurrences | Current same-episode HTML available | HTTP 403 | Exact original Common Crawl record received / attempted |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kakuyomu | 12 | 35 | 0 | 12 | 0 / 2 |
| Hameln | 12 | 36 | 0 | 12 | 0 / 2 |
| Éverystar | 12 | 17 | 8 | 4 | 0 / 2 |
| AlphaPolis | 3 | 4 | 3 | 0 | 1 / 2 |

On the initial comparison, nine complete occurrences matched visible text in an unmarked part of a current page. Three more were too short for the matching threshold and two were absent. The initial checker recognized zero body matches and zero definite navigation matches. The exact historical AlphaPolis page yielded one unmarked match and one short occurrence. The 28 HTTP 403 responses leave 78 original occurrences unavailable for live markup comparison.

### Where the nine visible matches appeared

The follow-up reconstructed the same twelve Éverystar documents and all three AlphaPolis contributors from the pinned frame. Eight Éverystar pages and all three AlphaPolis pages returned readable HTML. A structure-only inspection located the Éverystar text inside five successive reader elements labeled viewer, main area, main body, body and content. On the inspected page, the application's serialized viewer data also contained the selected text in its novel-page body field. The AlphaPolis hit appeared inside nested comment and comment-author elements.

**Eight Éverystar occurrences from seven of the twelve sampled documents** each matched once inside an identified visible story-body paragraph or line on its original numbered reader route. All eight passed checks for the original episode and pagination, original offsets, full surface digest and whole-source privacy. The checker rejects a surface duplicated elsewhere on the page, separates paragraphs and line breaks, and excludes headings, notes, comments and interface controls from body evidence. Two further occurrences from accessible Éverystar pages were too short. The four inaccessible pages accounted for seven occurrences.

The AlphaPolis follow-up located **one occurrence in the comment area**, two absent occurrences and one short occurrence. That establishes zero body matches under this check for the four sampled AlphaPolis occurrences. The eight Éverystar matches establish current reader-body placement. Their original historical HTML remained unavailable in the bounded capture attempts. Neither structural placement nor the absence of rating cues identifies the story's subject or intended age group. [Aggregate counts and eight positive occurrence commitments](literary-publisher-structure-replay.json)

One **previously source-reviewed Kakuyomu sentence** provides independent evidence of fictional narration. We verified the approved occurrence against q4. The same document supplied three polished sentences and one of those three has this historical contextual confirmation. It also belongs to the 65 approved web supplement occurrences. Its positive SHA-256 commitment over the stable sentence ID is `40dd83bb3d6677bc0cfc79002f613c052ae467bd03ab629372d10a731fc7ec39`. It is separate evidence from the fixed publisher panel. [Prior literary review](genre-supplements.json)

## What counts as story text

Within each publisher the fixed ranking samples up to twelve contributing documents using their original source coordinates and seed `20261119967`. Every sampled center must reproduce its original offsets and digest from the pinned source. A whole-source privacy check precedes contact with a publisher. Verification requires the original publisher, episode path and pagination query, including after redirects.

A match requires at least twelve letters or digits, including kanji and kana, and the complete occurrence in an identified chapter-body element. The matcher disregards whitespace and ruby pronunciation markup. It checks explicit body elements and single unambiguous typed structured chapter text. Matches in navigation or another page region are counted separately. Missing text and unrecognized markup leave a passage unresolved. A current-body match establishes that the polished occurrence appears there today. On the first two eligible draws per publisher, a separate attempt requests the original Common Crawl record and accepts it only when the URL, capture time, file and payload digest agree.

Work-specific declarations, local narrative cues, R15 warnings and shared site notices use the earlier source-level rules. The latter two can appear with ordinary adult, youth or general-audience material. Establishing characters' ages, permission to relicense, or erotic subject matter requires separate evidence. [Rating checks](literary-ratings-first20.md)

## Replay

Run the following from the repository root with the project selection environment. The study uses the private completed polished inventory and existing verified URL checkpoints. It streams only URL columns for the aggregate count. A bounded sample then retrieves individual source documents and publisher pages for automatic comparison. Its output contains counts and aggregate digests. Publisher availability and editions can change between replays.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
python -B scripts/audit_publisher_coverage.py "$state" --workers 1 --output /tmp/publisher-coverage.json
python -B scripts/publisher_structure_replay.py "$state" --workers 2 --output /tmp/publisher-structure.json
```

The follow-up reads only the original unsealed hit groups needed for these two publishers. Its positive commitments are SHA-256 digests of ASCII-encoded FineWeb2 sentence IDs. They allow a later inventory to count the same occurrences offline. Only current-edition confirmations are present in this run.
