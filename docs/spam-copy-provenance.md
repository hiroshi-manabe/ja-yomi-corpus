# Cross-page copy detection and authorship audit

This trial checked whether local copy matching could identify stitched spam and whether affirmative authorship evidence could safely recover sentences from the existing FineWeb2 rejection pool.

The detector searches cached Japanese text for rare 22-character anchors. It verifies longer shared passages in source order and keeps the original text offsets. Automatic blocking requires two disjoint uncredited matches from different sites, or an uncredited match with a separate sales block. A single-source match is a review cue. The restoration rules recognize firsthand writing on individual blog permalinks, dated articles with a byline, and exact passages with a nearby source credit. Existing hard reasons and specialist findings veto restoration.

## Copy matching

The historical replay had 167,676 cached text-bearing reference rows. Neither exact nor partial matching linked any of 18 known spam pages to a cached source. Those pages included all four misses from the latest specialist confirmation draw.

The fresh trial used 171,122 text-bearing reference rows. Exact matching linked 19 of 3,000 candidate pages. Partial matching linked 28. Both produced the same one strong block. Manual review confirmed a fake catalog page with one copied block on curtain sizing and another on order confirmation and cancellation. A reproduced bookstore essay and a coherent repeated recruitment guide did not trigger the block. In the random audit, one confirmed spam page had shared passages, but the matches were insufficient for a block. Another sampled catalog combined product listings and museum writing while sharing overlapping copies with multiple sites. The overlap rule kept it at review level.

## Restoration

Two new disjoint scans covered 5,760 pages each and yielded 3,316 and 3,192 eligible baseline rejections. The 400-sentence random draw came from 366 connected source groups and excluded earlier review hosts and their connected peers. In this draw, 361 sentences were non-spam, 27 were confirmed spam, and 12 remained uncertain.

| Restoration policy | Non-spam restored | Confirmed spam restored | Uncertain restored |
| --- | ---: | ---: | ---: |
| Affirmative source evidence | 5 | 0 | 0 |
| Frozen conservative classifier with specialist and copy vetoes | 32 | 1 | 1 |
| Either route | 37 | 1 | 1 |

The classifier's spam leak was a generated shrine description. The authorship rule restored five sentences from four pages in the random draw, leaving 356 non-spam and 27 confirmed spam rejected. The dedicated authorship draw excluded earlier sources and sources already drawn at random. Its eligible pool yielded ten independent candidates, all assessed as non-spam. All ten were firsthand blog posts. The byline and credited-span rules had no cases in that draw.

An additional review sampled 120 distinct source groups selected by the classifier in the second scan, after excluding groups already reviewed in this trial. It found 112 usable non-spam occurrences, seven non-spam occurrences with sentence-quality problems such as a split line or a clear typo, one uncertain case, and zero confirmed spam. This extra sample does not erase the confirmed leak in the random audit. These audits cover rejections after the basic quality gates. A single reviewer assigned the labels.

The copy check and source restoration remain experimental. The copy check has too little observed coverage for a general veto, and source evidence alone is too narrow to approach the one-to-one target for remaining non-spam and spam. The experiment used local data and no paid API calls.

## Replay

Run `audit_spam_copy_provenance.py --help` for the frame and evidence inputs. Pass `--partial` for the partial-match settings. The scans, case draws, review notes, summary, and hash receipts are in the private `spam-copy-audit-20261120` audit directory.
