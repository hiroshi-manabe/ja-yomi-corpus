# Adult-fiction evidence in the first 20 production shards

Among 71 eligible Japanese FineWeb2 pages from two fiction publishers, **one Kakuyomu episode carried a sexual-content warning and zero pages supplied strong evidence of an adult-fiction work**. We therefore identified no new passage to review in context. The source-reviewed contemporary Hoshizora supplement remains an independently confirmed example. [Previously reviewed work and original edition](contemporary-literary-selection.md)

| Publisher and page type | Matched URLs | Reserved for QA or previously reviewed | Held by privacy checks | Eligible texts | Publisher-style sexual-content warning | Work-specific adult label |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Kakuyomu episode | 93 | 1 | 26 | 66 | 1 | 0 |
| Hoshizora numeric work page | 17 | 3 | 9 | 5 | 0 | 0 |

Kakuyomu uses the sexual-content self-rating to warn readers at approximately the R15 level. The wording on one extracted episode is consistent with that convention. It establishes neither an adult-fiction genre nor the ages of the protagonists. The five eligible Hoshizora texts contained **no recognizable copy of the publisher’s work-length metadata block**, where the checked reference edition places its adult rating. The publisher follow-up below resolves the classification of all five. [Kakuyomu’s publisher guidance](https://kakuyomu.jp/help/entry/edit_works) · [Verified Hoshizora edition](contemporary-literary-selection.md)

The fixed frame comprised 880 groups and 880,000 documents in shards 0 through 19. The saved expanded URL baseline had zero hits for mapped Novel18 reader/short-work paths and the listed adult-fiction specialist domains. The replay also checked the host of each recognized reader URL for an adult-platform alias. These statements cover the mapped publishers and paths. They leave alternate paths, unmapped publishers and the other 155 shards unmeasured. [Production URL frame and path definitions](literary-production-frame.md)

For each eligible text, the check distinguished a publisher-style work rating, an unattached age or genre term, shared navigation, a weaker warning and a possible narrative passage. The last signal required both sexual activity and desire terms within 350 characters. None of the 71 had an unattached adult term, shared adult notice or that combination. The lexicon cannot recognize every literary treatment of sexuality. None of the 35 privacy holds had a work-specific adult label in the aggregate-only check. The four reserved or previously reviewed pages did not enter the text analysis. The output contains counts and fingerprints only.

## The five Hoshizora works

For each of the five numeric URLs, we compared the archived FineWeb2 body with the underlying story in a publisher or archival edition. **All five were classified as fiction (小説); four carried 全年齢対象 and one carried 青年向け. None carried 成人向け.** This resolves the missing metadata for these five works. The strongest evidence available for each work on the verification pass was as follows.

| Closest verified evidence per distinct work | Works | 全年齢対象 | 青年向け |
| --- | ---: | ---: | ---: |
| Original Common Crawl response at the FineWeb2 timestamp | 2 | 2 | 0 |
| Independent dated capture of the same work | 2 | 1 | 1 |
| Matching edition at the publisher today | 1 | 1 | 0 |
| **Distinct works** | **5** | **4** | **1** |

The two original responses matched the FineWeb2 page URL, crawl date and source file and the Common Crawl index payload digest. The two independent captures were within 31 days and between 32 and 366 days of the FineWeb2 crawl. They establish the rating on their own capture dates. One additional work could be classified only from its current publisher edition. Four of five live URLs returned content and two supplied a verifiable current title, body and work-specific rating block. One of those two also had dated evidence. The matched editions with overlapping evidence agreed. Present-day availability of the archives can vary on replay.

We required the same publisher and numeric work path plus two distinct, non-overlapping normalized 24-character chapter excerpts, or one such excerpt and an exact normalized title appearing in the archived text. The current publisher delivered both title and chapter matches for its two verified editions. We read the age and genre tags solely from the work’s own metadata panel. The matched panels included short fiction with such subjects as fantasy, science fiction, comedy and mystery. An age category describes the work’s intended audience and does not certify every passage’s content. No case furnished evidence for a new adult-fiction supplement. The report stores no individual work IDs, titles, page addresses or story text.

To replay using the private production checkpoints and the pinned source, run the following in the selection environment.

```sh
python -B scripts/audit_literary_ratings.py "$HOME/Library/Application Support/ja-yomi-corpus"
python -B scripts/audit_literary_ratings.py "$HOME/Library/Application Support/ja-yomi-corpus" --publisher-check
```

FineWeb2 revision `af9c13333eb981300149d5ca60a8e9d659b276b9`, chapter plan `57520944113954fb6d6a2fae364740e7078a3fcf52f301f07be43bedcfcaef7b`, ordered baseline checkpoint digest `50717670ba264f0425a28bada5a868a1d3da676db3805c6d6671f93bc2d4c364`. The Hoshizora control uses archived HTML SHA-256 `27bf18ef6c3b7001310f8561b8a856a11735533502e8a5c3c6f5e5ab95a4b322`. Its own information box identifies the work as a short romance for adults. We verified the original bytes and flattened the four metadata items to test recovery of the rating.

The follow-up covers the remaining 155 shards and reports the result of reading the complete work behind its one verified adult rating. [Remaining Hoshizora work pages](hoshizora-work-search.md)
