# Contemporary adult literary fiction from 星空文庫

The combined external selection adds one sentence of modern Japanese from 熊三蔵’s 『初恋ごっこ』 to the existing 1921 Aozora passage. 星空文庫 work 90053 was published on 15 February 2019 and last revised on 18 March. In chapter one two former classmates meet again at a running track. The selected line describes 和美 running off while 俊夫 tries a sweet line on her. It is complete, nonexplicit narration in the story’s present. The story gives both characters’ ages as 51. The work contains recollections of childhood elsewhere. [Author’s story, chapter one](https://slib.net/90053#chapter1) · [Author’s catalogue](https://slib.net/a/21058/)

## Selection evidence

I checked the adult-fiction lists filtered separately for public-domain and attribution-licensed works, and an independent author’s CC0 flash fiction collection. The first results page filtered to adult fiction and public domain displayed 19 works. Reading actual story pages revealed three adult romances by 熊三蔵 with specific ages for the leads. 『初恋ごっこ』 had the clearest combination of standard modern writing, an archived publication with reuse terms, a complete independently delivered book edition and a sentence involving both adults. Only this one work by the author was selected. The independent flash-fiction author uses historical orthography. This was a targeted search and supplies no measure of the prevalence or internal balance of modern adult fiction. [Filtered 星空文庫 list](https://slib.net/works/?type=1&rating=21&copy=99) · [Alternate author’s index](https://kimitin.sinumade.net/en)

The work and its author’s linked catalogue identify 熊三蔵 as the author and classify the work as fiction, romance and adult-rated. The six chapters follow a reunion at the track, the characters’ existing marriages, their affair and loss, and an imagined religious ending. Narration switches between characters and includes their private thoughts. The second print-format source, the publisher’s EPUB, identifies the same title, author, genre and March 2019 revision. I reviewed the whole work’s narrative framing and the selected passage in context. Both characters are fictional and the selected scene contains no private person’s intimate history. Only the original sentence of prose is selected. [Story and chapters](https://slib.net/90053) · [Publisher’s EPUB](https://slib.net/90053.epub)

## Work-specific rights

The December 2019 capture shows the work’s own rights box alongside its bibliographic details. It expressly permits copying, adaptation and distribution and links to CC0 1.0 Universal with the HTML relation `license`. The live work page has the same dedication. The EPUB colophon labels its status “Public Domain (JP)”. The archival rights box supplies the versioned CC0 link. The author’s catalogue also marks this particular title Public Domain, and the publisher documents the rights setting available to contributors. The author’s chosen CC0 dedication permits commercial reuse and modification to the extent the rights holder can grant them. Preserve the title, pen name and source in the corpus provenance. No artwork or site design has been selected. [Archived author publication](https://web.archive.org/web/20191214071111/https://slib.net/90053) · [Publisher’s rights options](https://slib.net/info/developers/api/) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)

## Reproducing the selection

The primary source is the archive’s unmodified HTTP response body captured on 14 December 2019 at 07:11:11 UTC. Replay checks its 90,824 bytes against SHA-256 and the corresponding Internet Archive CDX SHA-1. It also checks the chapter, author, work-specific rights box, age evidence, full surrounding paragraph and selected surface. Original offsets include all HTML markup and start at zero. The chapter contains the approved sentence contiguously, with no embedded markup. The paragraph checksum covers the original contents of the containing `p` element, including its `br` elements. [Original archival bytes](https://web.archive.org/web/20191214071111id_/https://slib.net/90053) · [Archive index record](https://web.archive.org/cdx/search/cdx?url=slib.net%2F90053&filter=timestamp%3A20191214071111&output=json)

| Coordinate or digest | 2019 archived HTML | Publisher EPUB, chapter 1 member |
| --- | --- | --- |
| Unicode code point interval | [7251, 7288) | [3149, 3186) |
| Original UTF-8 byte interval | [13413, 13524) | [8389, 8500) |
| UTF-8 sentence BLAKE2b-128 | 9bfafd115ccab541c552e802267bfcd3 | 9bfafd115ccab541c552e802267bfcd3 |

The two original renditions yielded the same 37 characters. The EPUB is an additional cross-check on the publisher’s edition. The dated archived HTML suffices to replay this work if the current EPUB is revised. The package stores only receipts and offsets. Its canonical SHA-256 is `0cdff8788cba56c80fa6588d90dc79422e9abdb314963d15a88eb8d1e97506a9`. It contains two sources and two sentences. Previous freezes using the one-work Aozora receipt can still replay that exact edition. [Combined receipts](external-selection-v2.json) · [Aozora source review](external-literary-selection.md)

```sh
python3 scripts/external_selection.py docs/external-selection-v2.json --replay
python3 scripts/external_selection.py docs/external-selection-v2.json --show --check-publisher
```

Supply a restored release’s own `external-selection.json` as the path to retrieve its selected sentences for annotation. The checks make read-only requests and keep source bytes in memory.
