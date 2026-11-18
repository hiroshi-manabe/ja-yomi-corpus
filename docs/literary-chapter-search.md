# Looking for published adult-fiction chapters in FineWeb2

A targeted search read only the URL column for 350,000 Japanese documents. Each of the 175 shards contributed its original 1,000-document survey group and a second, independently drawn group selected without replacement within that shard. The second draw used seed `20261119481`. The chapter patterns covered Aozora card files, Novel18, several other fiction readers, and specialist domains. The search reread the full pinned documents for matches. The command prints aggregate counts.

| Source or reader URL | Matching documents | Documents with an explicit adult-literature or age-rating cue |
| --- | ---: | ---: |
| Hameln | 20 | 0 |
| エブリスタ | 15 | 0 |
| AlphaPolis | 1 | 0 |
| Novel18 chapter or single-work URL | 0 | 0 |
| Aozora literary text file | 0 | 0 |
| Other searched patterns | 0 | 0 |

One matching document was withheld by the privacy check. The other 35 included fiction and reader interfaces. A broader word search turned up two instances of the letters 性的 within 理性的 in a science-fiction scene and a short marketing line containing 官能 on a reader page. The first uses an unrelated word, and the second describes a work elsewhere on the site. The review approved zero adult-fiction body sentences from the matched URLs. Other publishers and other source rows may contain suitable chapters.

A separate targeted check inspected four 3,000-row neighborhoods around earlier specialist-publisher cues. Four documents matched the exact host checks. Two were withheld by the source-context privacy screen. Of the remaining two, one contained a publisher’s blurb. The other contained a chapter, but the characters’ ages and consent were unclear and the publisher displayed a restriction on reuse. The chapter was not added. This targeted follow-up provides qualitative evidence about the gap. It does not estimate genre prevalence.

The existing reviewed adult-book supplement is a publisher’s first-person **synopsis**. The literary prose and dialogue supplements from other publishers establish narrative coverage. The balance of the adult-fiction register remains unmeasured. [Approved source reviews](genre-supplements.json)

To repeat the URL and marker counts:

```sh
uv run --python 3.11.13 --with pyarrow==18.1.0 --with requests==2.34.2 \
  python -B scripts/search_fiction_chapters.py
```

The expanded publisher rules found 1,822 matching documents in the complete 6,347,929-document production frame. The first six completed precision shards supplied 67 retained occurrences across 25 matching documents. The dedicated adult-platform and specialist-domain patterns had no hits in the complete frame; a general literary platform can still carry adult fiction. [Production counts and separate retained comparison](literary-production-frame.md)
