"""Select Japanese sentences from their raw source using only form, context and quality."""
from collections import Counter, defaultdict
from functools import cache
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
import unicodedata
from urllib.parse import unquote, urlsplit

import assemble_selection as assembly
import campaign_matcher
import directory_boilerplate
import document_line_wrap
import encoding_quality
import fluency_gate
import historical_japanese
from html_entities import has_html_entity
import interword_space
import line_wrap_profile
import latin_prose
import precision_policy
from quality_models import Campaigns, Fluency
from quality_passages import Document
from passage_methods import source_fragments
import refine_selection
import selection_manifest as manifest
import source_snapshot as source
import surface_polish
import tutoring_reuse


POLICY_VERSION = "ja-yomi-quality-only-v11"
MINIMUM_SENTENCES_PER_DOCUMENT = 5
OMISSIONS_HASH = "3efd9cb64be825171372023531c62a1b817fe768de1114af605a7f97295ba049"
ROOT = Path(__file__).resolve().parents[1]
SOURCE_EXCLUSION_STAGE = "corpus_source_exclusion"
DOCUMENT_LINE_WRAP_STAGE = "document_line_wrap"
EXCLUDED_SOURCE_DOMAINS = frozenset({
    "1-rs.com",
    "1001videogamesyoumustplay.com",
    "13domyhomework2.com",
    "14last.gob.jp",
    "2014burberryfactoryoutlet.com",
    "21jyun.coresv.net",
    "22iiko.awe.jp",
    "2dehandsauto.net",
    "30namatak.xyz",
    "5320love.info",
    "acnekin.hatenadiary.jp",
    "adef.es",
    "affittacamerehelios.com",
    "afp-luzech-labastideduvert.net",
    "ahjc.in",
    "airbornetechnologies.in",
    "airmaxpascheros.biz",
    "ajaxdaddy.com",
    "akarujun.silk.to",
    "akefallstrom.se",
    "alainstange.net",
    "alkwasser.net",
    "also-wedding.com",
    "amcthewalkingdeadseason6.com",
    "amoxicillind6j.com",
    "amoxil365.com",
    "amsterdamworldjazzcity.com",
    "anabaptistpeacecenter.com",
    "andyostrowski.com",
    "animeshow.xyz",
    "apbkp.s98.xrea.com",
    "apsscresults.net",
    "art-nft.host",
    "artificialinsanity.net",
    "asthmanow.net",
    "atcon.ru",
    "atelierclub-joiedecreer.fr",
    "autohausvick.net",
    "bankmas.emasqiuqiu.org",
    "barharborcoffeehound.com",
    "bay.uijin.com",
    "bbraffaela.it",
    "bcvvw.s98.xrea.com",
    "become.co.jp",
    "beginner-husband.com",
    "benad.info",
    "best-massage-chair-reviews.biz",
    "bestdatingsitesreviews.net",
    "bidbroker.biz",
    "blackpurlbda.com",
    "bleach-network.com",
    "bluegrassltd.com",
    "bluepalms.info",
    "bodyglo.co",
    "boerderijtussendehagen.nl",
    "boreal-plus.ro",
    "bossardet.com",
    "brandnuproject.com",
    "braveelements.com",
    "buy-propecia-online24.com",
    "byhandgiveaways.com",
    "c3d.xyz",
    "casino-experten.com",
    "casino-sounds.com",
    "castkiller.com",
    "cbanva.com",
    "certifiedhandyman.com",
    "championhouse.biz",
    "chapel-of-hope.org",
    "charliebakerlive.com",
    "chausenvoi.vn",
    "chaussurembtpascherfr.com",
    "cheapairmax2015salea2.xyz",
    "checkonpresents.com",
    "christianlouboutincc.com",
    "citynewspk.com",
    "cleanforestproject.org",
    "clubmidnight.net",
    "cnbloggercon.org",
    "codeschnipsel.net",
    "computerwatermark.com",
    "crossbows-bolts.com",
    "crossculture.tokyo",
    "cualestuhuelga.net",
    "dacornerradio.com",
    "dailymunshiganj.com",
    "danikent.com",
    "datumoukouka1.work",
    "davidbrowntractorclub.com",
    "ddel.ma",
    "deadlyink2015.org",
    "delhiinaday.com",
    "deolink.in",
    "desguacesgv.com",
    "desivillagerestaurant.com",
    "disbudpar.ttukab.go.id",
    "discount-solaire.com",
    "divergenciacolectiva.org",
    "djmaza.site",
    "doingallright.work",
    "dooin.wer05pe.xyz",
    "drsofienayadi.com",
    "dstorrs.com",
    "duanvinhomeslieugiai.xyz",
    "ecogreen.congthongtinbds.com",
    "edu-nv.ru",
    "eduarddeguardiola.net",
    "edutecknia.com",
    "eine-kleine-nachtmusike.com",
    "elephantdiet.xyz",
    "epicoh.org",
    "espritbeaute.com",
    "estivada-rodez.org",
    "everashleymusic.com",
    "ezc4.me",
    "facebookvideoindir.me",
    "facileforms.biz",
    "farmaccidentdigest.com",
    "fasthomeequityloan.net",
    "fenoxendustriyel.com",
    "ferihaindia.com",
    "fernandoamat.com",
    "fi4e2o.warabuki.net",
    "fiebfoundation.org",
    "filmowy.biz",
    "finefoodrecepi.com",
    "firstnightsiouxfalls.org",
    "fishinforfashion.com",
    "flisolsaopaulo.org",
    "forfx.net",
    "forumula.biz",
    "fotoful.net",
    "fotografie.valnerinaonline.org",
    "francisfriends.org",
    "fraumeise.ch",
    "freelawreferral.com",
    "froabercromfitchmagasinn.info",
    "funderful.org",
    "fuzzibunzworld.com",
    "gambling-official.com",
    "gamessexwindows.online",
    "gaygamescologne.com",
    "gbtholding.com",
    "gd5.ppoi.me",
    "geinoujin.info",
    "gencmynet.com",
    "generalni-stavka.info",
    "genkiwalk.info",
    "girls-the-gathering.net",
    "gknfe.online",
    "gollumlives.com",
    "gopherdrool.com",
    "greenmoneyrecordings.com",
    "gregolettouniformes.com.br",
    "guypearcefan.net",
    "gwwl1.cn",
    "haertsfelder-imkerschule.com",
    "hakata-food.jp",
    "haloleewayne.com",
    "han111.xyz",
    "headlinerstoledo.com",
    "hensaiulncy3.hatenablog.com",
    "himabu.xyz",
    "hisfashionhighness.com",
    "howellbladesmith.com",
    "humanhairwigsstore.com",
    "hybea.jp",
    "ieshugroger.com",
    "ilconcertoaccademico.com",
    "iletaituneluciole.com",
    "ilfov.djc.ro",
    "improvcomedy.org",
    "inannarbor.com",
    "indianabola.com",
    "infiniumpools.com",
    "inower.pommernblog.de",
    "intense-illusions.net",
    "interstellarstudios.com",
    "invite-project.eu",
    "isabelle-gerbaud-realisatrice.fr",
    "isansouzoku.co",
    "issbut.net",
    "j2tiae97jxi.hatenadiary.com",
    "jaldastyle.com",
    "jdih.nttprov.go.id",
    "jessieknadler.com",
    "jeuxjeu.com",
    "jiuhg.hatenablog.com",
    "joefairless.com",
    "jogosonlineno.com",
    "joseinomikata.xyz",
    "jpfilm.info",
    "jppsvw.web.app",
    "jutiva.wiki",
    "kaikeisi17.s25.xrea.com",
    "kaitori-search.net",
    "kanelbread.net",
    "kayitfirsati.com",
    "kepulauannias.com",
    "kerilea.net",
    "kermanasansor.com",
    "keystone.edu",
    "khryst.net",
    "killerofdemons.com",
    "kirakira-music.com",
    "kirwaninstitute.org",
    "know-are.com",
    "koodakeparsi.com",
    "kzovmx.co",
    "lacoloquial.com",
    "lascco.com",
    "lawfoundguilt.net",
    "li-terra.kiev.ua",
    "lidaanneelliott.com",
    "livarot-tourisme.com",
    "lot-different.work",
    "lunarmediatwo.com",
    "lylacosmetics.com",
    "lzzj.online",
    "m-anniversaire.com",
    "mafmaddix.com",
    "magnoninternational.biz",
    "maja.tokyo",
    "mamasovetuet.ru",
    "manvidronahidalgo.com",
    "map-lex.ru",
    "marcjacobssale.asia",
    "marinelacoste.com",
    "marketingeye.jp",
    "markusenmetal.com",
    "massiliappart.com",
    "mate-bulic.com",
    "mavehjr.s100.xrea.com",
    "mdsalerno.it",
    "medmenhamvillagehall.com",
    "mergulhomania.com",
    "mexicozakka.com",
    "micaclub.ch",
    "michinorimaru.com",
    "michlagos.com",
    "mimizan-rugby.com",
    "mock.sumry.xyz",
    "moops-shop-en.com",
    "msohm.s98.xrea.com",
    "mukimibyebye.tokyo",
    "murkots.xyz",
    "my-lifeplus.net",
    "nakano463.webcrow.jp",
    "nanatip.xyz",
    "nanpagirls.xyz",
    "network-mountain-forest.org",
    "newmediafest.net",
    "night-work.sakura.ne.jp",
    "nottinghamartsmela.org",
    "nutrimatt.it",
    "nutrizionista.cloud",
    "ny-love.jp",
    "nyangeresecondary.com",
    "ocean16.asia",
    "oldhickorycountryclub.net",
    "olimp14f2.xyz",
    "oliverpennington.com",
    "onedayinlrgv.org",
    "onlinecarinsurancequoteslgd.com",
    "onlinepokiesoz.com",
    "opus.co.nz",
    "osc-accessories.com",
    "p3colorado.org",
    "passionfitlife.com",
    "pcmkramatjati.or.id",
    "petpawsessions.com",
    "phildennison.net",
    "physiokinetixwellness.com",
    "pizzerialaeuropea.es",
    "placehub.co",
    "planetchrisbrown.com",
    "plantwatch.org",
    "poocha.info",
    "pqtlabs.com",
    "prada-handbag.com",
    "pre-ventfeeders.com",
    "premiergifts.eu",
    "project-tina.com",
    "projectappetite.com",
    "promanhorizon.com",
    "pspdatingsim.fail",
    "qualinetsolution.com.br",
    "registrostoricomx5.it",
    "renolit-alkorplan-touch.fr",
    "revys.net",
    "richardanthonyevans.com",
    "rightreads.com",
    "rnec6djredyplola37otu.hatenablog.com",
    "rnn.com.do",
    "rossellinifilm.com",
    "royalty-free-photography.com",
    "rufedaali.com",
    "saaveaa.com",
    "sailingtv.ro",
    "saintjohns1834.org",
    "samsarpg.com",
    "seniorcare.ie",
    "seriouschristianity.org",
    "seynod-rilh.com",
    "sgdinc.com",
    "shaabi.org",
    "shatteredsun.net",
    "siamoarch.it",
    "sikutyenbisuyd.xyz",
    "silviagrijalba.com",
    "sites.mixh.jp",
    "smoothjazz931.com",
    "socksess.net",
    "spipartiet.org",
    "sportingspirit.xyz",
    "staging.jazz.com.pk",
    "startupweekendgdl.org",
    "stcroixironhorsetours.com",
    "steroidinjection.biz",
    "suejeffers.org",
    "sukatoro.tokyo",
    "summerhibiscus.biz",
    "szhi-tech.com",
    "takoyaki.hamamatu.org",
    "tamaraognjevic.com",
    "tango.pw",
    "tanmydinhhotel.com",
    "tararrel.com",
    "taylorsartandsoul.com",
    "tedximperialcollege.com",
    "teeoffforteal.com",
    "teknolojikhaber.xyz",
    "telecomwriting.com",
    "tgjqnqt.icu",
    "the-latter-rain.com",
    "thec-list.biz",
    "thedeserttrail.org",
    "thekeyhoereport.com",
    "thepriceofstones.com",
    "therepublicanunderground.com",
    "thestrangestman.com",
    "thurrockharriers.co.uk",
    "tokei321.xyz",
    "tokyo360.net",
    "toresetclickhere.com",
    "tourismireland.jp",
    "toystreet.net",
    "tpi.ac.ru",
    "tradexinfo.com",
    "trustxalliance.com",
    "tsg-kaiserslautern-kegeln.de",
    "ttraeurope2012.org",
    "type.jp",
    "ube79mful.ari-jigoku.com",
    "urbanfleadesign.com",
    "vilaorfila.com.ar",
    "viviendarural.net",
    "vizzac.com",
    "vltz.de",
    "voyeurmyanyclipscom.gearhostpreview.com",
    "vrfqcxpy.seesaa.net",
    "wannaberichtoowebdirectory.info",
    "waterwaysvet.com",
    "webmasterlondon.com",
    "wgs1129.undeinosa.com",
    "wikivx.biz",
    "wolfwell.click",
    "wsbradford.com",
    "wsiraga.hatenadiary.jp",
    "xgirlstages.mahdollinen.info",
    "xn--1-07tv79idsc.kir.jp",
    "xn--3ckya4b4d5bvcw666a8mxc.xyz",
    "xn--fx-1b4aw32pntn6xexoi463bibu.xyz",
    "xn--gmq3oz0v78qvkdfzau69b.xyz",
    "xn--jp-l83avjo26k2fa460jom8cvwa.xyz",
    "xn--jp-l83avjo26kbwcn27i4cta.xyz",
    "xn--nbk857hpkffynmx8b9uc.com",
    "xn--sdk1b204no02a.biz",  # 動画フル.biz",
    "xn--vbku40l2d4aca.com",  # 車を廃車.com",
    "xn--vuqs0d4wbxev91bm0rs59dw7r.com",
    "yzcpth.top",
    "zesprion.com",
    "zlyvmr.xyz",
})
EXCLUDED_SOURCE_ROUTES = {
    "accespourtous.org": re.compile(r"/senrigan-uranaishi(?:/.*)?"),
    "asobi-manabi.jp": re.compile(r"/category/静岡県/?"),
    "betty.jp": re.compile(r"/happymail01(?:/.*)?"),
    "crystalcruises-japan.com": re.compile(r"/cat-(?:funny|public)/[0-9]+\.php"),
    "deliichi.jp": re.compile(r"/store\.php"),
    "d-age.jp": re.compile(r"/(?:オフパコ|素股)[^/]*について/?"),
    "greenkeiba.info": re.compile(r"/site(?:/.*)?"),
    "grentoria.jp": re.compile(r"/[0-9]+/?"),
    "hk.search.yahoo.com": re.compile(r"/mobile/s/?"),
    "hokusho-fudousan.jp": re.compile(r"/story(?:/.*)?"),
    "ishii-dental.net": re.compile(r"/[0-9]{4}/[0-9]{2}/[0-9]{2}/フィナステリド[^/]*について/?"),
    "kaitori-watch.com": re.compile(r"/p-[a-z]+/[^/]*[一-龯ぁ-ゖァ-ヶ][^/]*(?:/[^/]+)*/?"),
    "kato-souken.jp": re.compile(r"/Arthrogastra/aphotic[0-9]+\.html"),
    "missuniversejapan.com": re.compile(r"/xx/?"),
    "momoiro-otsuki.com": re.compile(r"/?"),
    "orientacionemprendedores.com": re.compile(r"/entry[0-9]{4}\.html"),
    "post.nghiatu.com": re.compile(r"/ja/post(?:/.*)?"),
    "sessya.jp": re.compile(r"/20[0-9]{2}/[0-9]{2}/[^/]+/?"),
    "shingakunet.com": re.compile(r"/searchList(?:/.*)?"),
    "tokyo-outlaws.org": re.compile(r"/cat-knowledge(?:/.*)?"),
    "waverunner-fan.com": re.compile(r"/訳あり/?"),
    "zacharisiraj.com": re.compile(r"/forum/welcome-to-the-forum(?:/.*)?"),
}
STAGES = (SOURCE_EXCLUSION_STAGE, DOCUMENT_LINE_WRAP_STAGE, "guarded", "html_entity", "latin_prose", "literary_document", "historical_sentence",
          "polished", "precision", "boundary", "locality", "reviewed_omissions",
          "interword_space_sentence", "interword_space_document")


