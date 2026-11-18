"""Bounded aggregate study of work ratings on pinned Japanese literary pages, shards 0–19."""

import argparse
import json
import re
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import audit_final_selection as audit
import chapter_frame as chapters
import external_selection
import hoshizora_selection as hoshizora
import precision_policy
import privacy_screen

PLAN = "57520944113954fb6d6a2fae364740e7078a3fcf52f301f07be43bedcfcaef7b"
SPECIAL = {"other-specialist", "novel18", "novel18-short"}
PRIMARY = {"hoshizora-work", "kakuyomu-episode"}
ADULT = re.compile(
    r"成人向け|成人指定|18歳(?:以上|未満)|(?<![A-Z])R[ ー‐−-]?18(?![0-9])|18禁|官能(?:小説|文学)|エロ(?:小説|ティカ)|成人小説|アダルト小説",
    re.I,
)
WEAK = re.compile(r"性(?:的(?:な)?)?描写|(?<!理)性的(?:な)?(?:表現|内容|シーン)|性表現")
R15 = re.compile(r"(?<![A-Z])R[ -]?15(?![0-9])", re.I)
NONADULT = re.compile(r"全年齢(?:対象|向け)?|児童向け|少年向け|青年向け")
NOTICE = re.compile(
    r"年齢確認|年齢認証|入場.{0,8}確認|歳未満.{0,12}(?:利用|入場)|作品(?:一覧|を探す)|ランキング|利用規約"
)
WORK_LABEL = re.compile(
    r"(?:本作(?:品)?|この作(?:品)?|当作(?:品)?|この小説|対象年齢|レーティング|年齢指定|ジャンル|タグ)[はの\s【「[(：:]*(?:大人の|男女の)?(?:成人向け|R[ -]?18|18禁|官能小説|エロ小説|成人小説)",
    re.I,
)
LENGTH = r"(?:掌編|短編|中編|長編|小編|短篇|中篇|長篇)"
WORK_OUTLINE = r"小説[\s・,、/|\-]*" + LENGTH
HOSHIZORA = re.compile(WORK_OUTLINE + r".{0,60}?(?:成人向け|成人指定|R[ -]?18)", re.I | re.S)
SELF_NOTICE = re.compile(r"性描写(?:有り|あり)")
ACT = re.compile(r"愛撫|性行為|性交(?:渉)?|セックス|情交|まぐわ|絶頂に達|オーガズム")
DESIRE = re.compile(r"情欲|情慾|肉欲|肉慾|欲情|性欲|性的興奮|劣情")
# A potential narrative passage must contain both classes in a local window.
# It still needs an independent genre judgment before any occurrence could count.
REVIEW = re.compile(r"(?:書評|レビュー|おす[す薦]め|他の作品|別作|ランキング)")


def signals(text, kind):
    lines = unicodedata.normalize("NFKC", text).splitlines()
    flat = "\n".join(lines)
    marked = [s for s in lines if ADULT.search(s)]
    adult_navigation = any(NONADULT.search(s) or NOTICE.search(s) for s in marked)
    # Cross-line publisher metadata follows the reviewed original work information box.
    outlines = list(HOSHIZORA.finditer(flat)) if kind == "hoshizora-work" else []
    own = any(not (NONADULT.search(m[0]) or NOTICE.search(m[0])) for m in outlines)
    declared = any(
        WORK_LABEL.search(s) and not (NONADULT.search(s) or NOTICE.search(s) or REVIEW.search(s))
        for s in marked
    )
    flags = set()
    if own or declared:
        flags.add("plausible_work_adult_label")
    if adult_navigation:
        flags.add("shared_or_mixed_adult_notice")
    if marked and not (own or declared or adult_navigation):
        flags.add("unattached_adult_cue")
    if any(DESIRE.search(flat[max(0, m.start() - 350) : m.end() + 350]) for m in ACT.finditer(flat)):
        flags.add("potential_adult_narrative")
    if SELF_NOTICE.search(flat):
        flags.add("publisher_style_sexual_notice")
    if WEAK.search(flat):
        flags.add("sexual_content_notice")
    if R15.search(flat):
        flags.add("r15_notice")
    if kind == "hoshizora-work" and re.search(WORK_OUTLINE, flat):
        flags.add("recognizable_work_length_metadata")
    if NONADULT.search(flat):
        flags.add("other_age_labels")
    return flags


