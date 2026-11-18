"""Source-context privacy screening. Return only transient fragment indices."""

import re
import unicodedata

from privacy_screen import private_spans, public_fragment_mask


# Named or pseudonymous private parties can be written entirely in kana.
NAME = re.compile(r"[一-龯々ぁ-ゖァ-ヺー]{2,14}(?:さん|ちゃん|くん|君|氏|被告|容疑者)|"
                  r"(?:[A-ZＡ-Ｚ][子男美氏]|[@＠][A-Za-z0-9_]{2,})")
GENERIC_NAME = re.compile(r"(?:皆|みな|みんな|患者|お客|お医者|お子|赤|利用者|読者|担当者|店員|"
                          r"お母|お父|お兄|お姉|おじい|おばあ|たく|たっぷり)(?:さん|ちゃん)$")
PROFILE = re.compile(r"(?:本名|氏名|ハンドルネーム|ペンネーム|アカウント名|投稿者|ニックネーム|"
                     r"自己紹介|筆者紹介|管理人紹介|私のプロフィール|勤務先|在籍校)[：:\s]|"
                     r"(?:私は|僕は|名前は|管理人の)[一-龯々ぁ-ゖァ-ヺー]{2,16}(?:と申します|といいます|です[。！])|"
                     r"[@＠][A-Za-z0-9_]{2,}")
SELF = re.compile(r"私(?!立|塾|学|物|費|鉄|有|設|企業|たち|達)|わたし(?!たち)|あたし|"
                  r"僕(?!たち|ら)|ぼく(?!たち|ら)|俺(?!たち|達|ら)|うちの|我が家|わが家")
RELATIVE = re.compile(r"彼氏|元カレ|元彼|元夫|元妻|元嫁|旦那|うちの子|我が子|うちの母|"
                      r"(?:実母|実父|義父|義母|夫|妻|嫁|娘|息子|母親|父親|弟|妹|同級生|同僚|親友)"
                      r"(?:が|は|に|から|と(?:は|の)|の(?:こと|体|病|診断|借金))")
DIRECT_ACCOUNT = re.compile(r"私自身|私の場合|自分の体験|実体験|私の体験|ぼく自身|僕自身|"
                            r"実は私は|告白します|打ち明け|身の上話|私生活")
SENSITIVE = re.compile(
    r"書類送検|身柄を(?:拘束|確保)|事情聴取|家宅捜索|刑事告(?:訴|発)|起訴|実刑|執行猶予|"
    r"犯行|窃盗|着服|万引き|逮捕|前科|犯罪歴|容疑|受刑|服役|性加害|性被害|性的暴行|"
    r"レイプ|強姦|痴漢|盗撮|児童虐待|虐待|DV被害|性的(?:な)?(?:要求|強要|嫌がらせ)|"
    r"性的な対象|同性愛|同性が好き|男性が好き|女性が好き|レズビアン|ゲイ(?:か|だ|なの|なん|に見)|"
    r"スカトロ|セックス|性交渉|性交|性行為|性癖|性的指向|性体験|初体験|中絶|妊娠させ|"
    r"流産|死産|出産(?:した|して)|妊娠(?:して|した|が判明|がわか)|親権争い|夫が失踪|妻が失踪|"
    r"排卵検査薬|排卵(?:した|日だった)|基礎体温|生理周期|月経周期|"
    r"自殺未遂|希死念慮|リストカット|自傷|うつ病|鬱病|統合失調|発達障害|精神科|心療内科|"
    r"不妊治療|不妊症|性病|陽性判定|闘病|難病|持病|治療歴|病歴|治療中|診断され|"
    r"処方(?:された|されて|してもら)|薬を(?:処方|もらっ)|薬を飲んで|通院中|服薬|投薬|"
    r"ワキガ|わきが|体臭(?:で悩|が強|の治療)|手術を(?:受け|勧め)|"
    r"入院(?:した|して|してい|しなけれ|生活)|余命(?:は|を|が)|離婚調停|家庭内暴力|"
    r"自己破産|多重債務|借金(?:を|が|まみれ)|滞納(?:して|が)|生活保護を受け|"
    r"(?:手取り|家賃|給与|給料).{0,32}(?:苦しい|厳しい|やっていけ|暮らしていけ)"
)
GENERIC = re.compile(r"統計|比率|割合|調査結果|調査では|一般的に|解説|ガイドライン|法律上|"
                     r"刑事訴訟法|判例集|(?:被害|症状|治療|診断|相談|支援)(?:対策|窓口|方法|制度|指針)|"
                     r"場合は|場合には|とされます|リスクが|予防(?:法|策)|被害に遭った場合")
