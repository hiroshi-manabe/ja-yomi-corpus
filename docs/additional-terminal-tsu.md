# Eight reviewed utterances ending in っ

Eight short public sources each contributed one complete utterance with a final っ. Seven centers contain kanji. The remaining example is a stand-alone expression of surprise, followed by a separate sentence explaining what the traveler noticed. The eight sites are distinct from the 28 grouped sites in the 23 prior supplements and the nine earlier expressive-ending candidates. Inclusion is opt-in. [Candidate entries](additional-terminal-tsu-candidates.json) · [Review counts](additional-terminal-tsu-review.json)

The examples include a cook's surprised reaction after seasoning curry, a question about the left-side control of a handheld computer, a fisher’s reaction to a wave, a self-directed rebuke, a performer’s sign-off, a humorous imagined line ending in a chuckle, and a taste description ending in a clipped mimetic. The sources support several uses of っ, including emphatic ですっ and かっ and a short interjection. The eight are proposals for final editorial selection. They have not received reading annotations.

## Search and review

The two previously reserved cohorts contain 11,104 source rows. Of those, 3,198 had a stored polished-stage occurrence. That requirement provides evidence that the original page passed the earlier semantic and source filters. We examined pages of at most 2,400 Unicode characters, excluded all 28 earlier sites and required the whole-page and fragment privacy checks. Fifty-six pages had 60 matching original fragments. After checking existing membership, surface quality, line-wrap boundaries and the registered locality campaign, 55 possibilities remained across 37 sites.

The search first ranked centers containing a kanji and at least five Japanese characters, then ordered each group by SHA-256 over the seed, source revision, document row and original offsets. Each candidate had to pass the actual precision model before display. The reviewer read the center and the entire source, including preceding and following material, and took at most one example per site. Review stopped at eight accepted sites. Among 22 assessed occurrences, eight were rejected for broken boundaries, four for source privacy, one for malformed Japanese and one as generic filler. Rejection counts are per occurrence. In several cases an exclamation mark ended a span in the middle of a quotation that continued grammatically into the next fragment. The complete source also exposed snippets cut through a word.

## Reproduce or validate

Use the pinned selection environment. The validation command fetches the registered originals, checks their final-っ spelling, site distinctness, whole-source identities and absence from the Q5 baseline, then runs the assembly resolver with the real precision model, privacy and surface checks, line-wrap rule and locality rule.

```sh
python -B scripts/review_terminal_tsu.py "$state" --verify
```

The independent resolver replay admitted all eight occurrences and found zero already present in the original Q5 inventory. The canonical candidate evidence SHA-256 is `d2cbfe8d04111842f6fe1c3505402b9753ac583622fe1ec874f951b933411cd1`. The separate 19 length-mark and small-vowel proposals have zero overlapping occurrences and share two grouped sites with this package.

To reproduce candidate ordering and the interactive whole-source review in a separate checkout, omit `--verify`. The study seed is `supplement-terminal-tsu-20261119-v1`. The input files, source revision and policy are bound in the aggregate report. The package records original offsets and hashes for approved occurrences only. Global duplicate competition depends on assembly. [Review and verification program](../scripts/review_terminal_tsu.py)
