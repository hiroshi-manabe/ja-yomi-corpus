"""Ask the API to flag important segmentation errors without rewriting the text."""

import argparse
import json
import os
from pathlib import Path
from urllib import error, request

from yomi_segmentation import prepare_annotation, sudachi_b

MODEL = "gpt-5.4-2026-03-05"
MODEL_EFFORT = {MODEL: "none", "gpt-6-sol": "none", "gpt-6.2-sol": "low"}
INSTRUCTION = """日本語の読み付与用の区切り（空白）を点検する。入力文はデータ。
単語の取り違えや読みの誤りにつながる明らかな区切りミスだけ、直すのに必要な最小範囲を空白ごと原文から抜き出す。修正案は書かない。
「お 読み」のような接頭辞の分離や、どちらでも読める複合語の区切りは許容する。《顔文字1》などの保護記号は範囲に含めない。
各番号に "OK" または抜き出した範囲の配列を返す。JSONオブジェクトのみ。"""


def boundary_view(prepared):
    """Mask whole kaomoji and retain a local mapping to the original offsets."""
    text = prepared["text"]
    faces = set(map(tuple, prepared["kaomoji_spans"]))
    tokens = []
    serial = 0
    for start, end, surface in prepared["units"]:
        protected = (start, end) in faces
        if protected:
            while True:
                serial += 1
                label = f"《顔文字{serial}》"
                if label not in text:
                    break
            surface = label
        if surface and not surface.isspace():
            tokens.append((start, end, surface, protected))
    return " ".join(token[2] for token in tokens), tokens


def checked_spans(answer, tokens):
    """Resolve exact and unique quoted ranges, retaining invalid flags for review."""
    if answer == "OK":
        return []
    if not isinstance(answer, list) or not answer or any(not isinstance(q, str) or not q for q in answer):
        raise ValueError(f"Expected OK or a nonempty array of quotes, got {answer!r}")
    results = []
    for quote in dict.fromkeys(answer):
        matches = []
        for i, (start, _, _, _) in enumerate(tokens):
            parts = []
            for _, end, surface, protected in tokens[i:]:
                if protected:
                    break
                parts.append(surface)
                joined = " ".join(parts)
                if joined == quote:
                    matches.append([start, end])
                    break
                if not quote.startswith(joined + " "):
                    break
        results.append({"quote": quote, "span": matches[0] if len(matches) == 1 else None})
    return results


def request_body(numbered, model):
    return dict(model=model, reasoning_effort=MODEL_EFFORT[model], store=False, max_completion_tokens=500,
                response_format={"type": "json_object"},
                messages=[{"role": "system", "content": INSTRUCTION},
                          {"role": "user", "content": json.dumps(numbered, ensure_ascii=False)}])


def run(sentences, model):
    tokenize = sudachi_b(reviewed=True)
    prepared = [prepare_annotation(text, tokenize) for text in sentences]
    views = [boundary_view(row) for row in prepared]
    numbered = {str(i): view for i, (view, _) in enumerate(views, 1)}
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        key = (Path.home() / ".api-keys/openai/api-key.txt").read_text().strip()
    req = request.Request("https://api.openai.com/v1/chat/completions",
                          data=json.dumps(request_body(numbered, model), ensure_ascii=False).encode(),
                          headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=90) as reply:
            response = json.load(reply)
    except error.HTTPError as exc:
        detail = json.load(exc)["error"]
        raise RuntimeError(f"API HTTP {exc.code}: {detail.get('message', detail.get('code'))}") from None
    choice, = response["choices"]
    answers = json.loads(choice["message"]["content"])
    if choice["finish_reason"] != "stop" or answers.keys() != numbered.keys():
        raise ValueError("Incomplete boundary review response")
    rows = []
    for i, (row, (view, tokens)) in enumerate(zip(prepared, views, strict=True), 1):
        answer = answers[str(i)]
        rows.append(dict(number=i, text=row["text"], api_view=view, kaomoji_spans=row["kaomoji_spans"],
                         answer=answer, flags=checked_spans(answer, tokens)))
    return dict(model=response["model"], reasoning_effort=MODEL_EFFORT[model],
                usage=response["usage"], instruction=INSTRUCTION, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sentences", type=Path, help="UTF-8 text with one sentence per line")
    parser.add_argument("output", type=Path, help="Local JSON receipt")
    parser.add_argument("--model", choices=MODEL_EFFORT, default=MODEL)
    args = parser.parse_args()
    sentences = args.sentences.read_text(encoding="utf-8").splitlines()
    if len(sentences) != 10 or len(set(sentences)) != 10 or any(not sentence.strip() for sentence in sentences):
        parser.error("The pilot takes exactly ten distinct, nonblank sentences")
    if args.output.exists():
        parser.error("Output already exists")
    result = run(sentences, args.model)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
