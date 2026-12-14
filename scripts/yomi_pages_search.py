"""Build the completed-document search layers from public Pages annotations."""

from collections import defaultdict
from hashlib import sha256
import argparse
import json
from pathlib import Path

from yomi_api_cache import json_bytes
from yomi_batch_requests import save

SEARCH_DIRECTORY = "search-data"
DOCUMENTS_PER_SHARD = 256


def prune_search_shards(bundle, shards):
    current = {path for layer in shards.values() for path in layer}
    for path in (bundle / SEARCH_DIRECTORY).glob("*.json"):
        if path.relative_to(bundle).as_posix() not in current:
            path.unlink()


def build_search_index(bundle, index):
    groups = defaultdict(list)
    for entry in sorted(index["documents"], key=lambda entry: entry["number"]):
        if entry.get("state") == "completed" and not entry.get("skipped"):
            groups[entry["number"] // DOCUMENTS_PER_SHARD].append(entry["number"])

    directory = bundle / SEARCH_DIRECTORY
    directory.mkdir(exist_ok=True)
    shards = {"text": [], "tokens": []}
    for group, numbers in groups.items():
        text, tokens = [], []
        for number in numbers:
            document = json.loads((bundle / "documents" / f"{number}.json").read_bytes())
            rows = [row for row in document["sentences"] if row["status"] != "excluded"]
            text.append([number, [[row["number"], row["text"]] for row in rows if "text" in row]])
            tokens.append([number, [[row["number"], [[unit["surface"], unit.get("reading")]
                                                    for unit in row.get("units", ())]]
                                    for row in rows if row.get("units")]])
        for layer, rows in (("text", text), ("tokens", tokens)):
            body = json_bytes(rows)
            digest = sha256(body).hexdigest()[:20]
            path = directory / f"{layer}-{group}-{digest}.json"
            if not path.exists():
                save(path, body)
            shards[layer].append(path.relative_to(bundle).as_posix())
    index["search_shards"] = shards
    prune_search_shards(bundle, shards)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="Pages directory containing index.json and documents")
    bundle = parser.parse_args().bundle
    index_path = bundle / "index.json"
    index = json.loads(index_path.read_bytes())
    build_search_index(bundle, index)
    save(index_path, json_bytes(index))
