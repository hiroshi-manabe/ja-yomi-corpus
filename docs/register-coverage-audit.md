# What the sentence rules retain across Japanese web genres

The independent frame covers **4,200 FineWeb2 documents from all 175 Japanese training shards**. In the tested selection with a maximum of three sentences per document, the recovered-body rule kept intact dialogue, news, commercial writing, casual essays, technical instructions and public affairs on multiple sites. A strict maximum page length reduced publisher diversity. At 50 original fragments per page it removed every passage found through the fiction-host search, including verified narrative prose from unrelated fiction publishers. The contextual sample gave little indication of a quality gain from this additional cutoff. [Audit counts](register-audit.json) · [Reviewed witnesses](register-audit-labels.json)

## Selection quality on the same documents

One group was drawn independently from the candidate-01 frame in each shard, after removing the group used in the earlier all-shard survey. We drew 24 rows without replacement per group and excluded both earlier comparison frames. Every method saw the same original characters. Candidate-01 applies the keyword-screened passage rule and a cap of three. The body methods also use that cap and its production seed. The strict fragment baseline retained 127,165 spans in 4,182 documents. For each comparison we drew the same number of strict baseline spans per shard as the method produced. [Frame and sampling implementation](../scripts/register_audit.py)

For each arm, 44 spans were ranked independently of their text with shared random priorities. The assistant reviewed the union of the resulting samples in shuffled order, with nearby context and the method hidden. The quality columns count intact sentences, clear defects, uncertain cases and withheld contexts. Across the policy and length comparisons, 223 distinct web contexts received judgments. Overlapping arms share observations. These counts describe the audit frame, with substantial sampling uncertainty for rare genres.

| Rule | Candidate spans | Contributing sites | Intact / defect / uncertain / withheld | Equal-volume strict control |
| --- | ---: | ---: | ---: | ---: |
| Candidate-01 | 11,785 | 2,982 | 31 / 4 / 6 / 3 | 26 / 11 / 6 / 1 |
| Strict body context | 3,691 | 1,264 | 37 / 3 / 1 / 3 | 29 / 12 / 2 / 1 |
| Recovered body (v3) | 3,117 | 1,128 | 39 / 3 / 2 / 0 | 28 / 13 / 3 / 0 |

The three clear defects in the v3 panel were a diamond-prefixed shipping-list item, spoken words split from a following speech attribution, and malformed search-engine advice. The intact v3 sample included 14 personal passages, 14 explanatory or editorial passages, four instructional passages, two conversational passages, two commercial descriptions, one question or answer and two whose form remained unclear. Nine concerned a specialist topic, 13 concerned commerce and eight used an informal register. Subjects can overlap. On the 31 production shards with a committed audit group at the cross-check, **all 2,107 selected spans across 744 sampled documents** matched the live candidate-01 manifest in original coordinates and text digest. The further policy comparisons are simulations on the same pinned documents. [Production cross-check and policy counts](register-audit.json)

## What BCCWJ contributes

Applying the provisional weight of 0.5 to newspaper and white-paper sentence starts and 1 to the other four core registers gives 26.74% magazines, 20.73% books, 17.38% newspapers, 15.68% blogs, 13.26% Q&A and 6.20% government white papers. Eight randomly selected sentence neighborhoods per register were also reviewed with the source register hidden. All eight sampled white-paper neighborhoods were institutional reports. Four of eight newspaper neighborhoods read as factual news and two as editorial prose. Six of eight blog neighborhoods read as personal expression. Four of eight Q&A neighborhoods had a recognizable question or advice form. Two were withheld. Fiction appeared in both books and magazines. These checks illustrate the uncertainty of inferring publication register directly from a web sentence. The weighted reference describes the core under its original sentence boundaries. [BCCWJ provenance and weights](bccwj-and-benchmark.md) · [Reference and contextual judgments](register-audit.json)

## What a maximum page length costs

The comparison below caps page length using the original number of source fragments before filtering, including layout fragments. In 64 trials per cutoff we drew random subsets of v3 of the same size within every shard. Ranges show the middle 95% of these random draws, conditional on this frame. Sites are hostnames grouped by a coarse domain rule, so multiple blogs on one platform can count as one site. The defect comparison uses the separate fixed 44-span contextual samples for the cutoff and its matched v3 control.

| Maximum page length | Spans | Sites | Sites in equal-volume controls | Fiction-host spans / range in controls | Q&A-host spans / range in controls | Clear defects / matched control |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 35 fragments | 1,538 | 624 | 802–835 | 0 / 9–17 | 5 / 9–17 | 3 / 3 |
| 50 fragments | 1,936 | 774 | 909–941 | 0 / 10–18 | 16 / 17–23 | 3 / 3 |
| 80 fragments | 2,390 | 914 | 1,006–1,030 | 12 / 15–22 | 20 / 19–27 | 4 / 2 |

