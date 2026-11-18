# Does excluding longer source documents reduce spam?

On 768 new FineWeb2 Japanese documents, all three length ceilings reduced the number of source documents and hostnames represented. The strictest ceiling retained 7 clear spam sentences in its random sample of 80. The same body policy without a ceiling retained 3 in 80. These counts give no reason to make a length ceiling a general selection requirement.

The 24 blocks of 32 original documents covered 715 distinct hostnames. The median source had 26 fragments and 745 characters. We counted source fragments before filtering, guarded both sides of quotes that continued into narration, and withheld list markers and incomplete subordinate clauses. Each policy then sampled at most three eligible sentences per source. The draws used common random ranks, yielding 129 distinct sentences across the four 80-sentence context reviews. No geographic condition was applied.

| Maximum original fragments | Eligible before cap | Selected after cap | Documents / hostnames | Median source fragments / characters | Usable in 80 | Spam | Boundary | Interface | Uncertain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Any | 1,250 | 578 | 267 / 251 | 30 / 884 | 70 | 3 | 3 | 0 | 4 |
| 35 | 462 | 321 | 158 / 145 | 19 / 613 | 68 | 7 | 0 | 0 | 5 |
| 50 | 595 | 415 | 204 / 190 | 24 / 680 | 65 | 6 | 0 | 2 | 7 |
| 80 | 742 | 471 | 227 / 213 | 26 / 762 | 67 | 4 | 2 | 2 | 5 |

The inspected samples covered 72, 68, 69 and 68 documents respectively, on 71, 63, 64 and 67 hostnames. Several obvious substitutions came from pages with just 9–18 original fragments. The pools overlap and the source documents were sampled in blocks. One assistant assigned the verdicts in context. The differences are descriptive and have substantial sampling uncertainty.

The capped pools contained 33, 16, 25 and 31 unpunctuated sentences respectively. The broadest pool included 223 spans from the informal route, 12 from the dialogue route and no spans from the specialist unpunctuated route. With the 35-fragment ceiling these counts fell to 107, 8 and 0. Of forms appearing on at least three source documents in the pool with no length ceiling, the 35-fragment pool covered 555/568 kanji types, 162/165 kanji pairs and 18/19 katakana runs. The 80-fragment pool covered 567, 165 and 18 respectively.

We also inspected one independently ranked long-source span per hostname on 36 hostnames. Of these, 31 were usable, two had boundary errors, one was spam, one was uncertain and one required privacy review. Exactly 29 verified spans added spelling types missing from the 35-fragment pool, adding 34 kanji, 79 kanji pairs and 25 katakana runs. These receipts identify only reviewed, guarded spans by source coordinates and digest. The measured supplementation is conditional on this small source frame.

The source, draw and cap seeds were 20261119461, 20261119462 and 2026111927. The source revision and review fingerprints are recorded with the results. [Results and receipts](body-length-holdout.json) · [Replay script](../scripts/body_length_study.py) · [Boundary guards and length grades](../scripts/body_length.py)
