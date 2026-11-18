# Can a Japanese language model find previously unseen spam?

The earlier local surface model compared script patterns and kana grammar against BCCWJ. The earlier embedding experiment tested similarity of neighboring windows and matching to known campaigns. Genuine same-topic pages and spam had similar median adjacent embedding similarities, 0.865 and 0.859. A model trained to predict the next token supports a different test of whether the actual preceding sentence helps predict the next one. [Surface-pattern model](../scripts/fluency.py) · [Earlier embedding trial](semantic-spam-study.md)

We used the public Rinna Japanese GPT-2 x-small model, fitted on Japanese CC-100 and Wikipedia. The inference file is a pinned, quantized 38.9 MB export. Per source, the test samples up to nine pairs of neighboring sentences from public eligible passages, spread across the page. Each center is scored twice, once with its actual preceding sentence and once with a distant line from the same page. We compare the average token log loss over the first eight tokens, then take the median across pairs. The model also returns whole-sentence and kana-token surprise scores. The lexical score uses how often recurring kanji or katakana words or Latin tokens appear twice in a sentence, co-occur and spread across the page. The combined screen requires both weak adjacency and recurrent words. [Original model card](https://huggingface.co/rinna/japanese-gpt2-xsmall/tree/8e91527b3276e0565154935e84a08bf0137ed99f) · [Pinned quantized export](https://huggingface.co/saldra/rinna-japanese-gpt2-xsmall-onnx/tree/4180cde312d4f516e375e069320c8d163985d991) · [Trial and tokenizer checksums](../scripts/general_fluency_study.py)

We fixed each cutoff using only older coherent, same-topic controls. Of 24 controls, 14 passed the current privacy screening and supplied enough adjacent material. Two settings use the 90th percentile and the maximum combined risk among those 14. A new set of four public campaigns includes skin-care word substitutions, a dating-service pitch, an online-store template and a coupon/legal keyword mixture. The last example came from an independent commercial-source review. A separate technical supplier translation was known to be severely awkward. A good reading corpus can omit that translation while counting it separately from spam.

| Screen | Historical spam alerted / 16 | New campaigns alerted / 4 | Usable-center sources alerted / 68 | Known awkward translation alerted | Reviewed adult culture or sex education alerted / 4 |
| --- | ---: | ---: | ---: | ---: | ---: |
| High token surprise, maximum cutoff | 1 | 1 | 9 | 0 | 0 |
| Weak adjacency, maximum cutoff | 2 | 1 | 4 | 1 | 0 |
| Word recurrence, maximum cutoff | 4 | 1 | 5 | 1 | 0 |
| Grammar surprise and recurrence, maximum cutoff | 0 | 0 | 0 | 0 | 0 |
| Weak adjacency and recurrence, maximum cutoff | 3 | 2 | 8 | 1 | 1 |
| Weak adjacency and recurrence, 90th percentile | 3 | 4 | 12 | 1 | 1 |

The combined screen with the maximum cutoff alerted on skin care and dating promotion. The more permissive screen added the web-store template and coupon/legal page. Only 10/16 historical spam sources had scorable public pairs. A previous 24-source usable control panel had no alerts under either combined screen, compared with 8 and 12 in the recent 68-source panel. This shift is material when considering a production cutoff. Among independently inspected usable technical and informal sources, the maximum cutoff alerted on 2/14 technical and 1/21 informal. The more permissive cutoff alerted on 2/14 technical and 2/21 informal. Both cutoffs spared the verified unpunctuated hardware repair comment. The maximum cutoff spared all three clinical subject controls. The 90th-percentile cutoff alerted on one.

The Python runner accepts a directory containing `decoder_model_quantized.onnx` and `tokenizer.json` from the pinned export. It reproduces the archived historical and two publicly located challenge panels. Aggregates for the independent prospective sources are published without their locators. The original prospective quality review suppressed per-occurrence receipts for its retained panel because of privacy referrals. [Historical and independent scores](general-fluency-trial.json) · [Original prospective audit](prospective-polished-quality.json)

## Same-candidate quality and coverage

The same prospective policy replay yielded 798 eligible spans on 385 contributing pages. We withheld both sources referred during privacy review before computing scores or coverage. That left 793 spans on 383 pages and 297 coarse sites. One additional usable center came from a source referred for another reason, leaving 87 of the 90 blinded center judgments available for this paired comparison. Clear defects include spam, damaged encoding, malformed writing and a broken sentence boundary. The uncertain center stays in the denominator.

| Combined rule on this frame | Candidate spans | Documents | Sites | Clear defects among reviewed survivors | Spam among reviewed survivors |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original policy | 793 | 383 | 297 | 12/87 (13.8%) | 4/87 |
| Maximum historical cutoff | 746 | 362 | 280 | 8/75 (10.7%) | 1/75 |
| 90th-percentile cutoff | 722 | 345 | 267 | 6/69 (8.7%) | 0/69 |

For the 90th-percentile rule, the observed decrease in the clear-defect rate was 5.1 percentage points. A paired document-cluster bootstrap with 2,000 resamples and seed 20261119661 gave a 95% interval from −0.1 to 11.4 points. The maximum-cutoff result was 3.1 points, with an interval from −1.0 to 8.7. Both estimates are imprecise. This comparison predates later exclusions based on the four known whole-page spam fingerprints.

| Written forms disappearing | Maximum cutoff | 90th-percentile cutoff | Median, randomly omit same number of documents as 90th percentile |
| --- | ---: | ---: | ---: |
| Distinct kanji seen anywhere | 26/1,354 | 43/1,354 | 48 |
| Distinct adjacent kanji pairs seen anywhere | 127/2,473 | 238/2,473 | 204 |
| Exact katakana runs seen anywhere | 44/581 | 63/581 | 51.5 |
| Kanji seen in at least three documents | 0/687 | 0/687 | 0 |
| Kanji pairs seen in at least three documents | 0/227 | 0/227 | 0 |
| Katakana runs seen in at least three documents | 0/24 | 2/24 | 0 |

The random comparison used 24 independent document-sized draws from the same pool with seed 20261119659. The 90th-percentile rule preserved 345 of 383 sources and every multiply attested kanji and kanji pair studied here, while losing two multiply attested katakana strings and more rare kanji pairs than random removal. It also flagged four of 23 previously vetted supplemental sources. They supply an adult-fiction synopsis, a general divorce survey, a clinical definition and a historical public-figure spelling. Their approved occurrences can be individually reviewed for restoration.

The cheap first pass checks only Japanese lexical recurrence and the availability of eligible original neighbors. A conjunction cannot succeed without that evidence. Across the 383 pages, 91 reached the model at the 90th-percentile setting and 72 at the maximum setting. Replaying the unoptimized scorer over 312 uncached qualifying pages took 247.6 seconds on the shared machine. The model and tokenizer total 41.3 MB. One scoring request covers up to nine authentic comparisons, each against a distant within-page sentence, with a 28-token context and up to 60 center tokens.

The inference code requests losses at the first eight predicted positions. Truncating the input itself to eight target tokens altered the dynamic quantization statistics and changed 19 decisions among the 91 shortlisted pages. Recomputing scores within 0.12 of the decision threshold left four differences. The production reference therefore retains each full original input and the original three-sequence batches. The exact reference gate took 70.94 seconds for all 383 pages, including the lexical screening, and reproduced all 383 original decisions. This is 0.185 seconds per input page, or about 51 serial worker-hours per million similarly distributed pages, excluding source retrieval. The exact gate takes a pinned model directory and returns a boolean per original source. [Production gate](../scripts/fluency_gate.py) · [Frozen calibration](../scripts/fluency_calibration.json)

## Can the median decision stop early?

We replayed the 64 public pages from the existing projection benchmark with the original full inputs and consecutive batches of three. For unfinished comparisons, the lowest possible median comes from filling all remaining positions with negative infinity. If the pinned rounded comparison already gives a retention decision at that lower bound, all finite completions give the same decision. A later NaN also produces retention under the existing NumPy comparison. A positive exclusion has to wait because any remaining NaN could reverse it. The method also handles the mean of the middle two scores on pages with an even number of comparisons.

This exact stop preserved all 64 decisions. Twenty pages finished early, avoiding 30 of 335 inference batches. No complete batch repeated on this panel. In alternating execution order the ordinary path took 44.826 seconds and the early path 43.487 seconds, a 3.0% observed improvement. A paired 3,000-resample bootstrap gave a 95% interval of −1.362 to +4.029 seconds for total time saved. The measured difference was too small and uncertain to justify changing the running policy. [Counts and timing](general-fluency-trial.json) · [Public benchmark frame](../scripts/benchmark_projected_lm.py)

## Source thinning compared with full evaluation

Two alternatives reduce computation by omitting some shortlisted documents before scoring. Option A drops all 91 shortlisted pages. Option B scores every shortlisted page with a pre-existing scarce-spelling, adult, fiction or technical cue and one in four of the remainder. Its deterministic draw applies SHA-256 to the seed 20261119713, source revision and original row, joined by ASCII colons. The lower two bits select the sample. An unscored omission under either alternative is a sampling decision. The 292 source pages below the cheap lexical cutoff remain eligible under every option.

| Policy on the same original frame | Candidate spans | Coarse sites | Usable audited centers | Clear defects among audited survivors | Usable technical sources | Usable informal sources |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 793 | 297 | 74 | 12/87 | 14/14 | 21/21 |
| Score every shortlisted page | 722 | 267 | 62 | 6/69 | 12/14 | 19/21 |
| A, omit every shortlisted page | 618 | 218 | 52 | 6/59 | 7/14 | 18/21 |
| B, score protected and sampled pages | 640 | 228 | 52 | 6/59 | 7/14 | 18/21 |

Option B sent 29 pages to the model, including 12 with protected cues and 17 selected by hash. The model rejected 18. Another 62 shortlisted pages were omitted before evaluation. All three alternatives removed the four previously detected spam centers. Options A and B removed ten additional usable audited centers while retaining the same six clear defects as full scoring. Of 23 separately vetted supplements, full scoring would flag four sources, A would omit twelve, and B would omit seven.

The control draws matched both the number of documents and the exact number of saved sentences. We sampled the same counts of one-, two- and three-sentence pages 100 times using seed 20261119714. Median defect rates among the corresponding audited survivors were 13.9% for full scoring, 14.1% for A and 14.1% for B. Option B lost 538 distinct kanji pairs and 135 katakana runs, compared with control medians of 389.5 and 99. Among forms initially occurring on at least three pages, B lost five kanji and two pairs, A lost six and three, and full scoring preserved every kanji and pair. The two repeatedly supported katakana runs lost under full scoring were `サービス` and `ファイル` on this finite frame. The finished corpus has its own much larger coverage inventory. [Detailed counts and matched controls](fluency-thinning-trial.json) · [Marker set and deterministic sampling](../scripts/fluency_sampling_study.py)
