"""Review retained and rejected occurrences in one mixed, paged, in-memory session."""
import random

SEED = 20261119741
CODES = {
    "u": "usable", "s": "spam", "b": "boundary", "i": "interface",
    "n": "non_sentence", "m": "malformed", "e": "encoding", "?": "uncertain", "p": "privacy",
}


def ordered_positions(chosen, seed=SEED):
    positions = [(pool, rank, position) for pool, rows in sorted(chosen.items())
                 for rank, position in enumerate(rows)]
    random.Random(seed).shuffle(positions)
    return positions


def rate(state, show, *, read=input, write=print, page_size=8, seed=SEED, codes=CODES):
    """Return the original panel order with every verdict, or None if the review is cancelled."""
    meta, chosen, contexts = state
    if page_size < 1:
        raise ValueError("A page must show at least one sentence")
    order = ordered_positions(chosen, seed)
    hidden_groups = (meta, {"review": [position for _, _, position in order]}, contexts)
    labels = {pool: [None] * len(rows) for pool, rows in chosen.items()}
    write("Enter one verdict per sentence. " + "  ".join(f"{code}={meaning}" for code, meaning in codes.items()))
    write("Type again to redisplay, back to revise the previous page, or quit to leave without saving.")
    start = 0
    while start < len(order):
        stop = min(start + page_size, len(order))
        show(hidden_groups, "review", start, stop)
        try:
            reply = read(f"Verdicts for {start + 1}–{stop} of {len(order)} > ").strip().lower()
        except EOFError:
            return None
        if reply == "quit":
            return None
        if reply == "back":
            start = max(0, start - page_size)
            continue
        if reply == "again":
            continue
        answers = reply.split()
        if len(answers) != stop - start or any(code not in codes for code in answers):
            write("Use the listed codes, one per sentence, separated by spaces.")
            continue
        current = order[start:stop]
        if any(index in contexts[row][1] and codes[code] != "privacy"
               for (_, _, (row, index)), code in zip(current, answers)):
            write("A withheld center requires the privacy verdict.")
            continue
        for (pool, rank, _), code in zip(current, answers):
            labels[pool][rank] = codes[code]
        start = stop
    return labels
