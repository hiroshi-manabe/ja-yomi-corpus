# What survives a search for commercial vocabulary?

We replayed all 75,788 polished occurrences in the first three completed FineWeb2 shards, drawn from 35,789 documents. The adjusted BCCWJ core gives newspaper and white-paper occurrences half weight. Frequencies below are per 10,000 occurrences of the same kind in the shared reference vocabulary. These three shards provide an early comparison. The full frozen population has its own measurement.

| Surface | Adjusted BCCWJ | Selected web |
| --- | ---: | ---: |
| 商品 | 10.30 | 27.94 |
| 紹介 | 8.05 | 22.36 |
| 購入 | 7.30 | 29.46 |
| サイト | 43.86 | 196.83 |
| サービス | 106.77 | 181.86 |
| 東京 | 23.12 | 12.54 |

A separate contextual check drew two completed source groups from each of the first six polished shards. Of the 7,061 selected sentences in those groups, 241 contained a purchasing or introduction cue and 131 contained サイト or サービス. Independent random rankings supplied twelve sentences from each pool. One reviewer read the centers and their neighbors. Five questionable or commercial examples also received a wider source check.

| Pool | Clearly usable | Clear defects or directory boilerplate | Uncertain |
| --- | ---: | ---: | ---: |
| 商品, 紹介, 購入, お客様 or お客さま | 9 | 2 | 1 |
| サイト or サービス | 8 | 3 | 1 |

The first pool included a runner describing a purchase, an article on restaurant etiquette, an account of a book, a student introducing a department and a photo diary set in Hong Kong. Its two clear defects were poor grammar in a health-products explainer and an unnatural translation in a materials supplier’s trade-show report. The second pool included an alumni association announcement, software commentary, a cartoonist’s reminiscence, a theatre portal and festival instructions. A stock-photo article had a clear grammatical error. A directory used generic company-profile copy. A page combined parking, coupons, legal services and finance in syntactically implausible sentences. The last case persisted across the page.

The lexical differences justify watching how much space commercial publishing occupies. Applying a hard exclusion to any of the sampled words would remove the genuine writing in the table. The target for further testing is corroborated directory boilerplate and incoherent keyword substitution. These targeted panels cannot estimate either genre prevalence or whole-corpus spam rates. [Reproducible panel draw](../scripts/commercial_context_audit.py) · [Reference comparison](../scripts/coverage_final.py)
