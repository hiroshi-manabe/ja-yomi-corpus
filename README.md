# ja-yomi-corpus

A Japanese reading corpus for written text. First select and freeze the sentences, then build a reading benchmark of about 10,000 sentences. Use the benchmark to choose a semi-automatic workflow. The monthly budgets are **$100 for API use** and **30 hours of human work**. The priority is catching errors before release, including errors that the normal review process never presents to a person.

## Select the sentences

1. Pin a FineWeb2 Japanese training snapshot and the sentence-boundary rules. Stream **every source shard** in bounded batches. Account for all shards, source documents, and sentence decisions. Keep resumable progress and permitted records in private Cloudflare R2. Store large compressed blocks and a compact index so one sentence does not require one storage object. [FineWeb2 dataset card](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2) · [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/)
2. Screen for privacy while the source is transient. Record three distinct decisions. **Keep** retains the original and makes the sentence eligible for selection. **Skip** retains the original and the reason, with no annotation, so a future policy can reconsider it. **Exclude** discards the original and derived text when a sentence discloses sensitive information about an identifiable non-public individual, including criminal history. Apply exclusion to context windows, near-duplicate excerpts, logs, caches and exports. A non-revealing suppression key can prevent reingestion.
3. Automate clear scope decisions and send uncertain cases to a reviewer. Incidental English navigation may qualify for Skip. Japanese prose using `USB` or a meaningful Latin name may qualify for Keep. Resolve ambiguous links between a person and a sensitive fact before persisting that text. Check random selections from the automatically kept and skipped material, including cases the detectors consider easy.
4. Measure coverage by register, subject, source site, crawl period, duplicate family, script mix, and vocabulary. Compare distributions against the local BCCWJ core where categories overlap. **Adult and erotic writing is an explicit coverage category.** The reference project found it underrepresented. Measure the size and variety of the gap in this source, then add material with suitable rights if needed. Subject matter and disclosures about identifiable people are separate decisions. Check potential classifier misses as well as positive matches.
5. Choose the intended mix, apply duplicate and site limits, then freeze exact sentence IDs and source offsets for the complete selection. Record source versions, selection rules, sampling weights where applicable, and supplements. Keep eligible material omitted by a quota distinguishable from Skip and Exclude. Subsequent reading difficulty affects review priority. Changing the selected population creates a new version.

## Build the benchmark

Use the BCCWJ core for checked examples by register. White papers and newspapers together account for 46.02% of its short-unit words. Set the target mix from the web-source inventory and the project’s coverage goals. The owner has a kana-enriched copy elsewhere and will supply it later. Import its readings against **Sudachi B-mode boundaries**, preserving the original text and evidence. Check ambiguous mappings and add independently reviewed target-web and challenge material. The benchmark editor supports per-kanji selection, group edits where warranted, and a blind recheck of the whole sentence. [Register balance, BCCWJ conversion and benchmark design](docs/bccwj-and-benchmark.md#register-balance-before-sentence-selection)

## Evaluate semi-automatic annotation

Compare dictionary-only readings, an inexpensive API model, a stronger model, and selective second opinions on the same held-out inputs. Treat dictionary-backed rendaku alternatives as a distinct risk even when models agree. The goal is **at most 0.05% of kanji reading correction units with an error that ordinary review never flagged**. The benchmark counts two units in `持ち上げる` (持 and 上), one in `日本`, and two in `社会保障` (社会 and 保障). The benchmark records its grouping so every workflow is scored on the same units. Track final errors after review, reviewer time, API cost and throughput separately. [Annotation and review](docs/reading-and-review.md) · [Audit design](docs/bccwj-and-benchmark.md#measure-errors-that-never-reach-review)

## Annotation decisions

- [Numbers and span repair](docs/numbers-and-repair.md) covers plain digits, whole-span readings such as `1人`, kanji-number runs and their lexical exceptions, and how a reviewer attaches a neighboring numeral to a cancelled reading.
- [Web notation](docs/web-notation.md) covers kaomoji, parenthetical expressions, laughter, punctuation, symbols, alphabets and sentence boundaries. Several conventions from the reference project are candidates for testing.
- [Reading and review](docs/reading-and-review.md) describes flexible morphemes, editable ruby ranges, source reconstruction, and dictionary evidence for alternative readings.

## Distribution and provenance

Keep text from the licensed BCCWJ core in the environment allowed under the holder’s agreement. For the public web corpus, record the basis for distributing each source. FineWeb2’s ODC-By license governs rights in the database. Individual works can carry other rights. A full-text release can begin with sources that permit it. For other sources, evaluate releasing sparse annotations keyed to pinned upstream sentence locations. [BCCWJ paid edition](https://clrd.ninjal.ac.jp/bccwj/dvd-index.html) · [ODC-By section 2.4](https://opendatacommons.org/licenses/by/1-0/)

The private `hiroshi-manabe/yomi-corpus` project supplies design and interaction references. Implementation in this repository will be independent. The policy notes link to a fixed revision so its historical behavior can be checked when conventions diverge. [Reference revision](https://github.com/hiroshi-manabe/yomi-corpus/tree/774b5230de4c4f0530502cdb2e33d17502b3cb60)