NON_JAPANESE = re.compile(r"[^ぁ-ゖァ-ヺー々〆〇ゝゞヽヾ㐀-䶿一-鿿豈-﫿\U00020000-\U000323af]+")


def excluded_source(url):
    try:
        address = urlsplit(url)
        host = (address.hostname or "").rstrip(".")
        if not host.isascii():
            host = host.encode("idna").decode("ascii")
    except ValueError:
        return False
    domain = host
    while domain:
        if domain in EXCLUDED_SOURCE_DOMAINS:
            return True
        _, _, domain = domain.partition(".")
    route = EXCLUDED_SOURCE_ROUTES.get(host.removeprefix("www."))
    return route is not None and route.fullmatch(unquote(address.path)) is not None


def document_exclusions(sentences):
    counts = Counter()
    keys = defaultdict(set)
    repeated = set()
    for document, text in sentences:
        counts[document] += 1
        key = NON_JAPANESE.sub("", unicodedata.normalize("NFKC", text))
        if key:
            if key in keys[document]:
                repeated.add(document)
            keys[document].add(key)
    below_minimum = {document for document, count in counts.items()
                     if document not in repeated and count < MINIMUM_SENTENCES_PER_DOCUMENT}
    return repeated, below_minimum


@cache
def recipe():
    files = (
        "quality_policy.py", "select_documents.py", "sample_retained_100k.py", "quality_models.py", "quality_passages.py", "latin_prose.py", "historical_japanese.py", "body_selection.py",
        "body_coherence.py", "body_length.py", "body_recovery.py", "passage_methods.py", "fineweb_pilot.py",
        "bccwj_manual_cleanup.py", "bccwj_benchmark_alignment.py",
        "prose_passages.py", "strict_selection.py", "kanji_pair_pilot.py", "keyword_risk.py", "surface_polish.py", "html_entities.py",
        "encoding_quality.py", "directory_boilerplate.py", "refine_selection.py", "precision_policy.py",
        "semantic_spam_study.py", "semantic_prefilter.py", "campaign_matcher.py", "spun_text.py",
        "fluency_gate.py", "fluency_calibration.json", "projected_lm.py", "collect_precision_nospin.py",
        "document_line_wrap.py", "interword_space.py", "line_wrap_profile.py", "line_wrap_candidate.py", "tutoring_reuse.py",
        "yomi_segmentation.py", "yomi_boundary_joins.py", "yomi_lexicon.py", "yomi_b_candidates.py", "yomi_sudachi_core.py", "bccwj_full_b.py", "bccwj_ruby.py",
        "assemble_selection.py", "selection_manifest.py", "reviewed_precision_pages.json",
        "reviewed_spam_sha256.json", "fluency_reviewed_spans.json",
    )
    docs = ("reviewed-malformed-omissions.json", "tutoring-reuse-registry.json", "tutoring-reuse-postal-labels.txt.gz")
    paths = ([ROOT/"scripts"/p for p in files] + [ROOT/"docs"/p for p in docs]
             + sorted((ROOT / "lexicon").glob("*")))
    return {"version": POLICY_VERSION, "source": source.REVISION,
            "runtime": {"python": platform.python_version(), "unicode": unicodedata.unidata_version},
            "rules_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
            "line_wrap": {"sudachipy": version("SudachiPy"), "dictionary": version("SudachiDict-core"),
                          "split_mode": "B", "verb_ending_check": True},
            "interword_space": {"split_mode": "B", "verb_ending_check": True},
            "semantic": campaign_matcher.settings(),
            "fluency": {"model": fluency_gate.MODEL_SHA, "tokenizer": fluency_gate.TOKENIZER_SHA,
                        "calibration": fluency_gate.CALIBRATION_SHA, "libraries": fluency_gate.VERSIONS},
            "document_minimum": MINIMUM_SENTENCES_PER_DOCUMENT,
            "identical_surface_cap": 3, "identical_surface_seed": assembly.SEED}


