"""Identify course reviews that recombine sales copy from independent campaigns."""

import base64
from collections import defaultdict
from functools import cache
from hashlib import blake2b
import json
from pathlib import Path
import re
import unicodedata


BANK_PATH = Path(__file__).with_name("spam_endorsement_fragments.json")
# Reviewed before round 61. Each entry names a different advertised product.
# Two products share a publisher. They cannot corroborate each other.
REFERENCES = {
    306688360: "michellegeorgiana.com",
    383057276: "lifetrainllc.com",
    251319338: "ogaken.org",
    217991209: "syndicatedclothing.com",
    280869791: "astgo.org",
    342568511: "astgo.org",
}
GRAM = 12
JAPANESE_RUN = re.compile(r"[ぁ-ゖァ-ヶ一-龯々ー]{12,}")
REVIEW_ROLES = tuple(map(re.compile, (
    r"話題|注目|人気|耳に|評判|認知度|噂",
    r"探し|探す|調べ|確認|チェック|検索|情報を集め",
    r"体験者|評価|感想|支持|口コミ|クチコミ|認められ",
    r"確信|納得|おすすめ|オススメ|チャンス|買い得|最良|信頼|間違いな|見逃せ",
    r"効果|成果|解決|実践|結果|変化",
)))
PROMOTIONAL_LINE = re.compile(r"人気|評判|認知度|体験|知り|見逃|心配|効果|価値|評価|感想|間違い|"
                              r"本当|お買い得|認められ|支持|信頼|おすすめ|確信|納得|チャンス|参考|最良")
CHROME = re.compile(r"https?://|公式サイト|クリック|注文はこちら|購入はこちら|ダウンロードはこちら|"
                    r"著作権|Copyright|プライバシー")
CITED = re.compile(r"引用|出典|転載|宣伝文句|広告文(?:の例|を比較|を検証)|口コミを比較|"
                   r"誇大広告|消費者センター|国民生活センター")
TITLE = re.compile(r"^(.{4,70}?)(?:\s+(?:に|の|が|は|って)|(?:における|に関する|について|の(?:効果|評判|方法|内容|感想|検証|やり方)))")


def fragment_id(fragment):
    return blake2b(fragment.encode(), digest_size=8, person=b"ja-yomi-endorse").digest()


def line_fragments(line):
    for run in JAPANESE_RUN.finditer(line):
        for index in range(run.start(), run.end() - GRAM + 1):
            yield index, fragment_id(line[index:index + GRAM])


def build_bank(records):
    """Rebuild the fingerprint file from {FineWeb2 row: original text}."""
    result = {}
    for row in REFERENCES:
        lines = unicodedata.normalize("NFKC", records[row]).splitlines()
        title = TITLE.match(lines[0].strip())
        product = title[1].strip() if title else lines[0].strip()
        fingerprints = set()
        for line in lines[1:]:
            if CHROME.search(line) or not PROMOTIONAL_LINE.search(line):
                continue
            for _, key in line_fragments(line.replace(product, " ")):
                fingerprints.add(key)
        result[str(row)] = base64.b64encode(b"".join(sorted(fingerprints))).decode()
    return (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()


@cache
def fingerprint_sources():
    bank = json.loads(BANK_PATH.read_text(encoding="utf-8"))
    if set(bank) != {str(row) for row in REFERENCES}:
        raise ValueError("Endorsement reference bank does not match the reviewed documents")
    sources = defaultdict(set)
    for row, encoded in bank.items():
        bits = base64.b64decode(encoded, validate=True)
        if not bits or len(bits) % 8:
            raise ValueError("Incomplete endorsement fingerprint bank")
        for start in range(0, len(bits), 8):
            sources[bits[start:start + 8]].add(REFERENCES[int(row)])
    return sources


def recombined_endorsement(text, host):
    """Require a repeated product and independent appeals borrowed on different lines."""
    if not 130 <= len(text) <= 950 or CITED.search(text):
        return False
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not 5 <= len(lines) <= 26:
        return False
    title = TITLE.match(lines[0])
    if not title or title[1].strip() not in "\n".join(lines[1:]):
        return False
    if sum(bool(role.search(text)) for role in REVIEW_ROLES) < 4:
        return False

    source_for = fingerprint_sources()
    hostname = (host or "").lower().rstrip(".")
    other_publishers = {publisher for publisher in REFERENCES.values()
                        if hostname != publisher and not hostname.endswith("." + publisher)}
    evidence = []
    for line_number, line in enumerate(lines[1:]):
        if not PROMOTIONAL_LINE.search(line) or CHROME.search(line):
            continue
        fragments = list(line_fragments(line))
        for source in other_publishers:
            start = end = None
            # Adjacent overlapping fingerprints from one source form one phrase.
            for index, fingerprint in fragments:
                if source not in source_for.get(fingerprint, ()):
                    continue
                if end is None or index > end:
                    if end is not None:
                        evidence.append((line_number, line[start:end], source))
                    start = index
                end = index + GRAM
            if end is not None:
                evidence.append((line_number, line[start:end], source))
    for index, (line, phrase, site) in enumerate(evidence):
        for other_line, other_phrase, other_site in evidence[index + 1:]:
            if (line != other_line and site != other_site and phrase not in other_phrase
                    and other_phrase not in phrase and (len(phrase) + len(other_phrase)) * 100 >= len(text) * 7):
                return True
    return False
