# Expressive endings in the precision inventory and BCCWJ

In the first twelve complete precision shards, none of **267,747 selected sentences from 126,404 pages** ended in hiragana っ, hiragana plus a length mark, or hiragana plus a small vowel, after allowing punctuation, closing quotes and trailing laughter. The replay used every selected sentence in all 528 production groups in those shards. It verified each sentence against its original characters. The smaller contextual study found genuine expressive writing with these spellings inside sentences and genuine laughter and dialogue among retained centers. [Precision counts and source fingerprint](expressive-precision-first12.json) · [Original context and raw-fragment comparison](colloquial-spelling-audit.md)

All three endings occur in multiple registers of the licensed BCCWJ core. The table counts the surface ending in each segment beginning with the corpus’s sentence-start flag. It uses original written characters at their source offsets. Each cell gives the number of matching sentences. The register totals below are unweighted; the final row applies the project’s half weight to white papers and newspapers.

| Publication register | Sentence starts | Final っ | Hiragana plus ー／〜／～ | Hiragana plus a small vowel |
| --- | ---: | ---: | ---: | ---: |
| Yahoo! Q&A | 6,376 | 7 | 52 | 19 |
| White papers | 5,967 | 0 | 9 | 0 |
| Yahoo! blogs | 7,542 | 34 | 182 | 81 |
| Books | 9,969 | 12 | 11 | 2 |
| Magazines | 12,861 | 6 | 8 | 11 |
| Newspapers | 16,717 | 2 | 2 | 1 |
| **Weighted core** | **48,090** | **60** | **258.5** | **113.5** |

The matches span 35, 147 and 66 source samples respectively, out of 1,980. Even after discarding the first and last marked segment of every sample, the corresponding weighted counts were 57, 208.5 and 97.5 across 44,547 interior segments. Restricting instead to segments containing a kanji gave weighted counts of 33, 205.5 and 91. [Counts and source hash](bccwj-expressive-endings.json)

A contextual check explains why raw marker counts require interpretation. In the blog material the markers occurred in recollections, wishes and interjections. Book dialogue included prolonged sentence endings and short exclamations. All nine white-paper matches came from a single sample and had a wave mark at **both** ends. These were headings about company management. A rule that accepted every trailing wave mark would recover them along with conversational writing. The BCCWJ proportions describe its annotated segments, which differ from web extraction boundaries. They establish attestation, without setting a numerical quota for the web selection.

To repeat the two measurements, use the production interpreter and the local licensed core. The repository contains aggregate counts. The local program reads the licensed source in memory.

```bash
"$py" -B scripts/bccwj_endings.py "$YOMI_BCCWJ_CORE" --output "$work/core-endings.json"
"$py" -B scripts/coverage_final.py "$precise" --bccwj-core "$YOMI_BCCWJ_CORE" \
  --coalesce --workers 2 --shards 0:12 --checkpoints "$work/coverage-checkpoints" \
  --output "$work/precision-first12-coverage.json"
```

The saved precision excerpt contains the source and inventory bindings and the expressive and technical probes from that report. The final corpus-wide coverage pass uses the same probes on its actual selected web and external sentences. [Production recipe](reproduce-selection.md)