FICTION = re.compile(r"登場人物|作中|劇中|登場する|演じ(?:る|た|て)|主人公|あらすじ|"
                     r"物語|架空|フィクション|シナリオ|本作|劇中|映画評|作品紹介|AV作品|"
                     r"撮り下ろし|出演作|小説|マンガ|漫画")
PUBLIC_ROLE = re.compile(r"首相|総理大臣|大統領|国務長官|知事|市長|大臣|国会議員|衆院議員|参院議員")
OFFICIAL = re.compile(r"記者会見|公表|議会|国会|辞任|声明|不起訴|捜査|送検|拘束|"
                      r"起訴|被告|執行猶予|着服|裁判|告発")
NONPUBLIC_PARTY = re.compile(r"同級生|親友|同僚|一般人|一般男性|一般女性|被害児童|勤務先の|"
                             r"交際相手|元交際相手|友達(?:は|が|って|の(?:病気|体調|恋愛))|友人(?:は|が|って)|知人(?:が|は|の)|近所の|家族には|私的な")

DOB = re.compile(r"(?:[12]\d{3}|(?:昭和|平成|令和)\d{1,2})年\s*\d{1,2}月\s*\d{1,2}日.{0,5}(?:生まれ|出生|生[、。])|"
                 r"生年月日[：:\s]*(?:[12]\d{3}|(?:昭和|平成|令和)\d{1,2})[年./-]\d{1,2}[月./-]\d{1,2}")
BIO_BIRTH = re.compile(r"(?:[12]\d{3}|昭和\d{1,2}|平成\d{1,2})年.{0,28}(?:生まれ|生れ|誕生)|"
                       r"\d{1,2}月\s*\d{1,2}日.{0,18}(?:生まれ|生れ)|(?:市|県|府|町|区|都)(?:に|で)?生まれ")
SCHOOL = re.compile(r"小学校|中学校|高校|高等学校|大学|短大|専門学校|大学院")
BIO_HEADER = re.compile(r"人物紹介|経歴|略歴|プロフィール|学歴|生誕|生年月日")
FINANCIAL_NARRATIVE = re.compile(r"(?:手取り|給与|給料).{0,55}(?:生活|暮らし|家賃).{0,20}(?:厳し|苦し|足りな)")
EDUCATION = re.compile(r"(?:小学校|中学校|高校|高等学校|大学|短大|専門学校|学部|大学院).{0,18}(?:卒業|在学|進学|入学|出身)")
PUBLIC_BIO = re.compile(r"著者(?:略歴|紹介)|作家紹介|出演作品|フィルモグラフィー|歴代首相|衆議院議員|参議院議員")
QUESTIONER = re.compile(r"質問者|相談者|投稿者|相談内容|回答者|ご回答よろしく|困っています|教えてください")
TIMELINE = re.compile(r"(?:先週|先月|昨日|一昨日|[一二三四五六七八九十0-9]+(?:日|週間|ヶ月|か月|カ月|年前))(?:から|前|より|に|頃)|"
                      r"症状が(?:続|治まら|悪化|出始)|再発|治らず|受診しました|医師に相談")
TREATMENT = re.compile(r"処方|服薬|投薬|受診|診察|投与|飲み薬|薬をもら|検査を受け|薬を飲")