def positive():
    data = json.loads(
        (Path(__file__).resolve().parents[1] / "docs/external-selection-v3.json").read_bytes()
    )
    external_selection.verify(data)
    work = data["hoshizora"]
    url = (
        f"https://web.archive.org/web/{work['archive_timestamp']}id_/https://slib.net/{work['work_id']}"
    )
    raw = hoshizora._fetch(url, 200_000)
    hoshizora._check_html(raw, work)
    html = raw.decode()
    outline = re.search(r'<div class="workinfo-outline"[^>]*>.*?</ul>', html, re.S)[0]
    tags = re.findall(r"<li(?: [^>]*)?>([^<]+)</li>", outline)
    if "plausible_work_adult_label" not in signals("\n".join(tags), "hoshizora-work"):
        raise ValueError("Missed the edition-verified work-specific rating control")
    return work["html_sha256"]


def earlier_reviewed_rows():
    docs = Path(__file__).resolve().parents[1] / "docs"
    names = (
        "spelling-supplements",
        "general-fluency-trial",
        "register-audit-labels",
        "reversible-encoding-study",
        "genre-supplements",
        "qualified-topic-supplements",
        "body-length-holdout",
    )

    def rows(value):
        if isinstance(value, list):
            for record in value:
                yield from rows(record)
        if isinstance(value, dict):
            if isinstance(value.get("row"), int):
                yield value["row"]
            for record in value.values():
                yield from rows(record)

    return {row for name in names for row in rows(chapters.load_json(docs / f"{name}.json"))}


def shard_review_exclusions(config, shard, groups, source, bounded, historical):
    excluded = set(historical)
    pre, pre_rng = audit.frame_group(shard, config)
    prospective, prospect_rng = audit.frame_group(shard, config, prospective=True)
    register, _ = audit.register_group(shard)
    for n in {pre, prospective, register, min(groups)}:
        geo = source.groups[n]
        population = range(geo.first_row, geo.first_row + geo.rows)
        used = audit.register_overlap(shard, geo)
        excluded.update(used)
        excluded.update(audit.precision_smoke_rows(shard, geo, config, bounded))
        if n == pre:
            excluded.update(pre_rng.sample(population, min(len(population), audit.PER_SHARD)))
        if n == prospective:
            available = [r for r in population if r not in bounded and r not in used]
            excluded.update(
                prospect_rng.sample(available, min(len(available), audit.PROSPECTIVE_PER_SHARD))
            )
    return excluded


def privacy_clear(record, config, overlay):
    text = record["text"]
    return (
        audit.allowed_source(text, config)
        and not overlay.privacy_hold(text)
        and not privacy_screen.private_spans(text)
        and not audit.evidence(record)[1]
    )


