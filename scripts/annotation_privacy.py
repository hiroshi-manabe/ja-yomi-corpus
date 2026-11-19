"""Apply private-person disclosure judgments during reading annotation."""

import hashlib
import json
import sys


MODEL_INSTRUCTION = """判定する対象は、読みを付けて収録する候補文です。前後の文は人物や指示語を確認するために使ってください。
著名でない個人を特定でき、その人に対する具体的な容疑、犯罪歴、病歴などの機微情報を候補文が明かしている場合は exclude とします。
事件や病気についての一般的な解説、制度や言葉の説明は keep とします。
人を特定できるか、公的人物か、誰の情報か、または機微情報に当たるかが不確かな場合は review とします。
回答は keep、exclude、review のいずれか一つだけにしてください。"""


def apply_judgment(record):
    """Consume one selected occurrence and its current annotation-time judgments."""
    candidate = record["candidate"]
    identity = candidate["id"]
    text = candidate["text"]
    start, end = candidate["start"], candidate["end"]
    if (not isinstance(identity, str) or not identity or not isinstance(text, str)
            or type(start) is not int or type(end) is not int or start < 0
            or end <= start or end - start != len(text)):
        raise ValueError("Invalid candidate identity or source span")
    model, human = record.get("model_judgment"), record.get("human_judgment")
    if model not in (None, "keep", "review", "exclude") or human not in (None, "keep", "exclude"):
        raise ValueError("Unexpected disclosure judgment")

    # A document ID may itself contain a name or URL. Keep only an opaque
    # occurrence key when an exclusion or a pending decision is recorded.
    key_material = json.dumps(["annotation-privacy-v1", identity, start, end, text],
                              ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    key = hashlib.sha256(key_material).hexdigest()
    verdict = human if human is not None else model
    status = {None: "awaiting_assessment", "review": "needs_human_review",
              "exclude": "excluded", "keep": "ready_for_reading"}[verdict]
    result = {"candidate_key": key, "status": status}
    if verdict == "keep":
        result["candidate"] = {"id": identity, "start": start, "end": end, "text": text}
    return result


def main():
    if sys.argv[1:] == ["--instruction"]:
        print(MODEL_INSTRUCTION)
        return
    if sys.argv[1:]:
        raise SystemExit("Pass JSONL on stdin, or use --instruction for the annotation prompt.")
    for number, line in enumerate(sys.stdin, 1):
        if not line.strip():
            continue
        try:
            result = apply_judgment(json.loads(line))
        except (ValueError, TypeError, KeyError, AttributeError):
            raise SystemExit(f"Invalid annotation record on line {number}") from None
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