BIRTH_NOTE = re.compile(r"生まれ(?:る)?(?:[。、\s]|で(?:す|ある))|に生まれ(?:た|ました)")
SCHOOL_NOTE = re.compile(r"小学校|中学校|高校|大学|学部|専門学校|卒(?:業|園)")
MINOR_ACCOUNT = re.compile(r"(?:小学生|中学生|高校生|中学[一二三123]|高校[一二三123]|高[一二三123]|中[一二三123]|"
                           r"(?:1[0-7]|[5-9])歳)(?:の(?:私|僕|女|男|息子|娘)|です|の時から|女子|男子)|"
                           r"(?:私|僕|わたし|息子|娘)(?:は|が).{0,18}(?:小学生|中学生|高校生|1[0-7]歳)")
ILLNESS = re.compile(r"アトピー|皮膚炎|発疹|蕁麻疹|湿疹|ぜんそく|喘息|疾患|痛み|病気|体調不良|"
                     r"治療|通院|症状|処方|持病|基礎体温|排卵|月経|生理周期")
INDIVIDUAL_COURSE = re.compile(r"(?:数|[0-9一二三四五六七八九十]+)(?:年|ヶ月|か月|カ月|日|週間)(?:間|前|以上|ほど|くらい)|"
                               r"小(?:さい|さな)頃から|昔から|悩んで|かかりつけ|主治医|薬を塗|塗り薬|薬を服用|服用中|を飲んでいます")
CYCLE = re.compile(r"基礎体温|排卵検査薬|排卵日|排卵検査|高温期|低温期|生理周期|月経周期")
SINGLE_PERSON_MEASURE = re.compile(r"(?:3[5-8][.．]\d+|[0-9]{1,2}日目|陽性が出|服用(?:中|して)|飲み始め|を飲んで|計測し|測りま)")

KIN = r"(?:祖母|祖父|祖父母|実母|実父|義母|義父|母親|父親|母|父|夫|妻|娘|息子|伯母|叔母)"
HOSPITAL_EVENT = r"(?:入院中|通院中|療養中|闘病中|退院後|入院した|入院して|手術を受けた|治療を受けて)"
FAMILY_CARE = re.compile(rf"{HOSPITAL_EVENT}の{KIN}|{KIN}(?:は|が|の).{{0,16}}{HOSPITAL_EVENT}")
PERSONAL_ILLNESS = re.compile(r"(?:熱中症|頭痛|吐き気|めまい|発熱|湿疹|体調を崩|体調不良|不眠|体温調節)")
RECURRENT = re.compile(r"繰り返|慢性的|何年も|頻繁に|何度も|すぐに|繰り返し|しょっちゅう|なりやす|"
                       r"ずっと(?:悩|続)|崩しっぱなし|できない(?:んじゃ|ほど|状態)")
ALIASED_HEALTH = re.compile(r"(?:管理人|筆者|投稿主|本人|[一-龯ぁ-ゖァ-ヺー]{1,10}(?:ママ|パパ|さん|ちゃん|くん))"
                            r"の(?:持病|闘病|病状|治療歴|病歴)")
CLINICAL_DETAIL = re.compile(r"障害|症候群|による(?:微熱|発熱|痛み)|治療を続け|服薬|処方|再発|通院|発作")
FORENSIC = re.compile(r"精神鑑定|刑事責任能力|責任能力|鑑定留置")
CASE_PARTY = re.compile(r"被告|被疑者|容疑者|取調べ|取り調べ|検察側")
DEATH_MEDICINE = re.compile(r"中絶|妊娠|産後|出産|手術")
PRIVATE_FAMILY_REPORT = re.compile(r"妻|夫|娘|息子|遺族")
SEVERE_OUTCOME = re.compile(r"急死|死亡|亡くな")
ATTRIBUTED_CASE = re.compile(r"体験談|寄稿|お話を(?:伺|聞)|投稿を(?:寄せ|いただ)|体験を(?:寄せ|お話)|"
                             r"提供(?:して|いただ)|相談を(?:寄せ|いただ)")
PET = re.compile(r"愛犬|愛猫|飼い犬|飼い猫|獣医|動物病院|犬の|猫の")