The search on fiction-oriented hostnames found 24 v3 spans on nine pages across six coarse sites before the page cutoff. It also found writers discussing their process and publishing diaries. Direct reading established actual fictional dialogue and narrative on several of the sites. At 50 fragments all 24 disappeared. At 80 fragments four sites still contributed. Q&A retained three sites under the 50-fragment rule and four in the full v3 pool. Answers about English grammar, questions about phone data and headphone sound, and back-and-forth between speakers were independently checked. This leaves a concrete reason to preserve selected long-page passages even in an aggressively reduced corpus. [Source-relative examples and quality labels](register-audit-labels.json)

Among written forms found in at least three v3 documents, five of 1,294 single kanji, 11 of 1,184 adjacent kanji pairs and five of 211 exact katakana runs disappeared at the 50-fragment cutoff. The median losses in equal-volume controls were seven, 21 and five. Individual losses included `赤字`, `市町`, `町村`, `アカウント`, `タップ` and `ダウンロード`. At 80 fragments the only losses in these three groups were `斎`, `視点` and `タップ`. The 50-fragment result also retained parenthesized laughter in 25 documents, compared with 33 in its fixed equal-volume control. These absences concern a finite sample. The site and fiction results show that similar aggregate spelling counts can mask a change in the kinds of writing selected. [Complete spelling and site results](register-audit.json)

## Supplement decisions

The initial six standalone spans were prepared for a selection that adopts the 50-fragment limit. They cover an academic event on the history of sex education, adult-game genre commentary, a game critic’s use of `官能小説`, two actual works of fiction from different publishers, and a repair technician’s unpunctuated circuit-board remark ending in `（笑）`. Each entry carries its original zero-based document row, half-open code-point offsets, 16-byte BLAKE2b digest and reason. All six passed the source-context privacy screen and contextual inspection. A larger witness file also records ordinary technical help, commerce, journalism, public affairs and Q&A from other sites. These additional witnesses establish presence across sites. [Assembly-ready additions](genre-supplements.json) · [Witness provenance and policy membership](register-audit-labels.json)

Across the 4,200 documents the specific v3 recovery route for unpunctuated technical lines produced 14 spans on 11 sites, of which nine survived the ordinary cap of three and five also survived the 50-fragment limit. Reading them exposed a cable-car itinerary and an unfinished relative clause among the matches. The set also included a genuine hardware-repair comment on a page with 53 fragments. Separately, informal technical explanation survived the 50-fragment limit on independent hobbyist sites covering address printing and audio repair.

A further independent search covered 24,000 rows from 48 random 500-row blocks. Four pages matched the adult-fiction search and the independently published game-criticism witness came from that search. The evidence establishes sexuality education and adult media commentary. The official-domain white-paper search found no match in those two frames.

A third draw of 64 blocks of 1,250 documents, with one earlier comparison row omitted, screened 79,999 additional documents. The search also recognized official white-paper directory names in source URLs. Seven government pages and 17 adult-fiction cue pages matched. Context review found actual white-paper chapters from two ministries. One describes coastal protection and habitat conservation. Another defines corporate arts patronage. An adult-fiction publisher supplied a nonexplicit first-person synopsis set at a comic-book fair. All three are complete sentences from separate sites, excluded by the tested v3 selection, and were added to the six proposed supplements. The synopsis supplies a narrative voice and publication context. A later 350,000-document survey investigated actual chapter pages and found no qualified adult-fiction body span among the matched URLs. Representative coverage of adult fiction remains unmeasured. [Nine proposed spans](genre-supplements.json) · [Chapter search](literary-chapter-search.md)

A separate review read each complete supplement document and checked the original document hash, publisher identity, sentence offsets, and privacy and qualification rules. The automatic source qualifier passed five. It withheld the academic event, manga essay, game review and adult-fiction synopsis. The full pages identify their material as public research, published criticism or a fictional plot. All four were approved as explicit source-specific exceptions. The nine decisions and page purposes are included in the supplement evidence. To recheck them, run the witness command below with `--verify-supplements docs/genre-supplements.json` in place of `--labels docs/register-audit-labels.json --verify-witnesses`. [Whole-source decisions](genre-supplements.json)

## Replay

To recheck the public witnesses alone, run the following from the repository root. The verifier fetches the relevant pinned rows, checks complete fragment boundaries, original-text digests, source sites and the privacy screen, and prints a count.

```sh
uv run --with pyarrow==18.1.0 --with requests==2.34.2 python -B scripts/register_audit.py \
  --labels docs/register-audit-labels.json --verify-witnesses
```

To repeat only the 79,999-document search, replace `--verify-witnesses` above with `--expanded-supplementary-search`. The command prints counts and the seeded block list.

To reproduce the full tables, supply the local licensed 2011 core table. The optional candidate directory enables the production cross-check and can contain additional committed groups on a later run. Source text stays transient. Individual labels and approved public witnesses are retained locally in the repository.

```sh
uv run --with pyarrow==18.1.0 --with requests==2.34.2 python -B scripts/register_audit.py \
  --bccwj-core "$BCCWJ_CORE" --labels docs/register-audit-labels.json \
  --include-supplementary-search --candidate-directory "$CANDIDATE_DIR" --output register-audit.json
```
