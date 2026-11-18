# Published fiction platforms in the production selection

We compared the original URL column with the saved precision-stage sentence inventory on the first completed shard. In its 44 declared groups, comprising 44,000 documents, four URLs matched the existing literary-platform patterns. Three matched Hameln and one matched Everystar (エブリスタ). One Hameln page contributed two selected occurrences, and the Everystar page contributed three. These are production decisions before the cross-document cap on identical sentences. The source URL establishes the platform. Establishing whether an occurrence is narrative body text or discusses adult themes takes a separate reading in context. [Verified source and selection counts](literary-production-shard-000.json)

The production baseline covers all 6,349 declared source groups across all 175 shards of pinned FineWeb2 Japanese. It reuses the publisher and path patterns from the 350,000-document search. Some patterns identify specific reader or text-file paths, whereas the specialist-domain pattern identifies any page on an included site. A work's landing page, author note or reader interface can therefore match. The baseline reads only the URL column. Each private shard checkpoint contains aggregate counts and the group numbers needed to revisit its matches. No individual URL, source row, page name or web text is required for that checkpoint. [Earlier chapter search](literary-chapter-search.md) · [URL definitions](../scripts/search_fiction_chapters.py)

Run the following in the pinned selection environment. For a bounded check add `--shards 0:1` to both commands. The second command can use the completed precision candidate for a provisional comparison, or the assembled directory for the final occurrence counts.

```sh
python -B scripts/chapter_frame.py "$PRECISION_DIR/policy.json" "$PRIVATE_CHAPTER_CACHE" \
  --workers 3 --output "$REPORTS/production-frame.json"
python -B scripts/chapter_frame.py "$PRECISION_DIR/policy.json" "$PRIVATE_CHAPTER_CACHE" \
  --selection "$FINAL_DIR" --workers 3 --output "$REPORTS/final-chapter-counts.json"
```

For the final comparison, the program verifies each complete selection shard, then rereads only URL groups with a baseline match. A page with multiple selected sentences counts once under documents and contributes all its occurrences under sentences. Both reports carry the source and frame fingerprints. The reconciled report also binds the ordered selection shard hashes. Counts apply to the original production frame. The approved web additions outside that frame and the three externally published works have separate provenance. [Counting and replay](../scripts/chapter_frame.py)