def policy_sha256():
    return hashlib.sha256(manifest.canonical(recipe())).hexdigest()


class QualitySelector:
    def __init__(self, campaigns, fluency):
        self.campaigns = campaigns
        self.fluency = fluency
        evidence = json.loads(precision_policy.EVIDENCE.read_bytes())
        rescued = json.loads(precision_policy.REVIEWED_FLUENCY.read_bytes())
        if any(d["source_revision"] != source.REVISION for d in (evidence, rescued)):
            raise ValueError("Reviewed quality evidence refers to another source snapshot")
        self.omit_pages = set(evidence["page_sha256"])
        self.omit_entries = precision_policy.span_index(evidence["specific_occurrences"], "page_sha256")
        self.rescued = precision_policy.span_index(rescued["entries"], "whole_source_sha256")
        self.registry = tutoring_reuse.load_registry()
        signed = json.loads((ROOT/"docs/reviewed-malformed-omissions.json").read_bytes())
        if hashlib.sha256(manifest.canonical(signed)).hexdigest() != OMISSIONS_HASH:
            raise ValueError("Registered malformed occurrence evidence changed")
        self.signed = assembly._reviewed_targets(signed, assembly.REVIEWED_PRECISION_SHA256)

    def candidates(self, record, row, *, counts=None):
        """Return post-quality entries before the batch-wide identical-surface cap."""
        if counts is None:
            counts = Counter()
        text = record["text"]
        url = record.get("url") or ""
        if excluded_source(url):
            fragments = sum(1 for _ in source_fragments(text))
            counts["fragments"] += fragments
            counts[SOURCE_EXCLUSION_STAGE] += fragments
            return []
        if document_line_wrap.has_joined_token(text):
            fragments = sum(1 for _ in source_fragments(text))
            counts["fragments"] += fragments
            counts[DOCUMENT_LINE_WRAP_STAGE] += fragments
            return []
        try:
            urlsplit(url).hostname
        except ValueError:
            url = ""
        page = Document(text)
        parts = page.parts
        allowed = page.candidates()
        counts["guarded"] += len(parts) - len(allowed)
        clean_indices = {i for i in allowed if not has_html_entity(parts[i].text)}
        counts["html_entity"] += len(allowed) - len(clean_indices)
        allowed = clean_indices
        kept_indices = latin_prose.keep_indices(parts, allowed)
        counts["latin_prose"] += len(allowed) - len(kept_indices)
        counts["fragments"] += len(parts)
        if not kept_indices:
            return []
        literary, historical = historical_japanese.exclusions(text, parts)
        if literary:
            counts["literary_document"] += len(kept_indices)
            return []
        allowed = kept_indices - historical
        counts["historical_sentence"] += len(kept_indices) - len(allowed)
        spans = [(parts[i].start, parts[i].end) for i in sorted(allowed)]
        if not spans:
            return []
        digest = hashlib.sha256(text.encode()).hexdigest()
        if (digest in refine_selection.reviewed_spam_digests() or encoding_quality.document_signal(text)
                or refine_selection.reviewed_campaign(url, parts, ())
                or self.campaigns.matches(text, parts)):
            counts["polished"] += len(spans)
            return []
        lookup = {(p.start, p.end): i for i,p in enumerate(parts)}
        defects = {i for i,v in surface_polish.reasons(text, parts).items() if v & surface_polish.SELECTED_REASONS}
        if defects:
            eligible = page.candidates(defects)
            clean = [span for span in spans if lookup[span] in eligible]
        else:
            clean = spans
        counts["polished"] += len(spans) - len(clean)
        if not clean or digest in self.omit_pages:
            counts["precision"] += len(clean)
            return []
        copied = {span for span in clean if directory_boilerplate.is_directory_copy(parts[lookup[span]].text)}
        if copied and not directory_boilerplate.listing_shape(text):
            copied.clear()
        entries = [manifest.Entry.from_text(row, a, b, text) for a,b in clean if (a,b) not in copied]
        bad = self.omit_entries.get(digest, ())
        entries = [e for e in entries if (e.start, e.end, e.digest) not in bad]
        if entries and self.fluency.flags(parts):
            exceptions = self.rescued.get(digest, ())
            entries = [e for e in entries if (e.start, e.end, e.digest) in exceptions]
        counts["precision"] += len(clean) - len(entries)
        bounded = [e for e in entries if not line_wrap_profile.flags(parts, (), lookup[e.start, e.end], text)]
        counts["boundary"] += len(entries) - len(bounded)
        matches = tutoring_reuse.matched_spans({"url": url, "text": text}, self.registry) if bounded else {}
        local = [e for e in bounded if (e.start, e.end) not in matches]
        counts["locality"] += len(bounded) - len(local)
        kept = assembly._omit_reviewed(local, self.signed, {}, 0)
        counts["reviewed_omissions"] += len(local) - len(kept)
        flagged = [entry for entry in kept if interword_space.restores_word(text[entry.start:entry.end])]
        if len(flagged) >= 2:
            counts["interword_space_document"] += len(kept)
            return []
        if flagged:
            counts["interword_space_sentence"] += 1
            kept.remove(flagged[0])
        return kept


def load_quality_selector(models, *, campaign_references=None):
    """Load the two existing local model directories once per selection worker."""
    models = Path(models)
    return QualitySelector(Campaigns(models/"ruri-v3-30m", campaign_references),
                           Fluency(models/"rinna-gpt2-xsmall-int8"))
