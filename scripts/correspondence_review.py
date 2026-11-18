"""Optional source referrals for personal youth questions and linked private membership."""

import re
import unicodedata


SCHOOL_SELF = re.compile(r'(?:小学生|中学生|高校生|中学[1-3一二三](?:年生?)?|高校[1-3一二三](?:年生?)?|'
                         r'小[1-6一二三四五六]|[中高][1-3一二三]|(?:1[0-7]|[6-9])歳)(?:[の、,\s]{0,2})'
                         r'(?:女子|男子|女です|男です|で[すして]|なの|の私|の僕|になります)|'
                         r'(?:私|わたし|僕|ぼく|俺)(?:は|が|も).{0,12}(?:高校生|中学生|小学生|[中高][1-3一二三])')
QA = re.compile(r'質問者|投稿者|相談者|質問と回答|質問[・/＆&]回答|回答(?:数|者|受付)|'
                r'ベストアンサー|締切済|解決済|知恵袋|みんなの相談|お悩み相談|Q\s*[&＆]\s*A')
INDEXED = re.compile(r'質問[・/＆&]回答|関連(?:する|した)?(?:質問|Q&A)|質問(?:詳細|一覧|募集)|'
                     r'回答(?:履歴|日時|受付|数|ページ)|ベストアンサー|締切済|解決済|みんなの相談')
IDENTITY = re.compile(r'ニックネーム|ハンドルネーム|ペンネーム|質問者の(?:ページ|プロフィール|履歴)|'
                      r'投稿者[：:]\s*[^\s。]{2,16}|質問者[：:]\s*[^\s。]{2,16}|'
                      r'(?:自己紹介|著者プロフィール|筆者紹介|私のプロフィール)[：:\s]|'
                      r'[@＠][A-Za-z0-9_]{2,}|(?:さん|くん|ちゃん)[（(].{0,22}(?:歳|才|県|市|区)')
SOCIAL = re.compile(r'同じ(?:学校|クラス|部活|中学|高校)|同級生|部活(?:に|の|で)|部員|先輩|後輩|'
                    r'(?:父親|母親|両親|親|先生|担任)(?:は|が|に|と|から)|'
                    r'(?:家庭|クラス|学校)(?:内|では|に行け|に行きたく|で.{0,6}言わ)')
PERSONAL_PROBLEM = re.compile(r'誰にも|言え(?:な|ず)|打ち明け|内緒|恥ずかし|悩(?:み|ん|ま)|困って|'
                              r'怖(?:い|く)|こわい|しんど|辛(?:い|く)|つら(?:い|く)|心配|不安|助けて|からかわ|泣いて')
BODY = re.compile(r'痛(?:い|み|く|む)|かゆ|痒|腫れ|血が|出血|できもの|下着|肌に|胸(?:に|が|の)|'
                  r'体調|生理|性器|陰部|おりもの|尿|便に|体重|勃起|皮(?:が|を)|包皮|毛が|'
                  r'眠れな|食べられな|食べれな|吐き|太って|にきび|ニキビ|病院に行')
COURSE = re.compile(r'最近|この[前頃]|先週|先月|昨日|ずっと|毎日|たまに|何度|[0-9一二三四五六七]年前|'
                    r'前から|なって|なりました|出てき|出ます|しません|ですが|のですが|なのですが')
PARTY_OR_FAITH = re.compile(r'政党|支持政党|党員|入党|離党|党籍|信者|信仰|信徒|入信|改宗|'
                            r'宗派|宗教|仏教|佛教|キリスト教|カトリック|プロテスタント|ムスリム|イスラム教|無神論者|'
                            r'政治|思想|市民運動|多様性|少数派|マイノリティ|当事者')
VOICE = r'(?:私|わたし|僕|ぼく|俺|筆者|自分)(?:自身)?(?:は|が|も)'
AFFIRM = re.compile(VOICE+r'[^。!?！？\n]{0,34}(?:党員|信者|信徒|教徒|仏教徒|ムスリム|無神論者|党籍を持|'
                    r'入党し|入信し|に改宗し|を信仰し)|'
                    r'(?:私|僕|わたし|筆者)の(?:信仰する宗教|宗派|所属政党|支持政党|党籍)(?:は|が|を|[：:])')
GENERIC_FICTION = re.compile(r'登場人物|劇中|作中|架空の(?:相談|事例|人物)|設定の|小説の主人公|ドラマの主人公|'
                             r'(?:例文|設問|練習問題|問題文|台詞|セリフ)(?:[：:]|として|の例)')
PROFESSIONAL = re.compile(r'(?:当選|立候補|代表質問|党首|政党代表|衆議院議員|参議院議員|市議会議員|'
                          r'府議会議員|県議会議員|教区長|住職|宗務総長|教団代表)(?:[。、「\s]|として|を務|の立場|です)')
NEGATED = re.compile(r'^\s*(?:では(?:ない|ありま(?:せん|したことがな))|じゃ(?:ない|ありません)|でなく|ではなく|だと仮定|だとしたら)')


def referrals(source):
    """Return reason classes only; scientific, political and school topics are eligible."""
    text = unicodedata.normalize('NFKC', source)
    reasons = set()
    if QA.search(text):
        account = IDENTITY.search(text)
        indexed = INDEXED.search(text)
        for match in SCHOOL_SELF.finditer(text):
            window = text[max(0,match.start()-120):match.end()+160]
            if GENERIC_FICTION.search(window):
                continue
            if account and SOCIAL.search(window) and PERSONAL_PROBLEM.search(window):
                reasons.add('youth_personal_correspondence')
            if indexed and BODY.search(window) and (COURSE.search(window) or PERSONAL_PROBLEM.search(window)):
                reasons.add('youth_first_person_health')
    if PARTY_OR_FAITH.search(text) and IDENTITY.search(text):
        for match in AFFIRM.finditer(text):
            window = text[max(0,match.start()-100):match.end()+100]
            if not (GENERIC_FICTION.search(window) or PROFESSIONAL.search(window) or NEGATED.match(text[match.end():])):
                reasons.add('profiled_self_affiliation')
    return reasons
