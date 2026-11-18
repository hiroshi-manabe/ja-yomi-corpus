# Raspberry Pi setup in selected Q5 sentences

Q5 retained one informative configuration detail from a genuine Raspberry Pi setup tutorial on a site distinct from all five sites in the earlier loss study. The sentence reports the default keystrokes for switching the Japanese input method. It refers to a figure, and its subject is clear from the preceding paragraph. We found no selected standalone setup instruction across multiple publishers in this bounded search. [Original loss study](matched-precision-coverage.md) · [Earlier substitute search](technical-news-survivors.md)

## What actually survived

The tutorial contributed three Q5 sentences. Two mention Raspbian. One compares the desktop appearance with the previous version. The other describes the earlier shutdown icon. Both are intact technical observations. The operating-system name alone triggers both the device and setup vocabulary searches. The third sentence, about the default key bindings, contains neither cue. It was found by checking the entire selected inventory of the source page.

The surrounding tutorial describes powering the board with its SD card, opening the regional settings and finding the input-method control. We checked those neighboring positions against the original ordered Q5 entries. All three actions occur in spans Q5 omitted. The selected key-binding sentence gives a configuration value and relies on context to identify the setting.

A second source, from the already reserved frame, mentioned the device elsewhere. Its only retained sentence asks about radio range. Neither the center nor the two fragments on either side give a Raspberry Pi setup procedure.

## Search scope

| Source frame | Selected documents | Selected occurrences | Source recovery result |
|---|---:|---:|---|
| Previously reserved rows in the first 9 completed shards | 2,871 | 6,011 | One source on a different site from the original losses. Its selected center concerns radio range. |
| URL search over 16 predetermined assessed groups in each of the first 12 completed shards | 45,893 | 97,359 | One page, three saved centers. Two matched both lexical classes. All three were then reviewed. |

The first search used the existing 25 reviewed substitute rows, the six-shard precision preflight and both line-wrap reservations. It covered 11,129 source rows across 111 groups with saved occurrences. It examined all selected occurrences on device-related public pages in that frame, including centers without a device name. The URL search covered 192,000 source documents in 192 groups. It checked selected documents whose decoded URL contained a device marker. Numeric or unrelated URL slugs can hide other tutorials. The frames can overlap and their counts should be read separately.

All checked centers were matched to their original Q5 offsets and UTF-8 text digests. Each reviewed page passed the source qualification, whole-source privacy and fragment checks. Before displaying the newly identified tutorial, we reserved its 32-row source neighborhood, verified it was outside its shard’s final rejected-review group and committed the reservation. No other document from the wider URL search was opened for contextual review. [Committed reservation](raspberry-pi-review-reservation.json) · [Aggregate counts and verdicts](raspberry-pi-coverage.json)

An independent replay of **all 267,747 precision occurrences in the first twelve shards**, including pages with opaque URLs, found six selected centers containing the spelling `Raspberry Pi` on five documents and at least four coarse sites. It found two centers with `ラズパイ` on two sites and none with `ラズベリーパイ`. These exact-spelling counts establish support outside the single contextually verified tutorial. They cannot tell whether the other centers give setup instructions. [Complete twelve-shard spelling counts](expressive-precision-first12.json)

## Replay

From the project root in the pinned Python 3.11.13 environment, use the state directory holding the guarded, polished and precision inventories.

```sh
python -B scripts/raspberry_pi_survivors.py "$state" --show
python -B scripts/raspberry_pi_survivors.py "$state" --url-shortlist
python -B scripts/raspberry_pi_survivors.py "$state" --review-registered --show
```

The first command uses only older reserved rows. The second regenerates the fixed URL frame and verifies its two hits against the pre-review reservation without printing source text or coordinates. The third opens the single reserved source and indicates which surrounding sentences were selected. Omit `--show` for aggregate-only output. The URL group seed is `setup-slug-202611191904`. The earliest final auditor applying the new reservation is Git revision `ab770c3dc8202c92c59a2451a567cbc3bde88cdb`. The combined-policy CLI takes both `--line-wrap-masks` and `--locality-mask` as before and binds the new reservation in `prior_raspberry_pi_reservation_sha256`. [Search procedure](../scripts/raspberry_pi_survivors.py) · [Final audit](../scripts/audit_final_selection.py)