def study(state, publisher_check=False):
    config = chapters.load_json(state / "candidate-05-precision/candidates/policy.json")
    directory = state / "literary-frame/expanded-v2/cache" / PLAN
    if (
        chapters.digest(config) != chapters.Q5
        or chapters.digest(chapters.load_json(directory / "plan.json")) != PLAN
    ):
        raise ValueError("Unexpected source frame or URL recognizer")
    catalog = chapters.source.shards()
    bounded = audit.bounded_tuning_rows()
    historical = (
        bounded
        | audit.register_prior_exclusions()
        | audit.reviewed_substitute_rows()
        | earlier_reviewed_rows()
    )
    overlay = precision_policy.PrecisionPolicy(None)
    control = positive()

    def examine(shard):
        reserved, _ = audit.frame_group(shard, config, final=True)
        groups = sorted(chapters.manifest.expected_frame(config, shard))
        label = {"plan": PLAN, "shard": shard.number, "groups_sha256": chapters.digest(groups)}
        file = directory / "baseline" / f"{shard.number:03d}.json"
        item = chapters.load_json(file)
        if item["identity"] != label or chapters.digest([label, item["data"]]) != item["sha256"]:
            raise ValueError("Unexpected baseline checkpoint")
        prior = item["data"]
        raw, tally = Counter(), defaultdict(Counter)
        live_results = Counter()
        if publisher_check and not prior["raw_documents"].get("hoshizora-work"):
            return tally, prior, item["sha256"], live_results
        with chapters.source.open_shard(shard, read_ahead=0) as source:
            excluded = shard_review_exclusions(config, shard, groups, source, bounded, historical)
            for number in prior["hit_groups"]:
                targets = {}
                for row, record in source.rows(number, columns=("url",)):
                    url = record["url"]
                    if not isinstance(url, str):
                        continue
                    kind = chapters.production_chapter_kind(url)
                    if kind:
                        raw[kind] += 1
                    host = urlsplit(url).hostname if kind else None
                    if host in ("novel18.syosetu.org", "novel18.syosetu.com", "ncode18.syosetu.com"):
                        kind = "adult-platform"
                    if kind not in PRIMARY | SPECIAL | {"adult-platform"}:
                        continue
                    if publisher_check and kind != "hoshizora-work":
                        continue
                    tally[kind]["url_pages"] += 1
                    if number == reserved or row in excluded:
                        tally[kind]["withheld_for_qa"] += 1
                        continue
                    targets[row] = (kind, url)
                if not targets:
                    continue
                observed = set()
                columns = (
                    ("text", "dump", "date", "file_path")
                    if publisher_check and any(kind == "hoshizora-work" for kind, _ in targets.values())
                    else ("text",)
                )
                for row, record in source.rows(number, columns=columns):
                    if row not in targets:
                        continue
                    kind, url = targets[row]
                    observed.add(row)
                    text = record["text"]
                    findings = signals(text, kind)
                    if not privacy_clear(record, config, overlay):
                        tally[kind]["withheld_for_privacy"] += 1
                        if "plausible_work_adult_label" in findings:
                            tally[kind]["privacy_holds_with_plausible_work_label"] += 1
                        continue
                    tally[kind]["eligible_texts"] += 1
                    if publisher_check and kind == "hoshizora-work":
                        import hoshizora_rating_check

                        live_results.update(hoshizora_rating_check.evaluate(url, record))
                    tally[kind].update(findings)
                    if not findings & {
                        "plausible_work_adult_label",
                        "unattached_adult_cue",
                        "shared_or_mixed_adult_notice",
                        "sexual_content_notice",
                        "r15_notice",
                        "potential_adult_narrative",
                    }:
                        tally[kind]["no_adult_or_notice_cue"] += 1
                    if (
                        "plausible_work_adult_label" in findings
                        or kind in SPECIAL | {"adult-platform"}
                        or "potential_adult_narrative" in findings
                    ):
                        tally[kind]["followup_candidates"] += 1
                if observed != targets.keys():
                    raise ValueError("Pinned text projection missing a target")
        if dict(raw) != prior["raw_documents"]:
            raise ValueError("URL replay did not reproduce saved baseline")
        return tally, prior, item["sha256"], live_results

    combined = defaultdict(Counter)
    pages = groups = 0
    verified = []
    publisher = Counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        for tally, prior, stamp, live_results in pool.map(examine, catalog[:20]):
            for kind, count in tally.items():
                combined[kind].update(count)
            groups += prior["groups_scanned"]
            pages += prior["documents"]
            verified.append(stamp)
            publisher.update(live_results)
    report = {
        "revision": chapters.source.REVISION,
        "plan": PLAN,
        "shards": [0, 19],
        "source_groups": groups,
        "source_pages": pages,
        "ordered_checkpoint_sha256": chapters.digest(verified),
        "verified_hoshizora_positive_edition_sha256": control,
        "pages_by_kind": combined,
    }
    if publisher_check:
        if publisher["attempted"] != 5:
            raise ValueError("Publisher follow-up differs from the five previously eligible works")
        report["hoshizora_publisher_check"] = publisher
    print(json.dumps(report, indent=2, sort_keys=True), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument(
        "--publisher-check", action="store_true", help="Reconcile the five eligible Hoshizora work pages"
    )
    args = parser.parse_args()
    study(args.state, args.publisher_check)
