"""Evaluate the original guarded rules with document-scoped reuse of identical evidence."""

from contextvars import ContextVar
from types import FunctionType, SimpleNamespace

import body_coherence
import body_length
import body_recovery
import body_selection
import keyword_risk
import passage_methods
import privacy_context
import privacy_screen


def _with_bindings(function, **bindings):
    """Use the original code and constants with explicitly supplied dependency functions."""
    clone = FunctionType(function.__code__, function.__globals__ | bindings,
                         function.__name__, function.__defaults__, function.__closure__)
    clone.__kwdefaults__ = function.__kwdefaults__
    return clone


def _with_evaluator(module, evaluator):
    return SimpleNamespace(**(vars(module) | {'evaluate_document': evaluator}))


def make_evaluator():
    state = ContextVar('guarded_document_evidence')

    def records(text):
        return state.get()['records']

    def fragments(text):
        return state.get()['parts']

    def private_spans(text):
        cache = state.get()
        if 'ranges' not in cache:
            cache['ranges'] = privacy_screen.private_spans(text)
        return cache['ranges']

    screen = _with_bindings(privacy_context.withheld_fragment_indices, private_spans=private_spans)

    def hidden(text, parts):
        cache = state.get()
        if 'hidden' not in cache:
            cache['hidden'] = screen(text, parts)
        # Recovery adds its own local barriers to the result.
        return cache['hidden'].copy()

    def assess(texts):
        key = tuple(texts)
        cache = state.get()['risks']
        if key not in cache:
            cache[key] = keyword_risk.assess(key)
        return cache[key]

    risks = SimpleNamespace(assess=assess)
    base = _with_bindings(body_selection.evaluate_document, _source_records=records,
                          private_spans=private_spans, keyword_risk=risks)
    coherent = _with_bindings(body_coherence.evaluate_document, source_fragments=fragments,
                              withheld_fragment_indices=hidden, keyword_risk=risks,
                              base=_with_evaluator(body_selection, base))
    recovered = _with_bindings(body_recovery.evaluate_document, withheld_fragment_indices=hidden,
                               keyword_risk=risks, coherent=_with_evaluator(body_coherence, coherent))
    original = _with_bindings(body_length.evaluate_document, source_fragments=fragments,
                              body_recovery=_with_evaluator(body_recovery, recovered))

    def evaluate(text, *, is_template=None, withheld_spans=frozenset()):
        raw = tuple(passage_methods._source_records(text))
        token = state.set({'records': raw, 'parts': tuple(p for p, _, _, _ in raw), 'risks': {}})
        try:
            return original(text, is_template=is_template, withheld_spans=withheld_spans)
        finally:
            state.reset(token)
    return evaluate
