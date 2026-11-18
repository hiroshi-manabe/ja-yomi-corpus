# A public-domain literary supplement from Aozora Bunko

One sentence from 芥川龍之介’s 1921 short story 『好色』 was selected from Aozora Bunko after the FineWeb2 chapter search found no verified adult-fiction passage. In part three, 「雨夜」, the courtier 平中 notices the scent of the court lady 侍従’s hair and skin. The selected sentence is intact, nonexplicit third-person narration. It comes from the encounter itself, with the historical spelling and punctuation of the edition preserved. It contributes one work, one author and one example of adult desire in literary fiction. A later supplement adds one contemporary author and work. [Contemporary source review](contemporary-literary-selection.md) [Read the story](https://www.aozora.gr.jp/cards/000879/files/90_14976.html) · [FineWeb2 chapter search](literary-chapter-search.md)

## Genre and whole-work review

The work appeared in *改造* in October 1921. The catalogue assigns it Japanese fiction classification NDC 913. The narrative introduction identifies its protagonist as a portrait drawn from older tales. The following sections stage his courtship, the rainy-night encounter, a conversation between his acquaintances and his final disillusionment. The account involves fictionalized historical court figures. The selected sentence relates to the courtier and the court lady. A teenage attendant elsewhere in the work acts as a messenger and is absent from this sentence. Reading the whole work and the surrounding paragraph established that the passage belongs to the narrative and contains no report of an identifiable private person's circumstances. The classification of this specific story as literature of adult desire is supported independently by Song Hyunsoon’s study of its classical sources, treatment of 平中 and chapter structure. [Aozora bibliographic card](https://www.aozora.gr.jp/cards/000879/card90.html) · [Song, 2011, pp. 277–297](https://doi.org/10.18075/jcs..37.201101.277)

## Rights and attribution

Aozora’s catalogue marks both the original work and the author’s copyright flags なし. Akutagawa died on 24 July 1927. The work is public domain in Japan. Aozora’s terms for expired works permit reproduction, redistribution and changes to ruby notation. The bibliographic fields in the manifest are a selection of Aozora Bunko’s catalogue data, credited to Aozora Bunko under CC BY 4.0. The edition was transcribed from the 1968 first printing of 筑摩書房『現代日本文学大系　43　芥川龍之介集』 by j.utiyama and proofread by かとうかおり. The electronic file was released on 19 January 1999 and revised on 1 March 2004. The selection preserves its original words. [Aozora terms for texts and catalogue data](https://www.aozora.gr.jp/guide/kijyunn.html) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [Agency for Cultural Affairs, term of protection](https://www.bunka.go.jp/seisaku/chosakuken/hokaisei/kantaiheiyo_chosakuken/1411890.html)

## Recovering the selected sentence

The manifest contains the reviewed book, source and paragraph hashes, and sentence coordinates. The SHA-256 of its canonical JSON is `ba2f0f3f56b2b31f195594a7c5842836db3c0ef51fe72372c3d4cea35c484b90`. It identifies a separate external selection that final assembly can bind through `external_selection_sha256`. The archive stores the manifest with the final freeze, and restoration checks both its policy binding and sentence counts. The source work remains at its public repository. [External selection and original credits](external-selection.json)

| Coordinate in the original member | Value |
| --- | --- |
| Work, archive and member | Aozora 000090, 90_ruby_1292.zip, koshoku.txt |
| Unicode code point interval | [7305, 7338) |
| Shift_JIS byte interval | [14270, 14336) |
| UTF-8 sentence BLAKE2b-128 | 56e6ecd325bdc53f0d6b126fbec4c284 |

Offsets start at zero at the beginning of the complete member, including the title, notes, CRLFs and original ruby markup. The span ends just after the original 句点. It contains no ruby markup. The context receipt is the SHA-256 of the entire containing paragraph encoded in UTF-8, preserving leading whitespace and all ruby marks and omitting the CRLF. At selection time the official archive and three forks of the historical Aozora source repository produced identical compressed bytes. Replay uses one Git revision for both the compressed catalogue and the compressed work, verifies the full original member, checks the credit and rights fields, and verifies both offset systems and the surrounding paragraph. [Official archive](https://www.aozora.gr.jp/cards/000879/files/90_ruby_1292.zip) · [Pinned work archive](https://github.com/tknf/aozorabunko/blob/e15e8593ab4a17ff97c42f6bd795f9c5ef4b0e5b/cards/000879/files/90_ruby_1292.zip) · [Pinned Aozora catalogue](https://github.com/tknf/aozorabunko/blob/e15e8593ab4a17ff97c42f6bd795f9c5ef4b0e5b/index_pages/list_person_all_extended_utf8.zip)

Run the first command to check the source and report counts. Run the second to return the verified original sentence and coordinates for annotation. Supply the final or restored directory’s copy of `external-selection.json` to operate directly on that freeze. Both commands read the public source in memory.

```sh
python3 scripts/external_selection.py docs/external-selection.json --replay
python3 scripts/external_selection.py docs/external-selection.json --show
```

Python callers can pass the parsed manifest to `external_selection.verify(data, replay=True)` for totals or `external_selection.resolve(data)` for verified surface records. Each surface record carries the source name, work ID, half-open character offsets, BLAKE2b digest and original surface.