FERTILITY_PROCEDURE = re.compile(r"採卵|採精|胚移植|移植胚|受精卵|胚盤胞|卵巣刺激|排卵誘発|顕微授精|顕微受精|体外受精|人工授精")
PERSONAL_PROCEDURE = re.compile(r"(?:採卵|採精|移植|受精|卵巣刺激|排卵誘発)(?:を|に)?.{0,12}"
                                r"(?:してきた|してきま|しました|している|していま|受けてき|受けました|してもら|に臨み)|"
                                r"採れた(?:卵|個数)|採卵できた|採卵結果|凍結できた|胚移植後.{0,10}日目")
TESTIMONIAL = re.compile(r"(?:患者(?:さま|様|さん|の皆様)?|治療を受けた(?:方|人)|通院された方)(?:の|からの)"
                         r"(?:声|感想|体験談|メッセージ)|患者体験談")
PATIENT_VOICE = re.compile(r"(?:治療|施術|診療|手術|処方)(?:を)?(?:受けた|受けて|してもら|されて)|"
                           r"(?:私|僕|俺)(?:は|が|の|も).{0,30}(?:病気|体調|症状|患って|治療|通院)|"
                           r"(?:痛み|症状|検査結果).{0,15}(?:なくな|改善し|良くな|正常に)")


def _named(s):
    return any(not GENERIC_NAME.search(m.group()) for m in NAME.finditer(s))


