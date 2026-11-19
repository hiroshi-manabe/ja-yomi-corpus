# A standby Aozora sentence for 時代考証

野村胡堂 uses the exact spelling 時代考証 in section two of his essay 『随筆銭形平次　15 捕物小説は楽し』. He is a different author from the four in the active external selection. The option supplies one independently sourced occurrence on Aozora’s existing host if the full selection has a gap. Its status is **standby**. The full-corpus count will determine whether it is needed. [Original essay](https://www.aozora.gr.jp/cards/001670/files/56321_60031.html) · [Candidate receipt](aozora-period-authenticity-candidate.json) · [Current four-work inventory](external-selection-v4.json)

> 時代考証もやかましくいわれるが、私はあまりこだわらないようにしている。

The essayist describes the freedom he takes with period detail in Edo-set detective stories. This complete first-person sentence opens its paragraph. The following sentences compare the genre with kabuki and explain how period dialogue might sound to contemporary readers. The complete five-section essay was checked for privacy. It discusses the author's literary career, published work, public figures, family recollections and readers. The family reminiscences include bereavement without a medical history or an allegation about a private individual. The candidate contains only his view of writing. A second contextual check independently confirmed its boundaries, meaning, and both offsets against the official ZIP. The 8,019-code-point source member contains one literal 時代考証 and zero 時代考證. [Original essay](https://www.aozora.gr.jp/cards/001670/files/56321_60031.html)

## Edition, rights and provenance

Aozora lists 野村胡堂 as sole author and gives 14 April 1963 as his date of death. The pinned catalogue marks both work and author copyright flags なし. The Japanese original is public domain in Japan. 嶋中書店’s 20 July 2004 first printing of 『銭形平次捕物控（三）酒屋火事』 is the transcription’s source edition. Aozora identifies 同光社’s 1954 『銭形平次捕物全集　別巻』 as that edition’s parent. 特定非営利活動法人はるかぜ transcribed the text and noriko saito proofread it. The work archive was revised on 23 November 2019. Aozora permits redistribution and changes to ruby for expired works. The selected catalogue fields are credited to Aozora Bunko under CC BY 4.0. The receipt identifies the edition, credits and changes for future annotation. [Official work card](https://www.aozora.gr.jp/cards/001670/card56321.html) · [Aozora reuse terms](https://www.aozora.gr.jp/guide/kijyunn.html) · [Catalogue-data licence](https://creativecommons.org/licenses/by/4.0/) · [Agency for Cultural Affairs on protection terms](https://www.bunka.go.jp/seisaku/chosakuken/hokaisei/kantaiheiyo_chosakuken/1411890.html)

Two reviewers independently checked all five sections for identifiable nonpublic sensitive information and cleared the source. The Japanese protection period ended on 31 December 2013. International distribution would require a separate territorial rights assessment. A foreign work still under copyright in its country of origin on the applicable restoration date can qualify for U.S. protection. [Agency for Cultural Affairs, scope of the term extension](https://www.bunka.go.jp/seisaku/chosakuken/hokaisei/kantaiheiyo_hokaisei/pdf/r1408266_05.pdf) · [U.S. Copyright Office, Circular 38B](https://www.copyright.gov/circs/circ38b.pdf)

| What is verified | Value |
| --- | --- |
| Work / member | 056321 / `15torimono_shosetsuwa_tanoshi.txt` |
| Code points, zero-based, end-exclusive | [3970, 4005) |
| Original Shift_JIS bytes, zero-based, end-exclusive | [7740, 7810) |
| SHA-256 of the official and pinned ZIPs | `363782be873bb745e109bc3e7ae3b38fb8a2ce840cfc7794d5ed33ec7871fd8f` |
| SHA-256 of the selected sentence in UTF-8 | `b3bc66e8b3adc04589698e7636c601b39d7b61233ad177f3620101baec49980f` |
| SHA-256 of the canonical standalone receipt | `50b5377cf3681c02c903ab6cf102a7e125164dbe8eab8e4352c22a378b32d46a` |

The live publisher ZIP and the historical Git snapshot matched byte for byte. The coordinates include the title, transcription notes, ruby and original CRLFs before the selected sentence. The project’s Aozora replay verifies the original member, the whole containing paragraph, the two spans and the rights/edition catalogue row. [Official ZIP](https://www.aozora.gr.jp/cards/001670/files/56321_ruby_59986.zip) · [Pinned ZIP](https://github.com/tknf/aozorabunko/blob/e15e8593ab4a17ff97c42f6bd795f9c5ef4b0e5b/cards/001670/files/56321_ruby_59986.zip) · [Pinned catalogue](https://github.com/tknf/aozorabunko/blob/e15e8593ab4a17ff97c42f6bd795f9c5ef4b0e5b/index_pages/list_person_all_extended_utf8.zip)

Run from the repository root to replay this standalone option in memory and print the one verified sentence. The pinned candidate digest supplies its separate review provenance.

```sh
PYTHONPATH=scripts python3 -B - <<'PY'
import hashlib
import json
import urllib.request
from pathlib import Path
import external_selection as aozora

receipt = json.loads(Path("docs/aozora-period-authenticity-candidate.json").read_bytes())
assert aozora._sha(aozora.canonical(receipt)) == "50b5377cf3681c02c903ab6cf102a7e125164dbe8eab8e4352c22a378b32d46a"
row, = aozora._replay(receipt, aozora._download)
assert hashlib.sha256(row["surface"].encode()).hexdigest() == "b3bc66e8b3adc04589698e7636c601b39d7b61233ad177f3620101baec49980f"
with urllib.request.urlopen(row["source_url"], timeout=60) as source:
    assert aozora._sha(source.read(4_000_001)) == receipt["works"][0]["zip_sha256"]
print(row["surface"])
PY
```
