"""Identify source-linked private biographies and health accounts for private review."""

import re
import unicodedata


KIN = re.compile(r"嫁|旦那|妻|息子|娘|祖母|祖父|義母|義父|実母|実父|母親|父親|叔母|叔父|"
                 r"(?:うち|私|僕|俺|我が家)の(?:母|父|子|夫|兄|姉|妹|弟)|夫(?:は|が|の|も)|母(?:は|が)|父(?:は|が)")
CLINICAL = re.compile(r"[一-龯ァ-ヺー]{2,12}(?:炎|症候群|障害|神経痛|疾患|梗塞|がん|癌)|"
                      r"神経痛|関節痛|腰痛|片頭痛|偏頭痛|合併症|持病|病歴|発作|闘病|入院|退院|主治医|服薬|通院|骨折|手術")
COURSE = re.compile(r"辛い|つらい|痛(?:い|み)|良くな|よくな|よくなら|再発|治ら|改善|回復|療養|悪化|"
                    r"患っ|治療|診てもら|診断され|処方|手術を受け|入院中|退院した|かかって|"
                    r"なってしま|寝込|発症|倒れた|罹って|治まら|闘病|発作")
VOICE = re.compile(r"私(?:は|が|の|に|も)|僕(?:は|が|の|に|も)|ぼく|わたし|俺|オレ|あたし|"
                   r"うちの|我が家|日記|ブログ|覚え書き|備忘録|プロフィール")
PARTNER = re.compile(r"彼氏|元彼|元カノ|元夫|元妻|片[思想]い|恋人|交際|告白|付き合(?:っ|う)|"
                     r"つきあ(?:っ|う)|惹かれ|彼に恋|彼女に恋|結婚(?:した|しま|できた|に至)")
BIRTHDAY = re.compile(r"(?:[1-9]|1[0-2])月(?:[1-9]|[12][0-9]|3[01])日[^\d。！？\n]{0,12}(?:生まれ|生れ|生誕|生[の、])|"
                      r"(?:誕生日|生年月日)[^\d。！？\n]{0,18}(?:[1-9]|1[0-2])月(?:[1-9]|[12][0-9]|3[01])日")
PERSONAL_PROFILE = re.compile(r"プロフィール|(?:私|僕|わたし)(?:は|が).{0,24}(?:在住|勤務|住んで|生まれ)|"
                              r"(?:に住む|に住んでいる|在住の|住まいの).{1,15}(?:です|と申します)|"
                              r"(?:私|僕|わたし)(?:の|は).{0,12}(?:誕生日|生年月日)|(?:日生まれ|日生れ)")
GENERIC = re.compile(r"一般的|統計|患者数|ガイドライン|たとえば|例えば|の場合は|お子(?:様|さま|さん)が|"
                     r"もつ場合|お持ちの方|ご家族の方|適切な|標準治療|予防方法|もしも|仮に")
FICTIONAL = re.compile(r"劇中|作中|架空|小説の|漫画の|映画の|物語の|という設定|演じ(?:る|た)|"
                       r"本作(?:は|の)|登場人物|主人公(?:が|の|は)")


def needs_personal_source_review(source):
    """Route two source contexts that can identify an ordinary private person."""
    text = unicodedata.normalize('NFKC', source)
    if not VOICE.search(text):
        return False
    if PARTNER.search(text) and PERSONAL_PROFILE.search(text):
        dates = list(BIRTHDAY.finditer(text))
        if len(dates) >= 2 and not FICTIONAL.search(text):
            return True
    if not (KIN.search(text) and CLINICAL.search(text) and COURSE.search(text)):
        return False
    # A diary can drop particles across line breaks. Bound the health and
    # kinship linkage locally so distant, unrelated page sections do not count.
    for match in KIN.finditer(text):
        left, right = max(0, match.start()-60), min(len(text), match.end()+80)
        local = text[left:right]
        if (CLINICAL.search(local) and COURSE.search(local)
                and not GENERIC.search(local) and not FICTIONAL.search(local)):
            return True
    return False
