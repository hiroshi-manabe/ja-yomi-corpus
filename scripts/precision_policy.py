"""Apply source-reviewed evidence to the already qualified Japanese sentence selection."""
import hashlib
import json
import platform
import re
import unicodedata
from importlib import metadata
from pathlib import Path

import correspondence_review
import directory_boilerplate
import linked_health_review
import selection_manifest as manifest
import source_snapshot as source

PARENT = "0d611c12eb4a380c646fee01ee07a08bcd7b572a8ebda8324e206e27d518195d"
EVIDENCE = Path(__file__).with_name("reviewed_precision_pages.json")
REVIEWED_FLUENCY = Path(__file__).with_name("fluency_reviewed_spans.json")
PRIVACY_REASONS = frozenset({"youth_first_person_health", "youth_personal_correspondence"})


def fingerprint(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def rule_hashes():
    import fluency_gate, passage_methods, personal_source_review, privacy_context, projected_lm
    modules = (correspondence_review, directory_boilerplate, linked_health_review, fluency_gate,
               passage_methods, personal_source_review, privacy_context, projected_lm)
    inherited = ("fineweb_pilot.py", "privacy_screen.py", "kanji_pair_pilot.py", "prose_passages.py",
                 "keyword_risk.py", "strict_selection.py", "locality_templates.py")
    files = (Path(__file__), EVIDENCE, REVIEWED_FLUENCY, *(Path(module.__file__) for module in modules),
             *(Path(__file__).with_name(name) for name in inherited))
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def fluency_settings(directory):
    import fluency_gate
    if directory is None:
        raise ValueError("The pinned Japanese language model directory is required")
    version = metadata.version("onnx")
    if version != "1.17.0":
        raise ValueError("Unexpected version of ONNX for the projected vocabulary head")
    return {**fluency_gate.configuration(directory), "onnx":version,
            "execution":"full original inputs, batches of three, projected output positions",
            "calibration_rule":"weak adjacency and recurrence, control 90th percentile"}


def span_index(items, page_key):
    grouped = {}
    for item in items:
        digest = bytes.fromhex(item["digest"])
        if len(digest) != 16 or not 0 <= item["start"] < item["end"]:
            raise ValueError("Invalid reviewed occurrence")
        coords = (item["start"], item["end"], digest)
        group = grouped.setdefault(item[page_key],set())
        if coords in group:
            raise ValueError("Duplicate occurrence in reviewed evidence")
        group.add(coords)
    return grouped


def recipe(base_settings, model_directory=None):
    if (fingerprint(base_settings) != PARENT or base_settings["source"] != source.REVISION
            or base_settings["unicode"] != unicodedata.unidata_version):
        raise ValueError("Precision selection requires the original polished inventory and Unicode tables")
    return {"method":"precision_refinement", "base_policy":PARENT, "source":source.REVISION,
            "python":platform.python_version(), "unicode":unicodedata.unidata_version,
            "frame_recipe":base_settings["frame_recipe"], "requires_quality_review":True,
            "source_qualification_sha256":base_settings["source_qualification_sha256"],
            "privacy_context_sha256":base_settings["privacy_context_sha256"],
            "final_checks":base_settings["final_checks"], "privacy_reasons":sorted(PRIVACY_REASONS), "linked_health_review":True,
            "rules_sha256":rule_hashes(), "fluency":fluency_settings(model_directory)}


class PrecisionPolicy:
    def __init__(self, fluency_screen):
        self.fluency_screen = fluency_screen
        data = json.loads(EVIDENCE.read_bytes())
        if data["source_revision"] != source.REVISION:
            raise ValueError("The reviewed sources refer to a different dataset revision")
        self.omit_pages = set(data["page_sha256"])
        self.omit_occurrences = span_index(data["specific_occurrences"],"page_sha256")
        rescued = json.loads(REVIEWED_FLUENCY.read_bytes())
        if rescued["source_revision"] != source.REVISION:
            raise ValueError("Unexpected source version for reviewed fluency exceptions")
        self.rescued = span_index(rescued["entries"],"whole_source_sha256")
        keys = self.omit_pages | set(self.omit_occurrences) | set(self.rescued)
        if not all(re.fullmatch("[a-f0-9]{64}",h) for h in keys):
            raise ValueError("Invalid reviewed source digest")

    def privacy_hold(self, text):
        return bool(correspondence_review.referrals(text) & PRIVACY_REASONS) or linked_health_review.needs_linked_health_review(text)

    def choose(self, record, entries):
        text = record["text"]
        surfaces = [e.recover(text) for e in entries]
        if self.privacy_hold(text):
            return []
        digest = hashlib.sha256(text.encode()).hexdigest()
        if digest in self.omit_pages:
            return []
        excluded = self.omit_occurrences.get(digest, ())
        copied = {e for e,surface in zip(entries,surfaces,strict=True)
                  if directory_boilerplate.is_directory_copy(surface)}
        if copied and not directory_boilerplate.listing_shape(text):
            copied.clear()
        eligible = [e for e in entries if e not in copied and (e.start,e.end,e.digest) not in excluded]
        if eligible and self.fluency_screen.flags(text):
            approved = self.rescued.get(digest, ())
            return [e for e in eligible if (e.start,e.end,e.digest) in approved]
        return eligible


def load(settings, model_directory=None):
    if (settings["method"] != "precision_refinement" or settings["base_policy"] != PARENT
            or settings["source"] != source.REVISION or settings["rules_sha256"] != rule_hashes()
            or settings["privacy_reasons"] != sorted(PRIVACY_REASONS) or settings["linked_health_review"] is not True
            or settings["python"] != platform.python_version() or settings["unicode"] != unicodedata.unidata_version):
        raise ValueError("Precision policy differs from the recorded rules or runtime")
    if settings["fluency"] != fluency_settings(model_directory):
        raise ValueError("Fluency model differs from the recorded recipe")
    import fluency_gate
    from projected_lm import ProjectedModel
    return PrecisionPolicy(fluency_gate.Gate(ProjectedModel(model_directory)))
