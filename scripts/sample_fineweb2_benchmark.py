"""Draw a private, site- and genre-balanced benchmark sample from the cleaned FineWeb2 draw."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import html
import json
from pathlib import Path
import random
import re
from urllib.parse import urlsplit

from ahocorasick_rs import BytesAhoCorasick, Implementation

from local_data import data_root
from passage_methods import source_fragments
from register_audit import name_of_site
from sample_retained_100k import ROOT, read_frame, read_group
from selection_manifest import _publish


SEED = 202611192000
SITE_CAP = 2
QUOTAS = {
    "Reference and how-to": 390,
    "Personal writing and blogs": 360,
    "News and public information": 280,
    "Questions and community discussion": 120,
    "Products, services and reviews": 250,
    "Fiction, arts and culture": 200,
    "Other or unclear": 400,
}
SIGNALS = {
    "Reference and how-to": (
        r"とは.{0,45}(?:です|である)|使用方法|作り方|手順|設定方法|詳しく解説|仕組み|定義|手軽に作|材料を|(?:ボタン|メニュー)を[選押]",
        r"インストール|サーバー|データベース|機能|使い方|ダウンロード|手作り|解説|レシピ|コマンド",
    ),
    "Personal writing and blogs": (
        r"日記|行ってきました|買ってきました|帰ってきました|行って来ました|我が家|うちの子|自分のブログ|お久しぶり",
        r"私[はものが]|わたし|僕[はものが]|なんだよね|でしたね|ちゃいました|そう思いました|今朝|昨日は|先日|帰宅|最近は",
    ),
    "News and public information": (
        r"と発表した|と明らかにした|記者会見|市は.{0,35}発表|衆議院|自治体|統計調査|行政機関|公式発表",
        r"記者|政府|発表|委員会|選挙|報道|条例|予算|制度の改正|開催した|調査結果|市役所|農林水産省",
    ),
    "Questions and community discussion": (
        r"ベストアンサー|質問なのですが|教えて(?:くだ|下)さい|ご存知の方|質問者|ご回答|質問です|(?:名無しさん|スレッド)",
        r"回答|質問|教えて|でしょうか[？?。]|困っています|ありませんか[？?。]|できますか[？?。]|よろしくお願いします",
    ),
    "Products, services and reviews": (
        r"商品情報|ご注文|送料無料|販売価格|お申し込み|予約受付|在庫|直営店|購入者|利用料金|商品レビュー|キャンペーン実施",
        r"商品|お客様|お客さま|送料|購入|口コミ|通販|価格|販売|レビュー|サービス|当店|店舗",
    ),
    "Fiction, arts and culture": (
        r"小説家になろう|カクヨム|青空文庫|物語の|短編小説|と囁[いく]|と呟[いく]|とつぶや[いく]|あらすじ|展覧会|劇場公開|上映作品",
        r"小説|物語|映画|漫画|登場人物|映画館|作品|ミュージアム|演奏会|コンサート|美術|公演",
    ),
}
SIGNALS = {k: tuple(re.compile(pattern) for pattern in v) for k, v in SIGNALS.items()}
HOSTS = {
    "Reference and how-to": r"(?:^|\.)(?:wikipedia\.org|wiktionary\.org|qiita\.com|zenn\.dev|cookpad\.com|weblio\.jp|dictionary\.goo\.ne\.jp)$",
    "Personal writing and blogs": r"(?:^|\.)(?:ameblo\.jp|hatenablog\.(?:com|jp)|hatena\.ne\.jp|blogspot\.com|livedoor\.blog|blog\.livedoor\.jp|note\.com)$",
    "News and public information": r"(?:^|\.)(?:go\.jp|lg\.jp|nhk\.or\.jp|asahi\.com|mainichi\.jp|yomiuri\.co\.jp|jiji\.com|sankei\.com|nikkei\.com|kyodonews\.net)$",
    "Questions and community discussion": r"(?:^|\.)(?:chiebukuro\.yahoo\.co\.jp|oshiete\.goo\.ne\.jp|okwave\.jp|5ch\.net|2ch\.sc|teratail\.com)$",
    "Products, services and reviews": r"(?:^|\.)(?:rakuten\.co\.jp|amazon\.co\.jp|kakaku\.com|tabelog\.com|jalan\.net|shopping\.yahoo\.co\.jp)$",
    "Fiction, arts and culture": r"(?:^|\.)(?:syosetu\.com|kakuyomu\.jp|aozora\.gr\.jp|pixiv\.net|eiga\.com|filmarks\.com)$",
}
HOSTS = {k: re.compile(v) for k,v in HOSTS.items()}


GENRE_MINIMUM = {
    "Reference and how-to": 4,
    "News and public information": 4,
    "Questions and community discussion": 4,
}


def genre_hint(host, nearby, source):
    scores = {}
    document_head = source[:1800]
    for label, (strong, weak) in SIGNALS.items():
        host_match = HOSTS[label].search(host)
        local_hits = len(strong.findall(nearby))
        if label in GENRE_MINIMUM and not host_match and not local_hits:
            continue
        scores[label] = (6*bool(host_match)
                         + 3*min(local_hits, 2)
                         + min(len(weak.findall(nearby)), 4)
                         + min(len(strong.findall(document_head)), 2))
    ranked = sorted(scores, key=scores.get, reverse=True)
    if not ranked:
        return "Other or unclear"
    best = ranked[0]
    if (scores[best] < GENRE_MINIMUM.get(best, 3)
            or (len(ranked) > 1 and scores[best] == scores[ranked[1]])):
        return "Other or unclear"
    return best


def matched_occurrences(cache, surfaces):
    entries = [value.encode("utf-8") for value in surfaces]
    machine = BytesAhoCorasick(entries, implementation=Implementation.ContiguousNFA)
    hits = {}
    repeats = set()
    pages = 0
    for shard, groups in read_frame():
        for group in groups:
            for row, record in read_group(cache, shard, group):
                pages += 1
                text = record["text"]
                indices = {i for i, _, _ in machine.find_matches_as_indexes(text.encode("utf-8"), overlapping=True)}
                if not indices:
                    continue
                wanted = {surfaces[i] for i in indices}
                fragments = list(source_fragments(text))
                for j, part in enumerate(fragments):
                    if part.text not in wanted or part.text in repeats:
                        continue
                    if part.text in hits:
                        hits.pop(part.text)
                        repeats.add(part.text)
                        continue
                    try:
                        host = urlsplit(record["url"] or "").hostname
                    except ValueError:
                        host = None
                    prev = fragments[j-1].text if j else ""
                    after = fragments[j+1].text if j+1 < len(fragments) else ""
                    hits[part.text] = {
                        "fineweb2_row": row, "shard": shard, "source_group": group, "start": part.start,
                        "end": part.end, "host": host, "site": name_of_site(host) if host else None,
                        "text": part.text, "previous": prev, "next": after,
                        "genre_hint": genre_hint(host or "", prev+" "+part.text+" "+after, text),
                    }
                    if text[part.start:part.end] != part.text:
                        raise ValueError("Selected surface does not match source offsets")
        if (shard+1)%20 == 0:
            print(f"Matched source fragments through shard {shard+1}", flush=True)
    return hits, repeats, pages


# Contextually checked reject from the first preview.
PREVIEW_REJECTS = {"76dd7a68ae91ff5113661bb2d9785e75ce813cad03b6cd2fae2fc3e7bcd94e37"}


CONTEXT_REJECTS = {(2605362, 1291), (246815143, 1297), (32896932, 168), (268813417, 597),
                   (58560455, 206), (52057782, 381), (42285901, 2644)}
PREVIEW_ROWS = {
    "Reference and how-to": (192489280, 91698776, 186099876),
    "Personal writing and blogs": (75891413, 245136409, 88916107),
    "News and public information": (195109166, 175117261, 155854448),
    "Questions and community discussion": (11168051, 259123719, 10635197),
    "Products, services and reviews": (189774129, 78408005, 202569538),
    "Fiction, arts and culture": (95558829, 107655031, 261551162),
    "Other or unclear": (283019248, 13416750, 193679735),
}


def draw(hits):
    pools = defaultdict(list)
    for row in hits.values():
        if not (row["site"] and row["previous"] and row["next"]):
            continue
        if hashlib.sha256(row["text"].encode()).hexdigest() not in PREVIEW_REJECTS:
            pools[row["genre_hint"]].append(row)
    used_pages = set()
    site_counts = Counter()
    output = []
    for label, quota in sorted(QUOTAS.items(), key=lambda pair: len(pools[pair[0]]) / pair[1]):
        rows = sorted(pools[label], key=lambda r: (r["fineweb2_row"], r["start"]))
        random.Random(f"{SEED}:{label}").shuffle(rows)
        count = 0
        for row in rows:
            if (row["fineweb2_row"], row["start"]) in CONTEXT_REJECTS:
                continue
            if row["fineweb2_row"] in used_pages or site_counts[row["site"]] >= SITE_CAP:
                continue
            used_pages.add(row["fineweb2_row"])
            site_counts[row["site"]] += 1
            output.append(row)
            count += 1
            if count == quota:
                break
        if count != quota:
            raise ValueError(f"The {label} pool supplied {count} of {quota} requested sentences")
    random.Random(SEED).shuffle(output)
    return output, {label: len(pool) for label,pool in pools.items()}, site_counts


def preview(rows):
    panels = defaultdict(list)
    for row in rows:
        panels[row["genre_hint"]].append(row)
    lines = ['<!doctype html><html lang="ja"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<title>FineWeb2 benchmark sample in context</title>',
             '<style>body{max-width:56rem;margin:2rem auto;padding:0 1rem;font-family:system-ui;line-height:1.8} article{border-top:1px solid #ddd;padding:.8rem 0} p{white-space:pre-wrap;margin:.35rem 0} .center{font-weight:650} small{color:#555}</style>',
             '<h1>FineWeb2 benchmark sample in context</h1>',
             '<p>Three examples from each provisional genre. The selected sentence is bold.</p>']
    for label in QUOTAS:
        lines.append(f"<h2>{html.escape(label)}</h2>")
        by_row = {row["fineweb2_row"]:row for row in panels[label]}
        reviewed = [by_row[key] for key in PREVIEW_ROWS[label] if key in by_row]
        remaining = [row for row in panels[label] if row not in reviewed]
        examples = reviewed + random.Random(f"{SEED}:preview:{label}").sample(remaining,3-len(reviewed))
        for row in examples:
            lines.append(f"<article><small>{html.escape(row['host'])} · {row['fineweb2_row']}</small>"
                         f"<p>{html.escape(row['previous'])}</p>"
                         f"<p class='center'>{html.escape(row['text'])}</p>"
                         f"<p>{html.escape(row['next'])}</p></article>")
    return "\n".join(lines+["</html>"])+"\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    frame = json.loads((ROOT/"docs/retained-100000-v2-frame.json").read_bytes())
    original = (data_root() / "local-sample/retained-100000-v2.txt").read_bytes()
    if hashlib.sha256(original).hexdigest() != frame["text_file_sha256"]:
        raise ValueError("Input differs from the cleaned 100,000-sentence draw")
    surfaces = sorted({line.split("\t",1)[1] for line in original.decode("utf-8").splitlines()})
    hits, repeats, pages = matched_occurrences(args.cache, surfaces)
    if pages != frame["counts"]["pages"]:
        raise ValueError("Incomplete source frame")
    rows, pools, sites = draw(hits)
    result = "".join(json.dumps(row, ensure_ascii=False, separators=(",",":"))+"\n" for row in rows).encode()
    summary = {"seed": SEED, "selected": len(rows), "selected_by_genre_hint": QUOTAS,
               "eligible_by_genre_hint": pools, "distinct_sites": len(sites),
               "max_sentences_per_site": max(sites.values()), "source_pages_scanned": pages,
               "cleaned_distinct_surfaces": len(surfaces), "unambiguous_source_matches": len(hits),
               "ambiguous_source_matches": len(repeats), "input_sha256": frame["text_file_sha256"],
               "output_jsonl_sha256": hashlib.sha256(result).hexdigest()}
    _publish(args.output/"fineweb2-2000.jsonl.gz", gzip.compress(result, mtime=0))
    _publish(args.output/"fineweb2-context-preview.html", preview(rows).encode())
    _publish(args.output/"fineweb2-2000-summary.json", (json.dumps(summary,indent=2)+"\n").encode())
    print(json.dumps(summary,indent=2), flush=True)


if __name__ == "__main__":
    main()
