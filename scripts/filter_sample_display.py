"""Apply the same public-context checks and excerpts during review and later replay."""

import re
import unicodedata
from urllib.parse import urlsplit

import audit_final_selection as audit
import privacy_screen
import refine_selection
from review_matched_precision_losses import ADDRESS


def page_is_displayable(record, hidden, precision_screen):
    text = record['text']
    # The reviewed Q4 policy 0d611c12 enables the final whole-source checks.
    # allowed_source uses key presence to select this profile.
    return (not hidden and not precision_screen.privacy_hold(text)
            and not privacy_screen.private_spans(text)
            and audit.allowed_source(text, {'final_checks': True})
            and not refine_selection.final_source_hold(text))


def window_is_displayable(parts, index):
    for part in parts[max(0, index - 1):index + 2]:
        if ADDRESS.search(part.text):
            return False
        if any(unicodedata.category(c) == 'Cc' and c not in '\n\r\t' for c in part.text):
            return False
    return True


def source_host(url):
    try:
        host = urlsplit(url).hostname or ''
    except ValueError:
        return ''
    return host if re.fullmatch(r'[A-Za-z0-9.-]+', host) else ''


def brief(parts, index):
    previous = parts[index - 1].text[-70:] if index else ''
    following = parts[index + 1].text[:70] if index + 1 < len(parts) else ''
    return previous, parts[index].text, following
