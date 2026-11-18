"""Search a fixed 350,000-document FineWeb2 URL frame for literary chapter pages."""

import argparse
import json
import random
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import collect_selection
import source_snapshot as source

SEED = 20261119481
RATING = re.compile(r"R[ -]?18|Ｒ[－ー]?１８|18禁|18歳未満|１８歳未満|成人向け|官能小説|性的描写|性描写|アダルト", re.I)


def _domain(host, domain):
    return host == domain or host.endswith('.' + domain)


def chapter_kind(url):
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or '').lower()
    except ValueError:
        return None
    path = parsed.path.lower()
    if _domain(host, 'aozora.gr.jp') and re.search(r'/cards/\d+/files/[^/]+\.html?$', path):
        return 'aozora'
    if host in ('novel18.syosetu.com', 'ncode18.syosetu.com', 'novel18.syosetu.org') and re.match(r'/n[a-z0-9]+/\d+/?$', path):
        return 'novel18'
    if host in ('ncode.syosetu.com', 'novel18.syosetu.com') and re.fullmatch(r'/n[a-z0-9]+/(?:\d+/)?', path):
        return 'syosetu-other' if host == 'ncode.syosetu.com' else 'novel18-short'
    if _domain(host, 'syosetu.org') and re.search(r'/novel/\d+/\d+\.html?$', path):
        return 'hameln'
    if _domain(host, 'alphapolis.co.jp') and re.search(r'/novel/.+/episode/\d+', path):
        return 'alphapolis'
    if _domain(host, 'estar.jp') and re.search(r'/novels/\d+/view', path):
        return 'estar'
    if _domain(host, 'pixiv.net') and '/novel/show.php' in path:
        return 'pixiv'
    if any(_domain(host, site) for site in ('kannou.info', 'eropara.net', 'erotica.jp', 'adult-novel.net',
                                            'ero-novel.org', 'erotic-novel.net', 'syosetu18.jp')):
        return 'other-specialist'
    return None


def draw(shard):
    previous, = collect_selection.frame_groups(shard, 2026111917, 1000000)
    rng = random.Random(f'literature-urls-v1:{SEED}:{source.REVISION}:{shard.number}')
    options = [g for g in range(shard.groups) if g != previous]
    return previous, rng.choice(options)


def scan_shard(shard):
    count = 0
    found = Counter()
    ratings = Counter()
    with source.open_shard(shard, read_ahead=0) as reader:
        for group in draw(shard):
            hits = {}
            for row, data in reader.rows(group, columns=('url',)):
                count += 1
                kind = chapter_kind(data['url'])
                if kind:
                    hits[row] = kind
                    found[kind] += 1
            if hits:
                for row, data in reader.rows(group, columns=('text',)):
                    if row in hits and RATING.search(data['text']):
                        ratings[hits[row]] += 1
    return count, found, ratings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=5)
    args = parser.parse_args()
    total = 0
    found, ratings = Counter(), Counter()
    with ThreadPoolExecutor(args.workers) as pool:
        for count, hits, marked in pool.map(scan_shard, source.shards()):
            total += count
            found.update(hits)
            ratings.update(marked)
    print(json.dumps({'revision': source.REVISION, 'second_group_seed': SEED,
                      'documents': total, 'url_hits': dict(found), 'rating_cues': dict(ratings)}, indent=2))


if __name__ == '__main__':
    main()
