"""Render verified Japanese sample records for local reading."""

from collections import Counter
import html
from pathlib import Path
import re

from selection_manifest import _publish


STAGES = {
    "retained": "Retained",
    "passage_quality": "Dropped by the passage rules",
    "downstream_quality": "Dropped by later quality checks",
    "capacity": "Left out by a sampling limit",
}
VERDICTS = {
    "usable": "Usable",
    "spam": "Spam",
    "boundary": "Broken sentence boundary",
    "interface": "Page interface",
    "non_sentence": "Sentence fragment or non-sentence",
    "malformed": "Malformed wording",
    "encoding": "Encoding damage",
    "uncertain": "Uncertain",
}


def literal(text):
    """Keep web text from becoming links, markup or headings in the sample."""
    return re.sub(r"([\\`*_{}\[\]()#!|~])", r"\\\1", html.escape(" ".join(text.splitlines()), quote=False))


def write_markdown(sample, output_path):
    examples = sample["examples"]
    counts = Counter(e["stage"] for e in examples)
    if set(counts) - STAGES.keys():
        raise ValueError("Unexpected filter decision in the sample")
    lines = [
        "# Japanese sentence-filter sample",
        "",
        "Each example shows the original Japanese sentence with its available neighbors. "
        "An AI reviewer assessed the sentence in context before seeing the filter’s decision. "
        "The number drawn from each group was set in advance. Start with the retained sentences "
        "judged usable. The next section shows where the filter and the review disagreed.",
        "",
        "| Filter decision | Examples | Judged usable |",
        "| --- | ---: | ---: |",
    ]
    for stage, label in STAGES.items():
        usable = sum(e["stage"] == stage and e["quality"] == "usable" for e in examples)
        lines.append(f"| {label} | {counts[stage]} | {usable} |")
    groups = [
        ("Retained and judged usable", [e for e in examples if e["stage"] == "retained" and e["quality"] == "usable"]),
        ("Retained with a defect or an uncertain verdict", [e for e in examples if e["stage"] == "retained" and e["quality"] != "usable"]),
    ]
    groups.extend((label, [e for e in examples if e["stage"] == stage]) for stage, label in STAGES.items() if stage != "retained")
    for label, items in groups:
        if not items:
            continue
        lines.extend(["", f"## {label} ({len(items)})", ""])
        for item in items:
            quality = VERDICTS[item["quality"]]
            host = literal(item["source_host"])
            lines.extend([f"### {literal(str(item['example_id']))} · {host}", ""])
            for key, name in (("previous", "Before"), ("text", "Sentence"), ("next", "After")):
                content = literal(item[key]) or "—"
                lines.append(f"- **{name}**　{content}")
            lines.extend(["", f"Reviewer’s judgment　**{quality}**", ""])
    _publish(Path(output_path), ("\n".join(lines).rstrip() + "\n").encode("utf-8"))
