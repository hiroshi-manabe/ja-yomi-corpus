# Goal for sentence selection

Deliver a reproducible filter for naturally written Japanese and a representative sample of what it keeps and drops. Apply it to a bounded draw from FineWeb2 Japanese. Prioritize complete sentences with intact boundaries and little spam or extraction noise. Include dialogue, informal writing and specialist vocabulary where the source supports them.

Compare candidate rules on the same source material. Review a fresh random sample of decisions in their original context. Check whether a rule disproportionately removes a genre or spelling, using the reweighted BCCWJ core and independent sites as references. Document important gaps and known alternatives.

Use complete source pages for the quality rules, including neighboring sentences. Crime reporting, personal narratives and medical writing compete for places on the same terms as other prose. Keep the selected candidates private. Assess sensitive information about an identifiable non-public person during reading annotation using the LLM and human judgment in context. [Annotation decisions](reading-and-review.md#sensitive-disclosures-at-annotation-time)

When time or cost is limited, reduce the number of documents and leave doubtful passages out. Keep the quality standard for retained sentences. Use the existing local models for this edition. Record the algorithm, source version, draw, reviewed outcomes and remaining gaps. Fix the sample before assigning readings. The full-inventory run is an earlier experiment.

## How to judge a proposed rule

For example, finding the same sales pitch on several pages with only the municipality changed is evidence of a template. Judge that check by how much repetitive advertising it catches and whether it also removes useful local reporting or travel diaries. Check separately for spam that uses the same wording everywhere. For punctuation and layout, inspect both broken passages that survive and intact dialogue that a rule would discard. Keep, narrow or drop each method according to its effect on the quality and coverage of the selected sentences.
