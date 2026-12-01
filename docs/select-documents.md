# Select sentences from a small set of Japanese documents

Give the filter complete pages with their original line breaks. It checks punctuated sentences individually and uses the two adjacent source sentences to assess a plausible unpunctuated line. The output is private material for annotation and may include sensitive personal information. Disclosure is assessed in context during the [reading-annotation step](reading-and-review.md#sensitive-disclosures-at-annotation-time). One command processes a JSONL file or standard input. The [setup instructions](reproduce-selection.md#prepare-the-environment) describe the local environment and models.


Private working data defaults to the ignored `local-data/` directory in this checkout. Set `YOMI_DATA_DIR` to use another location. Run the examples from the repository root.
```sh
state="${YOMI_DATA_DIR:-$PWD/local-data}"
python="$state/runtime/selection-py311/bin/python"
"$python" -B scripts/select_documents.py - --models "$state/models" <<'JSONL'
{"id":"conversation","text":"先生が笑って答えました。\n「そうですよね。」\n僕も笑って答えました。"}
{"id":"menu","text":"TOP\n人気のコメント(10)\nNEXT"}
JSONL
```

The invented conversation supplies three eligible sentences before the document minimum. The command produces no sentence output.

For FineWeb2 batches destined for annotation, run the local spam models after the URL and text rules and before sentence selection. The command below uses the calibrated family, fallback and document classifiers from the local audit, plus the archive of locality templates. Keep the inputs that should compete for the same three verbatim places together in one invocation. This entry point holds a modest batch in memory.

```sh
umask 077
spam_runtime="$state/diagnostics/blocklist-survivor-audit"
spam_config="$spam_runtime/selection-runtime-config"
review="$state/benchmark-fineweb2/word-salad-1000/reviewed-selection.json"
archive="$state/benchmark-fineweb2/spam-recall-audit-20261120/reprint-archive.sqlite"
export PYTHONPATH="$state/runtime/spam-native:$spam_runtime/classifier-deps${PYTHONPATH:+:$PYTHONPATH}"
"$python" -B scripts/select_documents.py pages.jsonl --models "$state/models" \
  --word-salad-review "$review" --spam-locality-archive "$archive" \
  --spam-family-config "$spam_config/family-config.json" \
  --spam-family-config "$spam_config/family-additional.json" \
  --spam-unrouted-config "$spam_config/fallback-config.json" \
  --spam-document-config "$spam_config/document-config.json" --spam-workers 6 \
  --document-window --summary counts.json > selected.jsonl
```

The model configs, classifier dependencies, review and archive are project-local inputs. See [throughput setup](#local-spam-screening-throughput) to build the optional hashing accelerator or adjust the worker count. The [100,000-sentence collector](../scripts/sample_retained_100k.py) is a separate tool for sentence-quality sampling over a larger fixed frame.

For an annotation batch, `--document-window` draws up to 20 consecutive entries from each document's quality-passing sentences in source order. Source passages that failed quality checks can lie between those selected sentences. When more than 20 are eligible, a hash of the fixed seed and document ID chooses the start independently of the order in which other documents are processed. The uncapped output remains available for quality and coverage diagnostics.

Use the union of these windows as the default sampling frame for requests for a fixed number of corpus sentences. For a random sentence sample, draw uniformly without replacement from that frame with a separate recorded seed. A larger draw uses the same per-document windows. The frame can be streamed from the quality-passing occurrences without writing out the full corpus. Keep the source snapshot, quality policy, and window seed fixed when comparing draws.

In a local replay of 677 documents, including previously reviewed spam examples, the slow models rejected 16 additional pages. Three of those pages had sentences that would otherwise have reached annotation. The 23 omitted sentences came from a comment thread, a monthly blog archive, and a short personal blog post. The last two contained natural prose. A model-based exclusion is a corpus-selection decision. Confirming spam still requires checking the page.

Each line of input has a unique string `id` and a string `text`. Supply `url` when available so host-specific evidence can be used. For an original page in the pinned FineWeb2 snapshot, supply its integer `fineweb2_row` to reproduce its native context-sampling rank and occurrence-specific checks. Other IDs receive stable local ranks. Reordering the same batch preserves membership. Page URLs and omitted sentences are excluded from the output. The Python interface is `select_documents(documents, models)`, which returns the selected records and the same aggregate counts. [Runnable entry point](../scripts/select_documents.py)

## Decisions in order

| Omission counter | What the native filter does |
| --- | --- |
| `corpus_source_exclusion` | Omits the corpus-quality URL scopes listed below before spam screening in the document selector. The quality-only sampler applies the same exclusions. |
| `publisher_blocklist` | Omits pages in registered URL scopes with corroborated spam campaigns. A page on any other source enters the ordinary text checks. |
| `word_salad`, `lexical_templates`, `locality_templates` | Apply the text rules, document specialists, and archived locality-template comparisons. The real-estate specialist looks for repeated valuation or contact requests and explicit referrals from mortgage advice to a branch visit. |
| `spam_families`, `unrouted_spam`, `spam_document` | Screen surviving documents with the family, fallback and whole-document models in that order. A blocking score excludes the entire page. |
| `headline_navigation` | Counts fragments omitted from previously reviewed headline-feed URL scopes after document spam screening. These exact URL scopes identify a page format that supplies no continuous article. |
| `social_keyword_roundup` | Omits sentence candidates from two verified social roundup scopes. Original page captures identify the individual accounts and link their posts. |
| `document_line_wrap` | Checks the complete source before extracting sentences. A token or verb ending spanning a joined newline rejects the entire document. |
| `guarded` | Selects independently acceptable punctuated sentences from the original page and checks both neighbors for plausible unpunctuated lines. Browser, login and paywall prompts, sharing cards, related-content lists, and clipped market-report openings are removed before the five-sentence minimum is applied. |
| `latin_prose` | Removes sentences with a run of four or more Latin-script words before later quality checks. Repeated substantial Latin-script passages can trigger whole-document exclusion. |
| `literary_document` | Omits the document when sustained classical grammar is supported by the distribution of historical forms across the page. |
| `historical_sentence` | Removes individual sentences with clear historical kana, consistently older large `つ` spellings, or identifiable classical quotations. |
| `polished` | Checks encoding damage, reviewed spam campaigns and sentence quality. A semantic match to a reviewed campaign requires corroborating passages. |
| `precision` | Checks directory boilerplate. On pages with evidence of repeated wording, the local Rinna fluency model examines whether neighboring passages fit together. Reviewed text-quality exceptions still apply. |
| `boundary` | Removes a right-hand fragment when a narrowly defined line wrap indicates that the sentence began on the previous line. |
| `locality` | Checks a verified tutoring campaign against the source paragraph and the location printed on the page. A place name by itself contributes no omission. |
| `reviewed_omissions` | Checks previously adjudicated malformed occurrences by their signed FineWeb2 identity and surface. |
| `interword_space_sentence` | Removes the sole candidate with a space inside an annotation unit. |
| `interword_space_document` | Removes all remaining candidates from a document when two or more distinct sentence occurrences have that evidence. |
| `identical_surface_cap` | Limits each exact sentence to three contexts across this batch, preferring different documents. The production limit competes across its full inventory. |
| `japanese_repeat_document` | Omits all selected sentences from a document if two share the same Japanese-only text after normalization. |
| `document_minimum` | Omits documents with fewer than five remaining sentences. |
| `document_window` | For annotation batches, omits the eligible sentences outside the document's selected window. |

Counts identify the first stage that omitted each occurrence. Reports contain only aggregate stage counts and the surviving occurrences. A physically complete sentence can be lost when its context is too short. For instance, a stand-alone title or a one-sentence input supplies little evidence about its neighbors. This stage selects source sentences for later reading annotation.

The document-level check joins only newlines immediately between Japanese characters, including marks such as `々` and `ー`. It keeps newlines between two katakana characters, counting `ー` as katakana for this purpose. Both whitespace checks use raw Sudachi B with the core dictionary. Flag a gap inside a token or at a boundary between a compatible verb form and one of the checked endings. The list covers past, polite, negative, passive or potential, causative, and the connective endings `て／で` and `ば`. It is maintained independently of reading annotation. For pages above Sudachi's input limit, the newline check examines up to 256 characters on each side of every eligible boundary. Source offsets and text for accepted pages come from the original input. [Detector](../scripts/document_line_wrap.py)

For horizontal spaces between Japanese characters, temporarily remove the spaces and run the same check. This covers `シル エット`, `わか る`, and inflected forms such as `売買さ れる`. `自由 に` and `エラー メッセージ` remain eligible when the tokens stay separate. Count hits over all quality-passing candidates before choosing the document window. [Detector](../scripts/interword_space.py)

Keep the exclamation mark in `Yahoo!` within the same sentence, including before a particle or a service name. A physical line break or later punctuation can still end the sentence. For `モー娘。` and `モーニング娘。`, probe the text without the embedded period. Keep the sentence together if Sudachi tags a particle starting at that position. Preserve all original punctuation and offsets. [Sentence splitter](../scripts/fineweb_pilot.py)

The standalone `python scripts/document_line_wrap.py pages.jsonl` command reports diagnostic evidence by document ID and source line number. Its heuristics include dictionary evidence, repeated physical line widths, and breaks after dependent clauses.

The historical-language check uses original spellings. Old glyphs absent from exact SudachiDict-core 20260428 lookup support the page decision alongside grammar. An isolated old glyph or a contemporary phrase such as `おそるべし` has no rejection rule of its own. On a modern page, a sentence containing `してゐた` or a recognizable classical quotation can be removed by itself. The remaining sentences count toward the ordinary document minimum. [Historical-language rules](../scripts/historical_japanese.py)

The sentence rule applies after width normalization and includes titles such as `You Are So Beautiful`. Expressions such as `B to B`, `Q & A`, and `OK` fall below the threshold. Whole-document screening uses runs of at least six words. A fragment contributes toward rejection if these runs contain at least 22 Latin letters and either contain at least 40 Latin letters or contain at least as many Latin letters as Japanese characters. Whole-document rejection requires at least two such fragments and a total of at least 100 Latin letters in six-word runs, amounting to at least one quarter of the page's Japanese character count.

The model assets and inference are local. At first use in a process, the semantic campaign matcher retrieves the **six pinned reference pages** through sparse range reads and constructs its reference features in memory. This requires network access to that snapshot. The running cost is local computation and those six source reads. End-to-end checks used the installed assets.

The ordinary batch applies the registered locality campaign rule. Looking for *new* location-substituted copies elsewhere in a larger collection requires a reference index over that collection. The existing [geographic index](../scripts/template_index.py) supports that separate operation. Reviewed corpus supplements, the optional BCCWJ-guided subsampling experiment, and the corpus-wide competition for verbatim places belong to constructing a specified collection. [Pinned production stages](reproduce-selection.md) · [Site-preserving thinning experiment](restored-thinning-breadth.md)

## Corpus source exclusions

These exclusions cover each domain and its subdomains. Entries on shared blog services cover the named account and its descendants.

| Domain | Reason for exclusion |
| --- | --- |
| `13domyhomework2.com` | Fortune-telling copy stitches together unrelated household and relationship fragments. |
| `acnekin.hatenadiary.jp` | Roughly joined skincare and product keywords interrupt unrelated phrases on this account. |
| `adef.es`, `best-massage-chair-reviews.biz`, `koodakeparsi.com`, `richardanthonyevans.com`, `sgdinc.com`, `teknolojikhaber.xyz` | Generated catalogue pages interleave unrelated products and, in several cases, unrelated clinical or editorial text. |
| `afp-luzech-labastideduvert.net` | A car-valuation page repeatedly substitutes model and enquiry terms inside unrelated phrases. |
| `akefallstrom.se` | Archived Japanese pages contain stitched promotional prose. |
| `ahjc.in` | An Indian college domain carries a Japanese page that combines apparel and unrelated product reviews. |
| `airbornetechnologies.in` | Japanese model-kit listings pull in unrelated nutritional supplements and consumer reviews. |
| `also-wedding.com` | Unrelated debt-relief keywords appear within mechanically rewritten hair-removal copy. |
| `amoxil365.com` | Neighborhood and employer names are inserted into unrelated sentences. |
| `anabaptistpeacecenter.com`, `eduarddeguardiola.net`, `lascco.com`, `markusenmetal.com`, `registrostoricomx5.it`, `seniorcare.ie`, `wsbradford.com`, `xgirlstages.mahdollinen.info` | Generated listings combine Japanese retail material with unrelated products, recipes, or other copied text. |
| `animeshow.xyz` | Numbered media pages embed unrelated matchmaking prose within listings. |
| `amoxicillind6j.com` | Multiple job-change pages substitute the title phrase into unrelated prose. |
| `asthmanow.net` | A location-specific dating page splices rewritten prose with a list of unrelated local shops. |
| `andyostrowski.com` | Numbered affiliate paths carry repeated dating snippets spliced inside the same article. |
| `artificialinsanity.net`, `filmowy.biz` | Generated routes stitch software, language-learning, and unrelated search snippets together. |
| `apbkp.s98.xrea.com` | Multiple pages on the hosted account repeat a localized recruitment template. |
| `atelierclub-joiedecreer.fr` | Product titles and descriptions from unrelated categories are interleaved. |
| `atcon.ru`, `keystone.edu` | Subdomain pages combine unrelated Japanese retail catalogue entries. |
| `autohausvick.net` | A dated page interleaves loan advertisements with unrelated Japanese entertainment extracts. |
| `bay.uijin.com`, `jppsvw.web.app` | Named hosted accounts combine fiction, forum replies, or editorial text under unrelated search headings. |
| `become.co.jp` | Product listings assemble retailer descriptions and prices across shopping categories. |
| `beginner-husband.com` | The sampled manga spoiler and recap pages contributed a disproportionate number of sentences. |
| `blackpurlbda.com` | Japanese pages contain assembled promotional copy on a domain formerly used by a Bermuda yarn shop. |
| `bossardet.com` | A generated golf query list includes mechanically stilted purchase solicitations. |
| `bidbroker.biz` | Two archived URLs contain automatically assembled hair-removal keyword collages. |
| `braveelements.com` | Live-chat search queries are inserted mid-sentence throughout a Japanese promotional page. |
| `buy-propecia-online24.com` | A cosmetics catalogue includes unrelated excerpts about social insurance. |
| `casino-experten.com`, `crossculture.tokyo`, `gaygamescologne.com`, `promanhorizon.com` | Japanese casino pages splice promotional copy with unrelated sources or copied navigation. |
| `c3d.xyz`, `xn--jp-l83avjo26kbwcn27i4cta.xyz` | Search-query terms replace unrelated words inside Japanese sentences. |
| `charliebakerlive.com` | Four pages reuse the same loan promotion with different municipality fields. |
| `championhouse.biz`, `olimp14f2.xyz` | Unrelated keywords appear inside otherwise coherent insurance or first-person prose. |
| `chausenvoi.vn` | Classified ads and unrelated retail feedback are assembled under an opaque Japanese product query. |
| `cleanforestproject.org`, `fuzzibunzworld.com`, `p3colorado.org` | The sampled Japanese pages consist of adult search-keyword collages. |
| `cnbloggercon.org` | Japanese gaming pages stitch material under multiple source brands. |
| `cualestuhuelga.net`, `desguacesgv.com`, `discount-solaire.com`, `startupweekendgdl.org` | Generated Japanese pages contain adult search-term collages. |
| `danikent.com` | Japanese excerpts are inserted into a Chinese book-search keyword collage. |
| `davidbrowntractorclub.com` | The captured job-seeking article repeatedly substitutes an unrelated phrase inside sentences. |
| `djmaza.site`, `facileforms.biz`, `joseinomikata.xyz`, `xn--gmq3oz0v78qvkdfzau69b.xyz` | Geographic or product fields are inserted into repetitive affiliate templates. |
| `deolink.in` | Japanese travel prose about Ishigaki is interrupted by unrelated merchandise. |
| `desivillagerestaurant.com` | Clipped passages from FX sales copy are stitched together on a domain associated with a restaurant. |
| `dooin.wer05pe.xyz` | A review combines incompatible product names and switches to an unrelated income pitch. |
| `drsofienayadi.com` | A generated product URL assembles unrelated instrument listings and feedback. |
| `duanvinhomeslieugiai.xyz` | Numbered pages splice media catalogue copy with unrelated promotional prose. |
| `edu-nv.ru` | Excluded from the Japanese corpus at the parent-domain level. The sampled page pasted unrelated merchandise into a camera-filter description. The domain also hosts the municipal education portal and its services. |
| `eine-kleine-nachtmusike.com` | Two moving-company landing pages substitute different locality and company fields into the same ad. |
| `elephantdiet.xyz` | A Japanese dieting page mixes unrelated names and search phrases within sentences. |
| `epicoh.org` | A station-specific supplement promotion includes fabricated location relevance and empty restaurant fields. |
| `ferihaindia.com` | The sampled casino page combines keyword lists, forum fragments, and promotional text. |
| `farmaccidentdigest.com`, `interstellarstudios.com`, `projectappetite.com`, `taylorsartandsoul.com` | Generated Japanese pages consist of adult search-query collages. |
| `fasthomeequityloan.net`, `intense-illusions.net`, `jeuxjeu.com`, `tango.pw`, `tedximperialcollege.com` | Query phrases and product keywords repeatedly interrupt otherwise unrelated sentences. |
| `finefoodrecepi.com` | A restaurant-specific reservation template makes booking claims despite missing key fields. |
| `fotoful.net`, `mdsalerno.it` | Generated retail routes concatenate Japanese fashion or equipment keywords and clipped snippets. |
| `forumula.biz` | The sampled locality page repeats financial copy from the multi-domain machine-rewrite campaign. |
| `freelawreferral.com`, `inannarbor.com`, `kermanasansor.com` | Japanese merchandise entries and unrelated content are joined under opaque product routes. |
| `flisolsaopaulo.org` | Japanese telecommunications and insolvency copy appear on a former São Paulo software festival domain. |
| `gbtholding.com`, `socksess.net` | Generated pages concatenate Japanese adult search keywords. |
| `gencmynet.com` | Four locations share the same bank loan pitch with municipality names swapped. |
| `geinoujin.info`, `premiergifts.eu`, `seriouschristianity.org` | Sampled pages compile unrelated editorial or promotional extracts within the same article. |
| `gwwl1.cn` | Chinese product terms repeatedly interrupt Japanese construction excerpts on a subdomain. |
| `headlinerstoledo.com` | A generated page concatenates unrelated location and adult search queries. |
| `hisfashionhighness.com`, `michlagos.com`, `webmasterlondon.com` | Generated retail routes paste merchandise into unrelated fashion, diary, or business text. |
| `hakata-food.jp` | Locality pages recycle a machine-rewritten loan pitch. |
| `hensaiulncy3.hatenablog.com` | The account's sampled loan article repeatedly scrambles word order and replaces nouns. |
| `hybea.jp` | The site specializes in hydrogen-water beauty and lifestyle coverage, and sampled attachment extracts consisted of clipped article teasers. |
| `ieshugroger.com` | A dating template combines location and profile fields. |
| `ilfov.djc.ro` | The regional subdomain carries a synthetic Japanese luxury-goods keyword collage. |
| `infiniumpools.com` | Japanese shop instructions are interrupted by unrelated imported-merchandise listings. |
| `indianabola.com`, `mergulhomania.com`, `mimizan-rugby.com` | Japanese search-query fragments are joined into adult keyword collages. |
| `himabu.xyz` | Cosmetics keywords replace unrelated words throughout an otherwise ordinary article. |
| `howellbladesmith.com` | Geographically substituted crab sales pages reuse mechanically rewritten copy. |
| `humanhairwigsstore.com` | A generated subdomain interleaves Japanese casino queries with unrelated sports excerpts. |
| `invite-project.eu` | A product listing interleaves jewelry, food, cosmetic and homeware feedback. |
| `isabelle-gerbaud-realisatrice.fr` | An opaque product page combines an electrical catalogue with unrelated marketplace text. |
| `isansouzoku.co` | The inheritance referral portal adds generic local descriptions to regional specialist directories and funnels readers to listings. |
| `j2tiae97jxi.hatenadiary.com`, `rnec6djredyplola37otu.hatenablog.com` | The archived spam is attributable to the individual blogs. |
| `jessieknadler.com` | Two Japanese pages consist of adult search-keyword collages on a domain formerly advertised as a US author's website. |
| `jdih.nttprov.go.id` | A legal-document subdomain carries unrelated spliced tool and fashion listings. |
| `jiuhg.hatenablog.com` | This account's sampled page splices unrelated descriptions or titles into sentences. |
| `joefairless.com` | A generated retail route splices listings and feedback about unrelated belts. |
| `kaitori-search.net`, `xn--nbk857hpkffynmx8b9uc.com` | Locality-specific buyback pages recycle sales copy with location fields swapped. |
| `kaikeisi17.s25.xrea.com`, `xn--vbku40l2d4aca.com` | Generated URLs carry locality-specific tax or car-scrappage pitches. |
| `kanelbread.net` | A yoga-wear page embeds the description of an unrelated phone case. The bakery uses `kanelbread.jp`. |
| `kerilea.net` | The sampled renovation page inserts unrelated prefectures and search phrases inside sentences. |
| `killerofdemons.com` | Two archived Japanese URLs reproduce the same search-keyword collage format. |
| `kirwaninstitute.org` | Location templates mix regional computer or plumbing pitches with unrelated advice. |
| `kirakira-music.com` | A page combines a paint listing with an unrelated Japanese fitness explanation. |
| `know-are.com` | The archived Japanese material is assembled promotional text on a domain previously associated with a Thai education organization. |
| `lacoloquial.com` | Multiple unrelated products fill slots in the same affiliate testimonial. |
| `lidaanneelliott.com` | One product page mixes air conditioner specifications with automotive and electronics copy. |
| `lzzj.online` | Scrambled Japanese technical text contains broken product and specification fields. |
| `mamasovetuet.ru` | A generated Japanese page stitches together game listings, technical snippets, and unrelated questions. |
| `magnoninternational.biz`, `steroidinjection.biz` | Location-specific commercial queries are inserted into Japanese automotive or phone copy. |
| `marinelacoste.com` | The sampled FX pages recycled generic broker and trading copy. |
| `marketingeye.jp` | Two locality pages use the same heavily rewritten loan text and switch to a detective-service pitch. |
| `maja.tokyo`, `marcjacobssale.asia`, `szhi-tech.com` | Casino search phrases are interleaved with unrelated news or technical articles. |
| `mate-bulic.com` | The sampled subdomain interleaved pachinko and casino search terms with unrelated news text. |
| `michinorimaru.com`, `osc-accessories.com` | Topical phrases are substituted inside unrelated Japanese sentences in the sampled beauty articles. |
| `msohm.s98.xrea.com` | The named hosted account publishes variants of a localized recruitment pitch. |
| `my-lifeplus.net` | The archived marriage-agency copy contains repeated broken word substitutions. |
| `nakano463.webcrow.jp` | The hosted account assembles separate appraisal pages for different building ages and floor plans. |
| `nanpagirls.xyz` | Multiple pages embed unrelated advice and shopping copy in media catalogue text. |
| `night-work.sakura.ne.jp` | The account publishes localized recruiting copy with interchangeable occupation and pay fields. |
| `ny-love.jp` | Multiple pages replace words in ordinary prose with unrelated adult keywords. |
| `nyangeresecondary.com` | A thin commercial landing page inserts prefecture and municipality fields into a drug-sales template. |
| `newmediafest.net`, `xn--3ckya4b4d5bvcw666a8mxc.xyz` | The reviewed pages reuse the established localized recruiting template. |
| `oldhickorycountryclub.net` | Cash-advance search queries are stitched into a Japanese article body. |
| `oliverpennington.com` | Unrelated Japanese forum exchanges are assembled as one article on a former campaign domain. |
| `onlinepokiesoz.com`, `rufedaali.com` | Casino pages combine copied snippets, keyword lists, or unrelated source material. |
| `onlinecarinsurancequoteslgd.com` | Japanese forum posts are stitched into an apparent article on an unrelated domain. |
| `opus.co.nz` | A former New Zealand engineering domain carries stitched Japanese dictionary snippets. |
| `passionfitlife.com`, `pre-ventfeeders.com` | The Japanese pages contain automatically assembled commercial material. |
| `petpawsessions.com` | Multiple archived URLs splice unrelated articles under interchangeable product headings. |
| `placehub.co` | Venue extracts lose identifying labels and recommendation lists carry recurring promotional copy. |
| `planetchrisbrown.com` | An archived loan page inserts locality fields and generic sales text into a repeated template. |
| `project-tina.com` | Four different locality pages reproduce the same driver's-school loan pitch with place-name and geographic fields swapped. |
| `royalty-free-photography.com` | Archived pages combine republished reporting or product descriptions with unrelated merchandise. |
| `rossellinifilm.com`, `saaveaa.com` | The reviewed Japanese pages concatenate search phrases into incoherent text. |
| `siamoarch.it` | Distinct Japanese product listings splice unrelated merchandise into information about call centres. |
| `sikutyenbisuyd.xyz` | Multiple clothing articles insert long product names into otherwise unrelated sentences. |
| `smoothjazz931.com` | A location-targeted hair-loss pitch inserts unrelated words into sentences. |
| `sportingspirit.xyz` | The same affiliate-review structure is reused across unrelated products. |
| `staging.jazz.com.pk` | Three synthetic Japanese product routes occur on this specific staging subdomain. |
| `summerhibiscus.biz` | Cosmetic keywords replace unrelated words throughout everyday prose. |
| `suejeffers.org` | The sampled Japanese page consists of an adult search-query collage. |
| `takoyaki.hamamatu.org` | A generated page splices video headings into otherwise unrelated Japanese chiropractic material. |
| `thedeserttrail.org` | Japanese health prose contains systematic word substitutions and broken compounds. |
| `tokei321.xyz`, `tpi.ac.ru`, `waterwaysvet.com` | The reviewed pages interleave Japanese product listings and incompatible excerpts. |
| `tourismireland.jp` | Skincare terms repeatedly replace unrelated words in first-person prose. The official Japan tourism launch cited `ireland.com`. |
| `trustxalliance.com` | A Japanese page interleaves training prose with unrelated clothing and watch listings. |
| `ttraeurope2012.org` | The archived Japanese page splices unrelated comments mid-sentence. |
| `tsg-kaiserslautern-kegeln.de` | An opaque route joins unrelated employment, shopping, and entertainment snippets. |
| `type.jp` | Job listings repeat generic recruitment advice and navigation copy across employers. |
| `christianlouboutincc.com`, `urbanfleadesign.com`, `xn--jp-l83avjo26k2fa460jom8cvwa.xyz` | Systematic keyword substitutions damage original Japanese sentences. |
| `vrfqcxpy.seesaa.net` | Two pages reuse a location-specific recruitment pitch. The archived Matsumoto page ends with an unrelated shopping query. |
| `vizzac.com` | Japanese casino and cryptocurrency text is stitched together with unrelated boilerplate. |
| `wsiraga.hatenadiary.jp` | Multiple entries splice fragments about hair coloring with broken connections inside sentences. |
| `xn--1-07tv79idsc.kir.jp` | An account-specific recruitment template splices in fruit sales and vocational training copy. |
| `動画フル.biz` (`xn--sdk1b204no02a.biz`) | Film-title pages repeatedly funnel readers to streaming trials. An archived page contains an AccessTrade link. |
| `zesprion.com` | A Japanese watch retailer's text is interrupted by computers, clothing, and other unrelated products. |
| `bluepalms.info`, `certifiedhandyman.com`, `pqtlabs.com` | Generated pages compile unrelated sale or product search queries. |
| `jutiva.wiki`, `plantwatch.org`, `5320love.info`, `therepublicanunderground.com` | Sampled pages splice unrelated games, academic, finance, or television excerpts. |
| `cheapairmax2015salea2.xyz`, `datumoukouka1.work`, `nanatip.xyz`, `thec-list.biz`, `chapel-of-hope.org`, `generalni-stavka.info` | Japanese sales or advice copy contains systematic word replacements or unrelated keywords. |
| `ocean16.asia` | A generated subdomain mixes Japanese casino keyword phrases with unrelated news. |
| `fiebfoundation.org`, `nutrizionista.cloud`, `sailingtv.ro`, `shaabi.org` | Generated Japanese retail pages interleave unrelated marketplace or product descriptions. |
| `bcvvw.s98.xrea.com` | The hosted account repeats a recruitment pitch with locality and work-category substitutions. |
| `kepulauannias.com`, `bestdatingsitesreviews.net` | Multiple captured pages reuse promotional wording across unrelated products or municipalities. |
| `network-mountain-forest.org` | Tool specifications interrupt unrelated copy promoting financial trading. |
| `crossbows-bolts.com`, `thekeyhoereport.com` | Generated pages combine adult search queries and unrelated locality terms. |
| `seynod-rilh.com`, `issbut.net` | Product, sport, or place names repeatedly interrupt unrelated Japanese sentences. |
| `art-nft.host`, `kzovmx.co` | The sampled pages stitch short excerpts together around repeated search terms. |
| `renolit-alkorplan-touch.fr` | An opaque route from a French pool-liner domain assembles unrelated Japanese merchandise. |
| `revys.net` | Three captured pages reuse the same dating pitch with different municipality names. |
| `1001videogamesyoumustplay.com`, `funderful.org` | The Japanese pages string together unrelated adult search queries. |
| `guypearcefan.net`, `lot-different.work`, `xn--fx-1b4aw32pntn6xexoi463bibu.xyz` | Systematic word replacement or copy splicing corrupts Japanese sentences. |
| `facebookvideoindir.me`, `saintjohns1834.org` | Location fields are inserted into generic phone reservations or job promotions. |
| `greenmoneyrecordings.com` | The sampled pages reuse the same affiliate-pitch structure across unrelated products. |
| `bleach-network.com`, `ilconcertoaccademico.com`, `improvcomedy.org`, `spipartiet.org` | Generated listings splice Japanese merchandise into unrelated products or editorial prose. |
| `nottinghamartsmela.org`, `thurrockharriers.co.uk` | Generated routes concatenate excerpts from several sources under unrelated search terms. |
| `fi4e2o.warabuki.net`, `voyeurmyanyclipscom.gearhostpreview.com` | The sampled hosted accounts splice unrelated news, recruitment, or advertising fragments. |
| `14last.gob.jp`, `21jyun.coresv.net`, `22iiko.awe.jp` | The hosted account trees reuse complete clauses with service names and demographic fields swapped. |
| `haertsfelder-imkerschule.com`, `bodyglo.co`, `nutrimatt.it`, `boreal-plus.ro` | Generated pages on German, Canadian, Italian, and Romanian sites reproduce Japanese marketplace listings or splice unrelated retail material into other prose. |
| `bbraffaela.it`, `gamessexwindows.online` | Search terms or product names are concatenated or inserted into unrelated phrases. |
| `estivada-rodez.org`, `citynewspk.com`, `castkiller.com` | Captured Japanese product endorsements reuse affiliate boilerplate with product fields substituted. |
| `mavehjr.s100.xrea.com`, `jaldastyle.com`, `akarujun.silk.to` | Generic recruitment, used-car, or fortune-telling text is repeated around location fields. |
| `xn--vuqs0d4wbxev91bm0rs59dw7r.com`, `ezc4.me`, `gknfe.online` | Generated product or media routes paste unrelated commercial text into articles. |
| `cbanva.com`, `mukimibyebye.tokyo`, `thepriceofstones.com`, `shatteredsun.net`, `wannaberichtoowebdirectory.info` | Repeated keyword substitutions disrupt otherwise unrelated Japanese prose. |
| `thestrangestman.com`, `pspdatingsim.fail`, `lylacosmetics.com`, `haloleewayne.com` | Generated pages combine unrelated Japanese and English search excerpts. |
| `ddel.ma`, `doingallright.work`, `tararrel.com` | Opaque paths assemble clipped or copied Japanese marketplace entries. |
| `phildennison.net`, `gregolettouniformes.com.br`, `everashleymusic.com` | Generated pages splice distinct moving stories, software answers, or media excerpts under one unrelated heading. |
| `fishinforfashion.com` | Different product routes attach a product-specific headline to copied fashion prose. |
| `mexicozakka.com` | The apex and a generated subdomain both insert casino search terms into unrelated reporting. |
| `airmaxpascheros.biz`, `brandnuproject.com`, `computerwatermark.com` | Independent locality routes confirm repeated dating or loan pitches, with geography and related fields swapped. |
| `2014burberryfactoryoutlet.com`, `barharborcoffeehound.com`, `wgs1129.undeinosa.com` | Opaque product routes assemble Japanese retailer descriptions, shopping data, or unrelated excerpts. The Ninja hosting exclusion covers the individual account. |
| `espritbeaute.com` | Unrelated place and finance terms are joined as Japanese search queries. |
| `wikivx.biz` | Five other captured pages insert different media titles into the same dating-advice page structure. |
| `casino-sounds.com`, `pizzerialaeuropea.es` | Keyword-based crypto and gambling pitches are published on generated landing pages. |
| `lunarmediatwo.com`, `medmenhamvillagehall.com`, `tgjqnqt.icu` | Generated pages splice unrelated retail, editorial, or search excerpts. |
| `khryst.net` | Archived pages repeatedly scramble the vocabulary of Japanese beauty and streaming posts. |
| `amcthewalkingdeadseason6.com`, `bluegrassltd.com` | Archived captures splice unrelated travel and retail excerpts or corrupt compiled product copy. |
| `delhiinaday.com`, `massiliappart.com`, `toresetclickhere.com` | Archived captures combine unrelated Japanese search phrases or insert them into otherwise unrelated prose. |
| `lawfoundguilt.net`, `samsarpg.com` | The sampled pages reuse generic affiliate-review copy across downloadable products. |
| `byhandgiveaways.com`, `genkiwalk.info` | Different routes repeat the same dating or financing pitch with geographic fields substituted. |
| `micaclub.ch`, `physiokinetixwellness.com`, `rnn.com.do` | Generated retail routes combine unrelated listings, reviews, or editorial excerpts. |
| `tokyo360.net` | Several categories and dates repeat the same generated PHP archive structure and combine unrelated snippets. |
| `alainstange.net`, `inower.pommernblog.de` | Opaque paths join unrelated retail descriptions. The latter exclusion covers the observed subdomain. |
| `edutecknia.com`, `rightreads.com` | The sampled pages combine unrelated promotional material or generated search text. |
| `disbudpar.ttukab.go.id`, `ecogreen.congthongtinbds.com` | The sampled subdomains host Japanese product copy that alternates with unrelated prose. |
| `fenoxendustriyel.com`, `map-lex.ru`, `viviendarural.net` | Captured pages splice marketplace text or dating promotions into unrelated Japanese material. |
| `gollumlives.com`, `tanmydinhhotel.com` | Locality-specific landing pages repeat a generic promotion or insert unrelated appraisal material. |
| `dailymunshiganj.com`, `divergenciacolectiva.org`, `fraumeise.ch`, `onedayinlrgv.org`, `pcmkramatjati.or.id`, `vltz.de` | Archived product routes splice Japanese merchandise and unrelated text. |
| `deadlyink2015.org`, `fernandoamat.com`, `the-latter-rain.com`, `vilaorfila.com.ar` | Captured pages show repeated templates or joined search queries for appraisal, dating, or shopping. |
| `benad.info`, `iletaituneluciole.com` | Captured pages reuse recruiting or affiliate prose with location or product fields substituted. |
| `codeschnipsel.net`, `dacornerradio.com`, `li-terra.kiev.ua`, `zlyvmr.xyz` | Captured pages combine unrelated Japanese search results, retail reviews, or other excerpts. |
| `amsterdamworldjazzcity.com`, `manvidronahidalgo.com` | Archived pages reuse the same offer across locality fields or stitch incompatible first-person accounts into promotions. |
| `alkwasser.net`, `silviagrijalba.com`, `telecomwriting.com`, `tradexinfo.com` | The captures combine copied retail or health material with unrelated promotional text. |
| `mock.sumry.xyz`, `sites.mixh.jp`, `gd5.ppoi.me`, `bankmas.emasqiuqiu.org` | The captured subdomains inject keywords into unrelated captions or splice promotional snippets into their pages. |

These exclusions cover the listed paths on the exact host, with or without `www.`.

| Scope | Reason for exclusion |
| --- | --- |
| `greenkeiba.info/site/` | The pages reuse a review introduction to pitch horse-racing prediction services. |
| `orientacionemprendedores.com/entryNNNN.html` | Four-digit entry pages reuse the same hair-removal salon recommendations and prices across different queries. |
| `post.nghiatu.com/ja/post/` | The Japanese mirror republishes translated Q&A and technical articles, including pages with broken inline formulas. |
| `grentoria.jp/<digits>/` | Numbered manga recaps reuse the same manga-app promotion. The numeric root path is matched with or without a trailing slash. |
| `hk.search.yahoo.com/mobile/s` | The captured mobile results page joins unrelated multilingual search snippets. |
| `accespourtous.org/senrigan-uranaishi/` | Fortune-teller profiles repeat the same phone consultation bonus and signup pitch. |
| `asobi-manabi.jp/category/静岡県` | The locality route is repurposed for dating pitches. The domain previously served a Japanese educational project. |
| `betty.jp/happymail01/` | The reviewed account directory contains localized dating spam on the former 2Style hosting service. |
| `crystalcruises-japan.com/cat-{funny,public}/<digits>.php` | Two archived casino pages use these category and numeric PHP route forms. |
| `d-age.jp/` with an `オフパコ…について` or `素股…について` slug | Ten archived pages on these routes show systematic word substitutions. The domain is documented as a historical Japanese media publisher. |
| `ishii-dental.net` dated `フィナステリド…について` routes | The sampled entry replaces terms in unrelated prose with hair-loss drug keywords. The host is listed for a dental clinic. |
| `kaitori-watch.com/p-<prefecture>/<locality>/…` | Archived locality routes recycle watch appraisal copy without consistent location-specific substance. |
| `kato-souken.jp/Arthrogastra/aphotic<digits>.html` | The captured path combines unrelated merchandise and editorials. The host is used by a Japanese construction company. |
| `missuniversejapan.com/xx/` | The route joins unrelated sources around the same keyword. The organizer previously used the hostname for a Japanese pageant site. |
| `shingakunet.com/searchList/` | School search results reuse listing and FAQ templates with counts, tuition ranges, and enrollment figures filled in for each search. |
| `hokusho-fudousan.jp/story/` | Real-estate brokerage case studies reuse a customer profile, consultation, and sales proposal format across branches. |
| `tokyo-outlaws.org/cat-knowledge/` | The sampled page compiles unrelated gambling snippets. The hostname was previously used for Japanese reporting. |
| `waverunner-fan.com/訳あり` | The reviewed page is a spam entry. Yamaha's archived material corroborates the site's historical Japanese event coverage on a separate route. |

### Reviewing misses by retained sentence

To measure contamination in the selected corpus, take 500 sentence occurrences from the full selection output of each fresh set of FineWeb2 source groups. Inspect representative passages and the sampled sentence in each distinct source document, then read the surrounding text in plausible cases. A long page can supply many drawn sentences. Report both the number of affected documents and the number of sampled sentences from those documents.

Confirm clear automatic assembly using evidence such as mechanical word substitution across unrelated paragraphs, unexpanded template fields, or repeated title slots inside unrelated copy. Look at other archived URLs before choosing a domain scope. Apply document exclusions before extracting new sentences. Record the full selector fingerprint and use it to verify that consecutive clean draws used the same implementation.

The long spun-diary check looks for regular paragraph lengths and sentence counts, then requires at least four distinct source phrases across at least four paragraphs. The phrases must come from the recurring diary material seen across unrelated domains. Length and paragraph layout also occur in authentic material, so they only decide which pages need the phrase comparison.

### Reviewing misses in the lightweight document screen

Draw 500 documents from fresh source groups after the current lightweight screen. Use the local models and whole-document evidence to review suspicious captures. Check whether each confirmed miss already has a specialist finding and whether the finding is allowed to block the document. For a proposed generalization, replay other captured matches from different domains and inspect structurally similar controls. Use source exclusions when the archived material supports the domain, account, or path scope. Replay sentence selection to measure the effect on corpus yield, then draw a fresh batch with the updated screen.

The lightweight screen recognizes repeated English search phrases spliced into Japanese gambling prose, gambling keywords mixed with scraped file or table identifiers, flattened search results that retain mixed source metadata, PHP search routes with tab-delimited query metadata, and reusable affiliate and retail sales frames. The retail doorway rule requires a numeric route, a repeated product title, and the combined device-list and entry prompt. A separate rule checks bulk product listings inserted into unrelated prose on opaque URLs. The recruitment rule checks for repeated trial-entry job phrases, generic earnings claims and referral language in the same post.

### Finding new affiliate templates

1. Draw a fresh, fixed-seed batch of source groups and replay the current fast document screen and sentence selector. Record the FineWeb2 revision, selector fingerprint, and groups used. Count distinct surviving URLs and retained sentences by hostname or by blog account on shared platforms.
2. Rank possible templates using evidence across several URLs. Look for repeated pitches near the start or end of the text, title and location substitutions, stable URL patterns, and a repeated referral destination or offer. Normalize numbers and whitespace for comparison. Shop names, campaign terms, and referral links are clues for review.
3. Review different pages inside the proposed scope and a few neighboring paths. Use archived HTML when the extract cannot distinguish body text from navigation, recommendations, or advertising. Verify the referral destination or affiliate disclosure where available, and record the sampled evidence and any uncertainty. Ordinary search and booking listings stay outside this review.
4. Replay each proposed exclusion on source groups that supplied additional examples. Report document-stage survivors and currently retained sentences in the proposed scope, with the review examples and any useful writing it would remove. Start the human review with scopes that remove the most low-value retained text. A low-yield scope can still save document screening work.
5. Add approved scopes to the corpus-quality exclusions and keep the reviewed URL families and examples for later regression checks. Start the next pass from fresh groups. Keep some randomly drawn survivors in review alongside the ranked candidates to pick up patterns without familiar referral terms.

For the 500-document survivor audit, draw from the documents that pass the current fast screen and review whole-document evidence for the flagged leads. Check the candidate domain's historical and current publishing activity. Exclude the domain tree when the Japanese material is an unrelated automated campaign, and use account or route scopes on shared platforms and sites with credible Japanese publishing. Record each batch's filter fingerprint and reset the zero-case streak after any update.

## Publisher blocklist

The initial registry covers the verified prefecture-and-municipality routes on eight exact hosts. Across those scopes, 80 distinct archived URLs contained variants of repeated water-delivery, car-appraisal, or matchmaking copy. A scope entry records the pinned FineWeb2 revision and the original row numbers for its evidence. A root page, unrelated path, or different subdomain passes this publisher stage and proceeds to the text checks. The summary reports the registry digest and the number of pages omitted under each scope. [Blocklist and evidence rows](../scripts/spam_publisher_blocklist.json)

Additional scopes cover verified date archives, numbered posts, cached headline feeds, a comic lookup page that appended unrelated Q&A, and keyword routes that stitched together clipped news and lifestyle articles. Date archive entries require an exact documented path and a calendar-form `m` query, with optional pagination. Numbered posts require the verified stem, digit count, and any registered filename suffix. Exact-query scopes require the documented endpoint and one nonempty query value under the registered key. Certification-offer scopes require an exam code, Japanese offer wording, and a six-digit field. On two corroborated hosts, the same fields appear in reverse order, with an exam filename after the Japanese offer wording and six-digit field. Generated earnings pages use fixed-width category and content slots. The station loan routes require the same prefecture and numbered group to recur in the path, with the lender campaign's verified filename suffix. The clinic rewrite scope covers four corroborated folders and dated, numbered treatment article slugs. The auction scope covers the corroborated two-digit lot pattern. Each shape is registered on the exact host where the campaign was corroborated.

Across 295 added scopes, 1,005 spam records from the archive or random draws corroborate the exclusions. Three scopes use exact date and number patterns from sites that assembled unrelated Q&A threads. A blog that published unrelated snippet collages gets a scope limited to its observed publication minute and year. Several nine-digit feed routes contain multiple kinds of assembled headlines, including video, gossip, forum conversations, finance, and job listings. The headline feed scopes cover verified eight- or nine-digit URLs on specific hosts. They include automatically assembled forum headlines and unrelated story clips. Other scopes cover exact numbered social search pages and dated news posts pasted above a repeated loan promotion. A mirrored image feed scope requires the verified directory and five-digit post format. Retail scopes cover verified item-code formats, including two formats observed in retailer review queries on a school subdomain. The school entry page and ordinary named queries remain eligible. Translated articles with mismatched questions and answers have a separate scope for the verified question URL format. In a replay with the URL blocklist turned off, the text filters let 90 of the 1,005 records pass. The URL filter left 18 of the originally inspected archive pages eligible. Some pages from the original comparison now fall in newly verified date archives. Name-fortune pages share a route with readable pages, so the filter looks for a mechanically assembled compatibility section in the text.

For corpus audits, pass `--publisher-blocklist` to `validate_spam_coverage.py scan`. The historical `--source-evidence` option still replays the earlier publisher allowlist for comparisons.

## High-recall word-salad filter

Pass `--word-salad-review` to enable the high-recall spam screen. Before sentence selection, the filter uses the local review of 1,000 documents tied to the pinned FineWeb2 revision and checks for copied corrupt passages, exam links and codes in Japanese prose, and repeated malformed text patterns. Include `fineweb2_row` for source pages with known row numbers.

The screen applies the content specialists before sentence quality and the exact-copy cap. The specialists compare template variants across the input batch and can reject a document based on evidence anywhere in its text. Routine extraction artifacts such as review footers are omitted at their original offsets when selecting sentences. A captured page made entirely of headline cards or clipped attachment widgets can have extraction marks over its full length. A venue page with several independent descriptions remains eligible when the crawl has lost the names of nearby places. The original headings and links can resolve this distinction. [Archived source checks](spam-extraction-provenance.md) The summary counts documents by spam stage and attributes all source fragments of a rejected document to that stage. These fragment counts include text that might also have failed a later sentence-quality check.

When reviewing misses and adding rules, require clear evidence of automated generation or assembly. Repeated template fields, substituted query terms, or conflicting product identities can support that judgment. Ordinary topic changes and standalone extraction artifacts are handled during sentence selection.

```sh
review="$state/benchmark-fineweb2/word-salad-1000/reviewed-selection.json"
"$python" -B scripts/select_documents.py pages.jsonl --models "$state/models" \
  --word-salad-review "$review" > selected.jsonl
```

### How the structural specialists transfer across sites

The specialist checks the full captured document before extracting sentences. Several recurring campaigns can be recognized after the author name, product, city, site or URL number changes.

| Pattern | Evidence needed for a decision |
| --- | --- |
| Local recruitment and search pages | The same offer or audience reappears in interchangeable location slots and unrelated searches are inserted into the pitch. Concrete job details provide counterevidence. |
| Generated name fortunes | An age-by-age profile repeatedly fills paired person, item and place fields with mechanically composed values. A horoscope, name or stroke count alone is insufficient. |
| Rewritten clinic pages and corrupted retail listings | Repeated definitions accompanied by broken joins, or product metadata together with repeated intrusions inside Japanese words. Ordinary technical vocabulary and a price alone carry no verdict. |
| Manufactured endorsements and replies | A sequence of interchangeable sales claims, individually corroborated clauses copied from independent product pitches, or a generated video frame with a stock reply structure. |
| Headline feeds, social roundups, image attachments and venue directories | A capture consisting entirely of headlines, a keyword-selected social roundup or clipped widgets can be omitted from sentence selection. Separate intact descriptions of nearby places can still be eligible when the crawl loses their headings. |

In the reviewed headline networks, 165 existing exact-host URL scopes retain their sentence exclusions. The document screen also evaluates each page for separate evidence of spam. The original URL boundaries apply, including path shapes and numeric widths. Two verified social roundup scopes also retain their original URL boundaries and receive a separate source-format reason. On other hosts the filter can recognize the same format from the captured text. [Source-scope implementation](../scripts/spam_publisher_blocklist.py)

Two independent draws from the pinned Japanese FineWeb2 source gave the following counts. The draws used 100 and 64 groups of 256 raw documents, disjoint from one another and from the earlier audit groups. Review covered every new whole-document spam match. Original HTML was used where extraction could explain the pattern.

| Outcome of the generalized rules | First draw | Replication |
| --- | ---: | ---: |
| Raw documents | 25,600 | 16,384 |
| Reviewed as clearly automatically assembled spam | 49 | 26 |
| Headline lists, keyword-based social roundups, or image-attachment widgets | 141 | 59 |

The 75 spam matches comprise 55 locality or recruitment pages with substituted fields, eight staged product endorsements, five generated name fortunes, four mechanically rewritten clinical pages and three corrupted retail pages. One endorsement triggered two tests and counts once. For the corroborated endorsement check, two different promotional passages must match reviews of different products on different reference publishers. Reference fingerprints cover six products on five publishers. This also recovered historical row 85641210, a pitch that substituted a public-speaking course into phrases borrowed from three other products. [Endorsement evidence implementation](../scripts/spam_endorsement_reuse.py)

With the previous production filter applied to the original first-draw groups, 46 of the 49 spam matches were already rejected. The three additional exclusions were two local loan pages (252932735 and 289317232) and one generated name fortune (399824582). Three headline lists also passed the previous filter and are now omitted during sentence selection. In a separate grouped replay of 139 headline lists, 20 still received spam predictions from older filters. These predictions illustrate a remaining source of false positives. This audit establishes transfer to fresh examples of these mechanisms. It does not measure the prevalence of spam among documents that pass the current filter.

The optional `--spam-family-config` applies the catalog, locality, excerpt assembly, affiliate, and rewrite scorers to documents that enter the corresponding family. The scorers use full-document features and check every raw fragment as a context center, including material that may fail subsequent sentence quality checks. A blocking score at any center excludes the document. The JSON file supplies a `model` path and a `thresholds` object with one value per fitted family. Repeat the flag to combine fitted scorers. Relative model paths resolve from each config file. The selection summary records the effective thresholds, file hashes, and per-family omission counts.

The optional `--spam-locality-archive` checks for reused commercial prose on different municipality routes on the same host. It takes the local SQLite index of captured FineWeb2 pages and reads their archived text. Japanese and romanized names and numbered routes can start the comparison. An ordered match over several substantive clauses and evidence of the locality swap support an omission. The selection summary records the archive hashes and how many pages were omitted.

The optional `--spam-unrouted-config` applies local models to documents outside all named families using the same raw context centers. A blocking score makes the document ineligible. Its JSON object maps model paths to score thresholds. The optional `--spam-document-config` checks structure and topic continuity using excerpts distributed across the full page. Its JSON object supplies a `classifier` path, `layout` and `joint` thresholds, and an optional integer `center_seed`. The classifier also uses one raw context center per page, chosen reproducibly within the same batch. The summary records the seed and omission counts. Load classifier exports made for the selection runtime. This runtime pins NumPy 1.26.4, so an export must load under that version as well as the scikit-learn version used to fit it.

Use `scripts/word_salad_filter.py pages.jsonl --review "$review"` to process whole documents independently of the sentence selector and its models. It writes surviving JSONL documents to standard output and aggregate page counts to standard error. Omit `--review` from that command to run the text rules alone. In the Python sentence selector, pass a `WordSaladFilter` instance as `word_salad`. [Word-salad filter](../scripts/word_salad_filter.py)


### Local spam screening throughput

Pass `--spam-workers 6` to parallelize local model scoring. The default is one
process. Batches, model thresholds, and the document-center draw stay fixed.
Each worker can load its own copy of the models, so reduce the worker count on
machines with limited memory.

For faster character n-gram hashing on macOS or Linux, build the optional
extension with the same Python executable used for selection:

```sh
"$python" scripts/build_spam_hash.py
export PYTHONPATH="$state/runtime/spam-native${PYTHONPATH:+:$PYTHONPATH}"
```

The build requires a C++17 compiler. The output goes under the configured private
data directory. When the extension is absent, selection uses scikit-learn's
existing hashing path.