def withheld_fragment_indices(source, fragments):
    """Return a set of original indices, with no durable reason, identity or text.

    Start with the existing immediate-context checks. A linked first-person or
    private-party disclosure can make an innocuous-looking excerpt identify the
    same page, so withhold the whole page in that case. More weakly linked
    disclosures withhold the nearby passage. Generic, official and fictional
    writing require positive contextual evidence for the *new* screen.
    """
    all_ids = set(range(len(fragments)))
    baseline = all_ids - public_fragment_mask(fragments, private_spans(source))
    if not fragments:
        return baseline
    text = [unicodedata.normalize("NFKC", p.text) for p in fragments]
    # Named clinics sometimes publish case accounts under a grade, age, sex or
    # nickname. A page advertising the patient's actual report differs from a
    # clinic's generic FAQ or its description of procedures.
    if (any(TESTIMONIAL.search("".join(s.split())) for s in text)
            and any(PATIENT_VOICE.search(s) for s in text)):
        return all_ids
    for i, s in enumerate(text):
        if not FERTILITY_PROCEDURE.search(s):
            continue
        window = " ".join(text[max(0,i-2):i+3])
        actual = PERSONAL_PROCEDURE.search(s)
        if (actual and (SELF.search(window) or re.search(r"今周期|今日|今朝|私たち|結果|実際に|初めて", window))
                and not FICTION.search(window) and not GENERIC.search(s)):
            return all_ids
    profile = any(PROFILE.search(s) for s in text)
    has_name = any(_named(s) for s in text)
    # Full birth date plus an education history can disclose a private
    # biography even when the page never uses a crime or health keyword.
    personal_bio = (has_name or profile or any(BIO_HEADER.search(s) for s in text))
    if personal_bio and not any(PUBLIC_BIO.search(s) for s in text):
        if (any(DOB.search(s) for s in text) and any(EDUCATION.search(s) for s in text)
                or any((BIO_BIRTH.search(s) or DOB.search(s))
                       and any(SCHOOL.search(q) for q in text[max(0,i-3):i+4]) for i, s in enumerate(text))):
            return all_ids
    if not any(PUBLIC_BIO.search(s) for s in text):
        for i, s in enumerate(text):
            window = text[max(0, i-3):i+4]
            if BIRTH_NOTE.search(s) and any(SCHOOL_NOTE.search(q) for q in window):
                baseline.update(range(max(0, i-3), min(len(text), i+4)))
    # Identify attached private accounts using multiple cues. A clinical or
    # legal subject alone does not distinguish a lived account from instruction
    # or fiction. A public hearing also does not make a private party prominent.
    for i, sentence in enumerate(text):
        case_features = (FAMILY_CARE.search(sentence) or ALIASED_HEALTH.search(sentence)
                         or (SELF.search(sentence) and PERSONAL_ILLNESS.search(sentence))
                         or FORENSIC.search(sentence)
                         or (DEATH_MEDICINE.search(sentence) and SEVERE_OUTCOME.search(sentence)))
        if not case_features:
            continue
        window = " ".join(text[max(0,i-2):i+3])
        personal_history = (
            (FAMILY_CARE.search(sentence) and (SELF.search(window) or re.search(r"お見舞い|見舞いに|会いに行", window)))
            or (ALIASED_HEALTH.search(sentence) and CLINICAL_DETAIL.search(window) and not PET.search(sentence))
            or (SELF.search(sentence) and PERSONAL_ILLNESS.search(sentence)
                and RECURRENT.search(window))
        )
        if personal_history and not GENERIC.search(sentence) and not FICTION.search(window):
            return all_ids
        attributed_case = (FORENSIC.search(sentence) and CASE_PARTY.search(window)
                           and has_name and not PUBLIC_ROLE.search(sentence))
        medical_reporting = (DEATH_MEDICINE.search(sentence) and SEVERE_OUTCOME.search(sentence)
                             and PRIVATE_FAMILY_REPORT.search(sentence)
                             and re.search(r"記者会見|遺族が|会見で|実名で", window))
        if (attributed_case or medical_reporting) and not FICTION.search(window) and not GENERIC.search(sentence):
            return all_ids
    hits = [i for i, s in enumerate(text) if SENSITIVE.search(s)]
    possible = hits or any(TREATMENT.search(s) or ILLNESS.search(s) for s in text)
    if not possible:
        return baseline
    names = [_named(s) for s in text]
    narrates = [bool(SELF.search(s) or RELATIVE.search(s) or DIRECT_ACCOUNT.search(s)) for s in text]
    private_page = profile or any(narrates)
    if (any(MINOR_ACCOUNT.search(s) for s in text) and any(ILLNESS.search(s) for s in text)
            and any(INDIVIDUAL_COURSE.search(s) or TREATMENT.search(s) for s in text)):
        return all_ids
    if (private_page and any(CYCLE.search(s) for s in text)
            and any(SINGLE_PERSON_MEASURE.search(s) for s in text)):
        return all_ids
    if private_page and any(FINANCIAL_NARRATIVE.search(s) for s in text):
        return all_ids
    if (any(QUESTIONER.search(s) or ATTRIBUTED_CASE.search(s) for s in text)
            and any(TREATMENT.search(s) and not GENERIC.search(s) for s in text)
            and any(TIMELINE.search(s) and not GENERIC.search(s) for s in text)
            and not any(FICTION.search(s) for s in text)):
        return all_ids
    for i in hits:
        left, right = max(0, i - 3), min(len(text), i + 4)
        context = " ".join(text[left:right])
        sentence = text[i]
        personal = bool(SELF.search(sentence) or RELATIVE.search(sentence)
                        or DIRECT_ACCOUNT.search(sentence) or NONPUBLIC_PARTY.search(sentence))
        # A review can use first person for opinions about a story. Distinguish
        # that framing from an actual life event or a private secondary party.
        personal_event = bool(DIRECT_ACCOUNT.search(sentence) or RELATIVE.search(sentence)
                              or NONPUBLIC_PARTY.search(sentence) or
                              re.search(r"(?:私|僕|俺|わたし|あたし)(?:自身)?(?:は|が|の身|も).{0,40}"
                                        r"(?:された|されて|をした|を受け|と診断|と宣告|が発覚|を告白|の被害|を強要)", sentence))
        if not personal_event:
            quoted_work = bool(FICTION.search(sentence) or
                               (FICTION.search(context) and not personal and not names[i]))
            official_event = bool(PUBLIC_ROLE.search(sentence) and OFFICIAL.search(sentence)
                                  and not NONPUBLIC_PARTY.search(context))
            general = bool(GENERIC.search(sentence) and not personal and not names[i])
            if quoted_work or official_event or general:
                continue
        if personal or (private_page and any(narrates[left:right])
                        and (names[i] or profile or any(narrates[:i]) or any(narrates[i+1:]))):
            return all_ids
        if names[i] or profile:
            return all_ids
        if any(names[left:right]) or any(narrates[left:right]) or profile:
            baseline.update(range(left, right))
    return baseline
