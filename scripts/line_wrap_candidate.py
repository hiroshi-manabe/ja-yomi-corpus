"""Frozen diagnostic for a dependent phrase across one Japanese source line break."""
import re

# Plain topic は, concessive ～ても／～でも, and conditional ～ないと. Exempt
# common question/section stubs and explicit labels or new speakers.
TAIL = re.compile(r'(?:[てで]も|ないと|は)$')
HEADING_TAIL = re.compile(r'(?:とは|には|では)$')
LIST_OR_SPEAKER = re.compile(r'^(?:[「『【［\[◆■●◇□○▽▼※・▶]|[0-9０-９]{1,3}[.．)）:：]|[^：:\s]{1,12}[:：])')
LINE = re.compile(r'[ \t\u3000]*(?:\r\n|\r|\n)[ \t\u3000]*')


def flags(previous, gap, center):
    """Evaluate original neighboring public fragments. Direct right-center omission only."""
    return bool(LINE.fullmatch(gap) and len(previous) >= 4 and TAIL.search(previous)
                and not HEADING_TAIL.search(previous)
                and not LIST_OR_SPEAKER.match(previous) and not LIST_OR_SPEAKER.match(center))
