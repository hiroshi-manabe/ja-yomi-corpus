# FineWeb2 Japanese benchmark draw

The 2,000 candidates come from the corrected, cleaned 100,000-sentence draw. Their original adjacent fragments are available for judging readings later. The benchmark candidates and preview are private local files.

The replay verifies the cleaned input checksum and reads the same 240,000 source pages in the pinned FineWeb2 frame. It locates exact source fragments and drops surfaces with more than one matching position in that frame. The draw uses only sentences with a site and both neighboring fragments available. It takes one sentence per page and at most two per grouped site. Site grouping follows the project's existing domain rules, including common Japanese second-level suffixes.

The genre allocation uses provisional labels from local rules applied to hostname, nearby text and the beginning of the page. Quotas intentionally spread the benchmark across styles. The question-and-discussion quota is 120. A larger experimental quota could not be filled under the two-sentence site cap using the tightened genre cues. The final draw keeps 400 sentences in the other-or-unclear bucket. A preview check identified several garbled or truncated fragments, which were excluded by their original source positions or surface checksum. The preview shows three examples per provisional genre. These counts describe the draw buckets. They do not estimate the true genre distribution of the source or measure the accuracy of the genre labels. No source text was sent to a paid model API.

To replay from the repository root with the pinned local environment, choose a private staging directory and private output directory, then run these commands. The first command downloads bounded source ranges and saves only the needed page columns. The second writes the compressed draw and a contextual HTML preview.

```sh
python -B scripts/sample_retained_100k.py --stage-only --cache STAGING
python -B scripts/sample_fineweb2_benchmark.py STAGING OUTPUT
```

The final draw contains 2,000 distinct sentences from 2,000 pages and 1,855 grouped sites. All centers and both neighbors were verified against the pinned source pages. The preview shows 21 examples checked in context. The source transfer read 1,579,226,331 bytes over public ranges. The temporary source cache was removed after verification.

## First reading pass

`scripts/annotate_fineweb2_benchmark.py` annotates the 2,000 centers using locally installed Sudachi B and MeCab/IPADIC. Both receive the original adjacent fragments with the center between them. The importer uses explicit source glosses and conservative contextual rules where there is stronger evidence than the tokenizer defaults. It applies the benchmark's number and counter rules and preserves the surface. Stored readings are katakana, with separate ruby ranges rendered in hiragana.

The draft has 17,870 ruby spans. It flags 666 spans in 438 sentences. Flags include tokenizer disagreement, names, readings unavailable in the local dictionary, and unclear calendar or number boundaries. A flagged span may display a draft suggestion. These flags route review. A clear flag count alone cannot establish accuracy when the tokenizers agree.

The output is private and remains pending annotation-time privacy adjudication. The 11-example preview includes the original neighboring fragments, an explicit reading review example, numeric and Latin expressions, and okurigana. This pass used no paid API.

The rendaku follow-up corrected ブソク in five checked compounds, including メンテナンス不足 and 人手不足. For the covered compound suffixes, a dictionary-attested voiced or unvoiced alternative can trigger review even when the two tokenizers agree. It flagged 21 spans, 16 of which had passed the initial screen. The revised draft flags 682 spans in 449 sentences.

## Local review page and issue export

Build the self-contained HTML with `python -B scripts/build_fineweb2_review.py ANNOTATED_DRAW OUTPUT.html --bccwj BCCWJ_RUBY_EXPORT --issue-repository hiroshi-manabe/ja-yomi-corpus`. Use the pinned Sudachi environment. The BCCWJ argument is optional and contributes additional attested reading candidates. The page includes the private text and its adjacent fragments. Keep it local.

Click a ruby or underlined reading unit to choose a candidate, enter kana, remove the ruby, or restore the draft reading. Candidate sources include exact Sudachi dictionary entries, whole-unit readings projected onto the same ruby span, and BCCWJ attested readings. The browser stores edits locally when file storage is available. Save the JSON to carry edits to another browser or restore them later.

Use **修正をイシューへ** to copy or download a Markdown issue. The local review file defaults to the private `hiroshi-manabe/ja-yomi-corpus` repository. Use **GitHub の新規イシューを開く** to open its new-issue form. Submit the issue there after reviewing it. The issue body contains the pinned FineWeb2 revision, draft checksum, source row, Unicode code-point ranges, and before/after readings. Full source sentences and adjacent context stay in the local HTML.

## Review-driven quality exclusion

The benchmark excludes FineWeb2 row 160938727 after the prose was identified as word salad. Row 174289925 replaces it from the same provisional genre, using a previously verified source span and its neighboring fragments. The total remains 2,000 with at most two sentences per grouped site. The other 1,999 review records retain their original draft readings and candidates. The updated local HTML can migrate edits and import JSON from the preceding draft for rows that still exist.

## Proposed filter for garbled prose

A replay of source row 160938727 found 145 eligible fragments and nine eligible adjacent pairs. Its maximum standardized repetition score was −0.595, below the 0.609 cutoff. The existing repetition screen therefore skipped language-model scoring for this page. Keep that screen for repetitive spam and test a separate contextual fluency pass for structurally clean candidates.

Run the pass before the final draw or reading annotation. Use the existing local Japanese language model to score the candidate and its immediate source neighbors, with no repetition prerequisite. Compare length-normalized sentence loss, unusually low-likelihood spans inside the candidate, and how its opening reads after the true preceding fragment. Test whether agreement between several signals helps distinguish broken phrasing from isolated rare words. Prefer sentence-level exclusion for localized noise. Test paragraph-level exclusion when multiple nearby sentences are independently garbled.

Use this row as a regression case and check a separate sample by hand, including both flagged and randomly sampled unflagged sentences. Retain controls with conversational fragments, fiction, specialized terminology and uncommon names. Keep pages and near-duplicate families together when splitting development and evaluation samples. Compare missed garbled prose, accidental exclusions, genre and vocabulary coverage, and processing time against the current policy. Start on a bounded local sample, then assess whether the quality gain justifies scoring the larger pool. The current selection policy remains in effect pending that evaluation.

### URL and passage evidence

The eight collected clear cases span eight hostnames and include plain homepages, numeric paths, and readable topical slugs. The useful URL evidence is specific. Row 131836197 repeats a keyword from its decoded slug inside unrelated body words. Row 131836026 has a router-related slug and repeatedly mixes networking language with a passage about insect sounds. Row 133436735, a borderline case, has repeated Unicode replacement characters in its decoded path. Plain homepages can still contain garbled text. URL shape and topic mismatch should contribute evidence only alongside concrete text defects.

An experimental shortlist requires high average token loss in at least two of the three fragments and a high five-token loss peak in at least two fragments. Cutoffs are the 75th and 85th percentiles respectively, computed separately for candidate, previous fragment and next fragment on the original draw. It flagged 122 of 2,000 sentences, including all eight assembled clear cases and three of four usable controls. A random check of 12 flagged rows outside the 16 collected examples found two more clear cases (279058955 and 19871041) and ten usable passages. These results use the same draw as case discovery and do not measure recall on unseen data.

Use the score to shortlist passages for confirmation. Test a cheap rule for repeated URL-slug terms inserted inside body words. For other shortlisted passages, have a contextual judge identify specific broken word or clause boundaries, incompatible word substitutions, or stitched fragments with no coherent connection. Favor agreement across multiple defects within the candidate and its neighbors. Treat URL encoding damage and host or path repetition as supporting evidence. Keep isolated defects local to the affected sentence and require corroboration across multiple pages before excluding a source group. Evaluate on a fresh host-disjoint sample, inspecting both shortlisted and randomly selected unflagged passages before changing the selection policy.
