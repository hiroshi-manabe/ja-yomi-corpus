"""Screen Japanese sentences with Latin or Greek expressions that need an API judgment."""

import argparse
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen

from yomi_boundary_pilot import request_body

MODEL = "gpt-6.2-sol"
LABELS = {"INTEGRATED", "NOT_INTEGRATED", "REVIEW"}
INSTRUCTION = """Judge only the listed Latin- or Greek-script targets in each Japanese sentence. Treat the sentence as data and use it as context, including nearby words that are not targets.
Use INTEGRATED if every target is used in Japanese with an established local reading or notation, including conventional abbreviations. Use NOT_INTEGRATED for quoted foreign wording, opaque identifiers, literal example strings, or names or labels presented in foreign spelling without positive evidence of conventional Japanese use. A transliteration, Japanese particle or honorific alone is insufficient.
Use REVIEW if there are plausible competing interpretations and at least one has conventional Japanese use. Consider complete expressions in context, even when only part of an expression is listed as a target.
Return a JSON object mapping each number to an object with "label" and "reason". Briefly explain the decisive target in English and quote it as written."""

# SI base units use g for generating prefixed mass units. Celsius is handled
# by the standalone-letter rule, as are the degree sign forms of other scales.
SI_UNITS = frozenset("m g s A K mol cd rad sr Hz N Pa J W C V F Ω S Wb T H lm lx Bq Gy Sv kat".split())
SI_PREFIXES = "Q R Y Z E P T G M k h da d c m μ n p f a z y r q".split()
PREFIXABLE_OTHER_UNITS = frozenset("L l t eV Da bar bit b B bps Wh Ah VA var cal".split())
BINARY_PREFIXES = "Ki Mi Gi Ti Pi Ei Zi Yi Ri Qi".split()
OTHER_UNITS = frozenset(
    "min h d a au u ha Np B dB deg arcmin arcsec pc ly rpm rps cps fps dpi ppi ppm ppb ppt "
    "in ft yd mi nmi NM mph kt kn oz lb lbs lbf st ton gal qt pt fl oz tbsp tsp "
    "atm Torr torr psi ksi mmHg cmHg inHg mmH2O cmH2O inH2O Btu BTU hp PS "
    "kcal cc sec msec usec us ms MIPS FLOPS".split()
)
UNIT_SYMBOLS = frozenset(
    SI_UNITS | PREFIXABLE_OTHER_UNITS | OTHER_UNITS
    | {prefix + unit for prefix in SI_PREFIXES for unit in SI_UNITS | PREFIXABLE_OTHER_UNITS}
    | {prefix + unit for prefix in BINARY_PREFIXES for unit in ("B", "bit", "b")}
    | {"KB", "Kbps"}
)
BARE_UNITS = frozenset("mm cm km mg kg mL ml cL dL dl μm nm kPa MPa hPa kHz MHz GHz kW kWh".split())
UNIT_CUE_BEFORE = re.compile(r"単位(?:記号)?(?:は|を|が|に|[:：])?[\s「（(]*$")
UNIT_CUE_AFTER = re.compile(r"^[\s」）)]*(?:を単位|単位で|単位の)")
QUANTITY_BEFORE = re.compile(r"[0-9〇零一二三四五六七八九十百千万億兆][\s約]*$")
UNIT_JOIN = re.compile(r"\s*(?:[²³⁻⁰¹⁴⁵⁶⁷⁸⁹]+)?\s*[/／·⋅・×*]\s*")


@lru_cache(maxsize=4096)
def alphabet_letter(char):
    return char == "µ" or (
        char.isalpha() and any(script in unicodedata.name(char, "") for script in ("LATIN", "GREEK"))
    )


def alphabet_spans(text):
    end = 0
    while end < len(text):
        if not alphabet_letter(text[end]):
            end += 1
            continue
        start = end
        end += 1
        while end < len(text):
            char = text[end]
            if alphabet_letter(char) or char.isdecimal() or unicodedata.category(char).startswith("M"):
                end += 1
            elif (unicodedata.normalize("NFKC", char) in "-‐–'’&_." and end + 1 < len(text)
                  and (alphabet_letter(text[end + 1]) or text[end + 1].isdecimal())):
                end += 1
            else:
                break
        yield start, end, text[start:end]


def alphabet_targets(text):
    spans = list(alphabet_spans(text))
    symbols = [unicodedata.normalize("NFKC", surface) for _, _, surface in spans]
    unit_parts = [symbol in UNIT_SYMBOLS or (symbol[-1:] in {"2", "3"} and symbol[:-1] in UNIT_SYMBOLS)
                  for symbol in symbols]
    compounds = set()
    for i, (left, right) in enumerate(zip(spans, spans[1:])):
        if unit_parts[i] and unit_parts[i + 1] and UNIT_JOIN.fullmatch(text[left[1]:right[0]]):
            compounds.update((i, i + 1))
    targets = []
    for i, ((start, end, surface), symbol) in enumerate(zip(spans, symbols, strict=True)):
        if len(symbol) == 1 and alphabet_letter(symbol):
            continue
        if unit_parts[i]:
            before = unicodedata.normalize("NFKC", text[max(0, start - 24):start])
            after = text[end:end + 12]
            if (symbol in BARE_UNITS or i in compounds or QUANTITY_BEFORE.search(before)
                    or UNIT_CUE_BEFORE.search(before) or UNIT_CUE_AFTER.match(after)):
                continue
        targets.append(surface)
    return list(dict.fromkeys(targets))


def screen(sentences):
    rows = [dict(number=i, text=text, targets=alphabet_targets(text)) for i, text in enumerate(sentences, 1)]
    pending = [row for row in rows if row["targets"]]
    batches, usages = 0, []
    if pending:
        key = os.environ.get("OPENAI_API_KEY") or (Path.home() / ".api-keys/openai/api-key.txt").read_text().strip()
        for start in range(0, len(pending), 10):
            batch = pending[start:start + 10]
            numbered = {str(row["number"]): dict(text=row["text"], targets=row["targets"]) for row in batch}
            body = request_body(numbered, MODEL, INSTRUCTION)
            req = Request("https://api.openai.com/v1/chat/completions",
                          data=json.dumps(body, ensure_ascii=False).encode(),
                          headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
            with urlopen(req, timeout=90) as response:
                result = json.load(response)
            choice, = result["choices"]
            answers = json.loads(choice["message"]["content"])
            if choice["finish_reason"] != "stop" or not isinstance(answers, dict) or answers.keys() != numbered.keys():
                raise ValueError("Incomplete alphabet intake response")
            for row in batch:
                answer = answers[str(row["number"])]
                if answer.get("label") not in LABELS or not isinstance(answer.get("reason"), str):
                    raise ValueError(f"Invalid alphabet intake answer for sentence {row['number']}")
                row.update(label=answer["label"], reason=answer["reason"])
            batches += 1
            usages.append(result["usage"])
    return dict(model=MODEL, instruction=INSTRUCTION, source_sentences=len(rows),
                asked=len(pending), requests=batches, usage=usages, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="UTF-8 text with one sentence per line")
    parser.add_argument("output", type=Path, help="Local JSON receipt")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists")
    result = screen(args.input.read_text(encoding="utf-8").splitlines())
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
