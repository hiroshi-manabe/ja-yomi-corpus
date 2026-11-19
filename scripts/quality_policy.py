"""Select Japanese sentences from their raw source using only form, context and quality."""
from collections import Counter
from functools import cache
import hashlib
import json
from pathlib import Path
import platform
import unicodedata
from urllib.parse import urlsplit

import assemble_selection as assembly
import campaign_matcher
import collect_selection
import directory_boilerplate
import encoding_quality
import fluency_gate
import line_wrap_profile
import precision_policy
from quality_models import Campaigns, Fluency
from quality_passages import Document
import refine_selection
import selection_manifest as manifest
import source_snapshot as source
import surface_polish
import tutoring_reuse


POLICY_VERSION = "ja-yomi-quality-only-v1"
OMISSIONS_HASH = "3efd9cb64be825171372023531c62a1b817fe768de1114af605a7f97295ba049"
ROOT = Path(__file__).resolve().parents[1]
STAGES = ("guarded", "document_cap", "polished", "precision", "boundary", "locality", "reviewed_omissions")


@cache
def recipe():
    files = (
        "quality_policy.py", "quality_models.py", "quality_passages.py", "body_selection.py",
        "body_coherence.py", "body_length.py", "body_recovery.py", "passage_methods.py", "fineweb_pilot.py",
        "prose_passages.py", "strict_selection.py", "kanji_pair_pilot.py", "keyword_risk.py", "surface_polish.py",
        "encoding_quality.py", "directory_boilerplate.py", "refine_selection.py", "precision_policy.py",
        "semantic_spam_study.py", "semantic_prefilter.py", "campaign_matcher.py", "spun_text.py",
        "fluency_gate.py", "fluency_calibration.json", "projected_lm.py", "collect_precision_nospin.py",
        "line_wrap_profile.py", "line_wrap_candidate.py", "tutoring_reuse.py", "collect_selection.py",
        "assemble_selection.py", "selection_manifest.py", "reviewed_precision_pages.json",
        "reviewed_spam_sha256.json", "fluency_reviewed_spans.json",
    )
    docs = ("reviewed-malformed-omissions.json", "tutoring-reuse-registry.json", "tutoring-reuse-postal-labels.txt.gz")
    paths = [ROOT/"scripts"/p for p in files] + [ROOT/"docs"/p for p in docs]
    return {"version": POLICY_VERSION, "source": source.REVISION,
            "runtime": {"python": platform.python_version(), "unicode": unicodedata.unidata_version},
            "rules_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
            "semantic": campaign_matcher.settings(),
            "fluency": {"model": fluency_gate.MODEL_SHA, "tokenizer": fluency_gate.TOKENIZER_SHA,
                        "calibration": fluency_gate.CALIBRATION_SHA, "libraries": fluency_gate.VERSIONS},
            "document_cap": 3, "document_seed": collect_selection.SAMPLE_SEED,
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
        try:
            urlsplit(url).hostname
        except ValueError:
            url = ""
        page = Document(text)
        parts = page.parts
        allowed = page.candidates()
        spans = [(parts[i].start, parts[i].end) for i in sorted(allowed)]
        capped = collect_selection._cap_spans(row, spans, 3, collect_selection.SAMPLE_SEED)
        counts["fragments"] += len(parts)
        counts["guarded"] += len(parts) - len(spans)
        counts["document_cap"] += len(spans) - len(capped)
        if not capped:
            return []
        digest = hashlib.sha256(text.encode()).hexdigest()
        if (digest in refine_selection.reviewed_spam_digests() or encoding_quality.document_signal(text)
                or refine_selection.reviewed_campaign(url, parts, ())
                or self.campaigns.matches(text, parts)):
            counts["polished"] += len(capped)
            return []
        lookup = {(p.start, p.end): i for i,p in enumerate(parts)}
        defects = {i for i,v in surface_polish.reasons(text, parts).items() if v & surface_polish.SELECTED_REASONS}
        if defects:
            eligible = page.candidates(defects)
            clean = [span for span in capped if lookup[span] in eligible]
        else:
            clean = capped
        counts["polished"] += len(capped) - len(clean)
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
        return kept


def load_quality_selector(models, *, campaign_references=None):
    """Load the two existing local model directories once per selection worker."""
    models = Path(models)
    return QualitySelector(Campaigns(models/"ruri-v3-30m", campaign_references),
                           Fluency(models/"rinna-gpt2-xsmall-int8"))
