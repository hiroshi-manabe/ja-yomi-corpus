"""Compare two prespecified sentence-level loss scores with two locked verdicts on the Q5 preflight."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np

import blind_selection_review as blind
import fluency_gate
import precision_preflight as preflight
import selection_manifest as manifest


ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT_SHA = '57d0e08a99c2546c984d87723a65a282089dd5c59756cae24a5c1d0a9f5c7504'
RATINGS = {
    'rater-a.json': 'a5199f272bb9f031c98f8ea4695337bd32d1a16aa854dddae100b6b7fd9c37c9',
    'rater-b.json': 'b2571f763ac51e4e8e5ee21ea619f0a55deaa45323f118a2d956df6f49e2f483',
}
SCORES = ('all_center_tokens', 'hiragana_grammar_tokens')
BUDGET = 6
CONTEXT = 28
MAX_POSITIONS = 1024  # transformer.wpe.weight_quantized in the pinned ONNX file


def locked_ratings(directory):
    readers = []
    for name, digest in RATINGS.items():
        value = json.loads((directory / name).read_bytes())
        codes = list(value['codes'])
        data = {'seed': value['seed'], 'codes': codes}
        if (set(value) != set(data) or preflight.fingerprint(data) != digest
                or len(codes) != sum(preflight.PANEL_SIZES.values()) or not set(codes) <= set(blind.CODES)
                or 'p' in codes):
            raise ValueError("Previously sealed public review or blind shuffle differs")
        readers.append(data)
    return readers


def consensus(a, b):
    if a == b:
        return 'both_' + blind.CODES[a]
    return 'disagreement_with_uncertain' if '?' in (a, b) else 'disagreement_other'


def center_scores(parts, hidden, index, model):
    if index in hidden or not 0 <= index < len(parts):
        raise ValueError("The rated center is unavailable")
    encode = model.tokenizer.encode
    prefix = []
    if index > 0 and index - 1 not in hidden:
        prefix = encode(parts[index - 1].text, add_special_tokens=False).ids[-CONTEXT:]
    center = encode(parts[index].text, add_special_tokens=False).ids
    seq = [model.bos, *prefix, *center]
    if not center or len(seq) > MAX_POSITIONS:
        raise ValueError("Cannot score the complete center within the pinned positional limit")
    # Evaluate each center in its own call. Dynamic quantization then does not depend on other panel rows.
    losses, = model.losses_at([seq], [len(prefix)], [len(center)])
    if len(losses) != len(center) or not np.isfinite(losses).all():
        raise ValueError("Unexpected token loss shape or nonfinite result")
    mask = model.grammar[center]
    return (float(losses.mean()), float(losses[mask].mean()) if mask.any() else None), bool(prefix)


def tabulate(arms, classes, scores):
    if (classes is not None and len(arms) != len(classes)) or len(scores) != len(arms):
        raise ValueError("Panel arrays differ in length")
    flags = {}
    result = {}
    for index, name in enumerate(SCORES):
        eligible = [i for i, vals in enumerate(scores) if vals[index] is not None]
        if len(eligible) < BUDGET:
            raise ValueError("Fewer scoreable centers than the prespecified budget")
        flagged = set(sorted(eligible, key=lambda i: (-scores[i][index], i))[:BUDGET])
        flags[name] = flagged
        result[name] = {}
        for arm in sorted(set(arms)):
            indices = [i for i in eligible if arms[i] == arm]
            chosen = [i for i in indices if i in flagged]
            summary = {'scoreable': len(indices), 'flagged': len(chosen)}
            if classes is not None:
                summary['flagged_quality'] = dict(sorted(Counter(classes[i] for i in chosen).items()))
            result[name][arm] = summary
    if classes is None:
        return result, None
    both = flags[SCORES[0]] & flags[SCORES[1]]
    either = flags[SCORES[0]] | flags[SCORES[1]]
    residual = {i for i in range(len(arms)) if arms[i] == 'retained' and classes[i] == 'both_malformed'}
    return result, {'available': len(residual), 'flagged_by_both': len(both & residual),
                    'flagged_by_either': len(either & residual)}


def agreement(arms, ratings):
    categories = list(blind.CODES.values())
    tables = {}
    for arm in sorted(set(arms)):
        cells = Counter((a, b) for group, (a, b) in zip(arms, ratings, strict=True) if group == arm)
        tables[arm] = {'exact_agreements': sum(c for (a, b), c in cells.items() if a == b),
                       'assessed': cells.total(),
                       'reader_a_rows_reader_b_columns': [[cells[a, b] for b in categories] for a in categories]}
    return {'category_order': categories, 'panels': tables}


def assess(state_dir, model_dir, labels_dir=None):
    readers = locked_ratings(labels_dir) if labels_dir else []
    old = (ROOT / 'docs/precision-production-preflight.json').read_bytes()
    if hashlib.sha256(old).hexdigest() != PREFLIGHT_SHA:
        raise ValueError("The enrolled preflight has changed")
    state = preflight.prepare(state_dir / 'candidate-04-polished/candidates',
                              state_dir / 'candidate-05-precision/candidates')
    original = json.loads(old)
    preflight.verify_aggregate(state, original)
    meta, selected, contexts = state
    ids = blind.ordered_positions(selected, preflight.BLIND_SEED)
    verdicts = []
    for reviewer in readers:
        order = blind.ordered_positions(selected, reviewer['seed'])
        verdicts.append({entry: code for entry, code in zip(order, reviewer['codes'], strict=True)})
    classes = [consensus(verdicts[0][e], verdicts[1][e]) for e in ids] if readers else None

    config = fluency_gate.configuration(model_dir)
    model = fluency_gate.LanguageModel(model_dir)
    arms, scores = [], []
    previous_used = 0
    for arm, _, (row, index) in ids:
        parts, hidden = contexts[row]
        values, has_previous = center_scores(parts, hidden, index, model)
        previous_used += has_previous
        arms.append(arm)
        scores.append(values)
    results, residual = tabulate(arms, classes, scores)
    review = {}
    if readers:
        quality_pairs = [(blind.CODES[verdicts[0][e]], blind.CODES[verdicts[1][e]]) for e in ids]
        panels = {arm: dict(sorted(Counter(c for a, c in zip(arms, classes) if a == arm).items()))
                  for arm in sorted(selected)}
        review = {'sealed_verdict_commitments': list(RATINGS.values()), 'reader_agreement': agreement(arms, quality_pairs),
                  'consensus_verdicts': panels, 'retained_consensus_malformed': residual}
    return {
        'preflight_receipt_sha256': PREFLIGHT_SHA, 'source_revision': meta['source_revision'],
        'frame_sha256': meta['frame_sha256'], 'geometry_sha256': meta['geometry_sha256'],
        'original_arm_draw_sha256': {k: p['whole_draw_sha256'] for k, p in original['panels'].items()},
        'ordered_blind_panel_sha256': preflight.fingerprint(ids),
        'model_revision': config['revision'], 'assets_sha256': config['assets_sha256'],
        'runtime': config['runtime'], 'rank_budget_per_score_across_both_arms': BUDGET,
        'method': 'Each original center is tokenized independently with the pinned tokenizer and '
                  'no manual rewriting or special tokens. All emitted center tokens are predicted, '
                  'including any tokenizer-emitted whitespace marker. The second mean uses only '
                  'the model grammar mask (one to five hiragana after stripping a leading token '
                  'whitespace marker). A missing grammar score is unranked. Descending means tie '
                  'by original preflight blind rank. Each sequence is scored alone.',
        'context': {'preceding_visible_fragment_token_limit': CONTEXT, 'total_position_limit': MAX_POSITIONS,
                    'with_preceding_context': previous_used, 'bos_only': len(ids) - previous_used,
                    'centers_truncated': 0},
        'scores': results, **review,
    }


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('state', type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--labels', type=Path, help='Use the two original sealed independent verdict vectors')
    mode.add_argument('--scores-only', action='store_true', help='Repeat model scoring without private annotations')
    cli.add_argument('--model-directory', type=Path, required=True)
    cli.add_argument('--output', type=Path, required=True)
    args = cli.parse_args()
    try:
        result = assess(args.state, args.model_directory, args.labels)
    except Exception as exc:
        raise SystemExit(f"Aggregate preflight comparison failed ({type(exc).__name__})") from None
    manifest._publish(args.output, (json.dumps(result, indent=2, sort_keys=True) + '\n').encode())
