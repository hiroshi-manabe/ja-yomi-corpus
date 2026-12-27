"""Keep source text intact when applying deterministic annotation skips."""

import re
import unicodedata


KANGXI_RADICAL = re.compile(r"[\u2f00-\u2fd5]")
KANGXI_SKIP_KIND = "kangxi_radical"
KANGXI_SKIP_NOTE = "原文に康熙部首文字が含まれています。"


def mark_kangxi_radical_skips(doc):
    """Skip existing annotations while keeping them available for restoration."""
    skipped = []
    for row in doc["sentences"]:
        if row["status"] in {"draft", "boundary_review"} and KANGXI_RADICAL.search(row.get("text", "")):
            row.update(status_before_skip=row["status"], status="skip_source", source_skip_note=KANGXI_SKIP_NOTE)
            skipped.append(row["number"])
    return skipped


_LABEL = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
_DOMAIN = rf"(?:{_LABEL}\.)+[a-z]{{2,}}(?![a-z0-9-])"
_JP_ORG = re.compile(rf"(?<![a-z0-9_.@-])(?:{_LABEL}\.)+(?:ac|ad|co|ed|go|gr|lg|ne|or)\.jp(?![a-z0-9_-]|\.[a-z0-9])",
                     re.I | re.ASCII)
_URL = re.compile(r"(?<![a-z0-9_])(?:https?://(?=[\w\[一-龯ぁ-ヺ])|www\." + _DOMAIN + ")", re.I | re.ASCII)
_EMAIL = re.compile(r"[a-z0-9_%+~-]+(?:\.[a-z0-9_%+~-]+)*@" + _DOMAIN, re.I | re.ASCII)


def contact_skip(text):
    """Skip explicit links, email addresses and bare Japanese organization domains."""
    value = unicodedata.normalize("NFKC", text)
    if _URL.search(value):
        return "skip_url"
    if "@" in value and _EMAIL.search(value):
        return "skip_email"
    if _JP_ORG.search(value):
        return "skip_url"


def mark_contact_skips(doc):
    """Backfill staged annotations without overriding a reviewer's restoration."""
    skipped = []
    if doc["state"] == "bulk":
        for row in doc["sentences"]:
            if row["status"] not in {"draft", "boundary_review"} or row.get("unskipped"):
                continue
            if status := contact_skip(row.get("text", "")):
                row.update(status_before_skip=row["status"], status=status)
                skipped.append(row["number"])
    return skipped
