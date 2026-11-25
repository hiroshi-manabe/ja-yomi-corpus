# Lost headings in PlaceHub and Plusme

Ten documents previously counted as automatically assembled spam have an identifiable source for their abrupt topic changes. Their original HTML labels the individual venues or links to separate stories. The Japanese texts and HTML stay outside the repository.

## PlaceHub nearby places

The seven original audit decisions and the later promotion from round 63 cover eight different venue records. In the original capture of each URL, the primary venue is followed by a heading of the form “〈venue〉の近くにあるプレース”. Each nearby business has a name, address and link to its own record. All 57 paragraphs in the corresponding FineWeb2 documents matched an entire original description after NFKC normalization and removal of whitespace. Fifty matched descriptions of neighboring places and seven matched the main venue. For one udon restaurant, every surviving paragraph describes a neighbor.

For example, the record for かなわ presents 麦酒屋るぷりん as its own venue at `/places/136874`, followed by a separate introduction to 馳走 啐啄 at `/places/170846`. FineWeb2 preserves their descriptions but omits both headings and destinations. On the museum page, the description of 岐阜公園 likewise belongs to a separately linked nearby park.

The extraction review classified these venue collages as advisory findings. Corpus selection now excludes the entire `placehub.co` domain tree. Venue extracts frequently lose the names and links that identify the subject of each blurb, and the themed lists repeatedly include sitewide promotional copy. These are corpus source-quality exclusions.

## Plusme image attachments

The source for both previously blacklisted records is a WordPress JPEG attachment. The HTML contains an actual image at the attachment’s main position. Under the heading 関連記事 each record links ten separately named related posts. The second page links the stories 私も早く会いたい and おもいやり算 to different URLs. FineWeb2 omitted the central image and flattened the teasers. The source scope `plusme.info:story-attachment-splices` was withdrawn, and the specialist that recognizes clipped story and quote fragments on these attachment URLs is advisory.

The historical spam replay, including the URL blocklist, template checks, locality archive, family models, fallback and document model, accepted all eight PlaceHub records and both Plusme records. It returned no sentence-exclusion spans for them. This replay concerns these ten documents and predates the corpus source-quality exclusion.

## Original captures

Each link identifies a compressed Common Crawl WARC containing the original response. To retrieve only the indicated record, send an HTTP `Range: bytes=FIRST-LAST` header using the inclusive interval in the last column and decompress the returned record with gzip. The archive’s WARC-Target-URI and capture timestamp identify the page independently of the current website.

| Round | FineWeb2 row | Site and path | UTC capture | WARC byte range |
| ---: | ---: | --- | --- | --- |
| 2 | 88285367 | `placehub.co/places/237435` | [2017-06-22 20:59:24](https://data.commoncrawl.org/crawl-data/CC-MAIN-2017-26/segments/1498128319902.52/warc/CC-MAIN-20170622201826-20170622221826-00623.warc.gz) | `316869432-316881279` |
| 16 | 182083631 | `placehub.co/places/166670` | [2017-01-19 19:34:30](https://data.commoncrawl.org/crawl-data/CC-MAIN-2017-04/segments/1484560280730.27/warc/CC-MAIN-20170116095120-00055-ip-10-171-10-70.ec2.internal.warc.gz) | `219689303-219701159` |
| 16 | 182083958 | `placehub.co/places/232139` | [2017-01-24 13:33:01](https://data.commoncrawl.org/crawl-data/CC-MAIN-2017-04/segments/1484560284411.66/warc/CC-MAIN-20170116095124-00265-ip-10-171-10-70.ec2.internal.warc.gz) | `230216330-230227909` |
| 19 | 56878502 | `placehub.co/places/112240` | [2017-08-23 08:31:10](https://data.commoncrawl.org/crawl-data/CC-MAIN-2017-34/segments/1502886117911.49/warc/CC-MAIN-20170823074634-20170823094634-00219.warc.gz) | `328654738-328665546` |
| 21 | 279305920 | `placehub.co/places/68920` | [2016-10-25 17:35:19](https://data.commoncrawl.org/crawl-data/CC-MAIN-2016-44/segments/1476988720238.63/warc/CC-MAIN-20161020183840-00209-ip-10-171-6-4.ec2.internal.warc.gz) | `200868361-200879856` |
| 30 | 134428810 | `placehub.co/places/500004` | [2019-02-22 08:37:51](https://data.commoncrawl.org/crawl-data/CC-MAIN-2019-09/segments/1550247514804.76/warc/CC-MAIN-20190222074154-20190222100154-00238.warc.gz) | `195688601-195700182` |
| 63 | 165307419 | `placehub.co/places/190111` | [2017-06-25 07:30:47](https://data.commoncrawl.org/crawl-data/CC-MAIN-2017-26/segments/1498128320443.31/warc/CC-MAIN-20170625064745-20170625084745-00312.warc.gz) | `309618673-309630063` |
| 65 | 64074574 | `plusme.info/post-1252/attachment/1268/` | [2021-12-07 02:27:53](https://data.commoncrawl.org/crawl-data/CC-MAIN-2021-49/segments/1637964363332.1/warc/CC-MAIN-20211207014802-20211207044802-00281.warc.gz) | `519159465-519172961` |
| 67 | 385526642 | `placehub.co/places/26295` | [2017-01-21 08:59:52](https://data.commoncrawl.org/crawl-data/CC-MAIN-2017-04/segments/1484560281001.53/warc/CC-MAIN-20170116095121-00361-ip-10-171-10-70.ec2.internal.warc.gz) | `225936480-225948899` |
| 83 | 228533071 | `plusme.info/post-668/attachment/670/` | [2021-05-18 08:38:05](https://data.commoncrawl.org/crawl-data/CC-MAIN-2021-21/segments/1620243989756.81/warc/CC-MAIN-20210518063944-20210518093944-00509.warc.gz) | `488183735-488198595` |
