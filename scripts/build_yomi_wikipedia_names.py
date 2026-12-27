"""Extract unanimous name readings from Japanese Wikipedia pages-articles XML shards.

Usage: python scripts/build_yomi_wikipedia_names.py *.xml*.bz2 > lexicon/wikipedia-names.tsv
Source: Japanese Wikipedia contributors, https://dumps.wikimedia.org/jawiki/20261201/
Extracted, filtered and aggregated under https://creativecommons.org/licenses/by-sa/4.0/
"""

import bz2, re, sys, html
from collections import Counter, defaultdict
from pathlib import Path

brackets = re.compile(
    rb"(?:\xef\xbc\x88|\()[ \t]*(?:\xe3[\x81-\x83][\x80-\xbf]){1,14}(?:[ \t]|\xe3\x80\x80|\xe3\x83\xbb)"
)
person = re.compile(
    r"\[\[(?i:category):[^\n\]]*(?:人物|年生|年没|生年不明|没年不明|生没年不詳|出身の人)"
)
han = "一-鿿㐀-䶿々𠀀-𪛟"
name = f"[{han}ぁ-ゖァ-ヺー]"
pair = re.compile(
    rf"(?<![{han}ァ-ヺー])([{han}]{{1,5}}|{name}{{1,5}})[ 　]+({name}{{1,8}})\s*[（(]\s*([ぁ-ゖァ-ヺー]{{1,14}})[ 　・]+([ぁ-ゖァ-ヺー]{{1,14}})(?=[）)、,\s/／])"
)
clean = re.compile(r"['\[\]]|[\ufe00-\ufe0f\U000e0100-\U000e01ef]")
kana = re.compile("[ぁ-ゖァ-ヺー]+")
has_han = re.compile(f"[{han}]")


def hira(t):
    return "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in t)


def run(page):

    if b"<ns>0</ns>" not in page[:1000] or b"<redirect " in page[:1200]:
        return

    i = page.find(b"<text ")
    if i == -1:
        return
    seen = set()
    title = None
    for m in brackets.finditer(page, i):
        w = page[max(i, m.start() - 110) : m.end() + 60].decode("utf8", "ignore")
        if title is None:
            title = html.unescape(
                page.split(b"<title>", 1)[1].split(b"</title>", 1)[0].decode()
            )
            base = (
                clean.sub("", title.split(" (")[0]).replace(" ", "").replace("　", "")
            )
            pid = page.split(b"<id>", 1)[1].split(b"</id>", 1)[0].decode()
        w = clean.sub("", w)
        for x in pair.finditer(w):
            a, b, c, d = x.groups()
            if not has_han.search(a + b):
                continue
            c, d = hira(c), hira(d)
            if any(kana.fullmatch(k) and hira(k) != v for k, v in [(a, c), (b, d)]):
                continue
            if (a, b, c, d) in seen:
                continue
            seen.add((a, b, c, d))
            lead = a + b == base and bool(person.search(page.decode("utf8")))
            yield pid, title, "S" if lead else "B", a, b, c, d


def records(path):
    if path.suffix == ".tsv":
        with path.open() as stream:
            for line in stream:
                yield line.rstrip("\n").split("\t")
        return
    with bz2.open(path) as stream:
        rem = b""
        while buf := stream.read(524288):
            pages = (rem + buf).split(b"</page>")
            rem = pages.pop()
            for page in pages:
                yield from run(page)


def invalid(l, r, lr, rr, kind):
    if (
        lr.endswith("だいめ")
        or lr
        in (
            "しょだい",
            "ぼーかる",
            "ゔぉーかる",
            "ぎたー",
            "どらむ",
            "べーす",
            "ふりーらいたー",
            "まうんてん",
            "まんちぇすたー",
        )
        or rr == "の"
    ):
        return True
    if lr in {
        "ういんぐすーつ",
        "くらしっく",
        "すけーと",
        "ぐろーばるきっちん",
        "あーとでぃれくたー",
    } or r.endswith(("さん", "くん")):
        return True
    if kind == "B" and (
        len(l) > 4
        or len(r) > 5
        or re.search(r"[はのにがをとで]", l)
        and not re.fullmatch("[ぁ-ゖ]+", l)
        or re.search(r"本名|別名|旧姓|氏名|名義|^[ぁ-ゖ]+[一-鿿]", l)
        or r.endswith("選手")
    ):
        return True
    return False


def build(files):
    pages = set()
    readings = defaultdict(set)
    counts = Counter()
    for path in files:
        for pid, title, kind, l, r, lr, rr in records(path):
            if (pid, l, r, lr, rr) in {
                ("1323299", "田中", "町子", "おおぎまち", "まちこ"),
                ("4287389", "田中", "万紀子", "めぞ", "そぷらの"),
                ("204889", "西村", "朗", "かめらーた", "とうきょう"),
                ("3940936", "加藤", "一華", "ぼんぼんあかでみー", "いっちー"),
            }:
                continue
            if invalid(l, r, lr, rr, kind):
                continue
            subject = kind == "S" and pid not in pages
            if subject:
                pages.add(pid)
            for role, (word, value) in enumerate(((l, lr), (r, rr))):
                readings[word, role].add(value)
                if subject:
                    counts[word, role] += 1
    for (word, role), count in sorted(counts.items()):
        variants = readings[word, role]
        if count < (10, 50)[role] or len(variants) != 1 or kana.fullmatch(word):
            continue
        reading = "".join(
            chr(ord(c) + 96) if "ぁ" <= c <= "ゖ" else c for c in next(iter(variants))
        )
        standalone = not readings.get((word, 1 - role), set()) - variants
        print(word, role, reading, count, int(standalone), sep="\t")


if __name__ == "__main__":
    if not sys.argv[1:]:
        raise SystemExit(__doc__)
    build(map(Path, sys.argv[1:]))
