"""Find locally targeted directory copy using independent evidence on the page."""

import re
import unicodedata

import fineweb_pilot as pilot
import locality_templates as locality


DIRECTORY_WORDING = re.compile(
    r"(?:料金|費用|価格|対象地域|エリア|物件|求人)の?(?:一覧|詳細|相場|情報|目安)|"
    r"(?:施工|清掃|掃除|回収|作業|対応)(?:事例|実績)|"
    r"(?:事例|物件|求人)(?:が|も|を)?(?:多数|満載|掲載)|"
    r"お住まい探し|物件探し|好条件の求人|お見積もり|お見積り|"
    r"お気軽に|ご確認(?:いただ|頂|ください)|ご覧(?:ください|になって|いただ|頂)|"
    r"(?:相談|見積もり?|見積り|査定)(?:は無料|を受付|はこちら)"
)


def place_filter_for_page(text, url, *, repeated=frozenset(), repeated_places=frozenset()):
    """Return fragment-level reasons, using strong hits anywhere on the same document."""
    anchors = set()
    direct = {}
    for fragment in pilot.candidates(text):
        reasons = locality.place_template_reasons(fragment, url, repeated=repeated_places)
        if reasons:
            direct[fragment] = reasons
            anchors.add(fragment)
        elif locality.locality_template_reason(fragment, url, repeated=repeated):
            anchors.add(fragment)

    def fragment_reasons(fragment):
        if fragment in direct:
            return direct[fragment]
        if anchors and fragment not in anchors:
            normalized = unicodedata.normalize("NFKC", fragment)
            if (locality.SERVICE.search(normalized) and DIRECTORY_WORDING.search(normalized)
                    and locality.has_place_mention(normalized)):
                return ("place_directory_context",)
        return ()

    return fragment_reasons
