"""Deterministic local reading stages shared by annotation and offline analysis."""
import re

from bccwj_full_b import EXCEPTIONS, numeric_form_key
from bccwj_ruby import COMPATIBILITY_SYMBOL_READINGS, katakana
from yomi_lexicon import corrected_reading
from yomi_local_defaults import alphabet_fallback, local_defaults
from yomi_numeric_readings import NATIVE_COUNTS
from yomi_reading_classifier import classifier_defaults
from yomi_reading_pilot import (READING_KANA, at_kana_reading, kilogram_reading, prepared_alphabet_readings,
                                reading_target, reading_view)
from yomi_reading_review import finalize_numeric_units
from yomi_reading_rules import tuned_defaults
from yomi_segmentation import (ARABIC_NUMERAL, FIXED_EXPRESSION_READINGS, contextual_reading_defaults,
                               dated_weekday_symbols, few_days_readings, has_english_ordinal_suffix,
                               range_day_readings, weekend_day_readings)


def prepared_readings(source_row, lookup=lambda _: (), *, spell_unknown=True, tuned=True, trace=None, dictionary=None):
    """Read the prepared units, optionally reporting changes as sparse before/after maps."""
    def change(rule, span, before, after):
        if before != after:
            trace(rule, {span: before} if before is not None else {}, {span: after} if after is not None else {})

    raw = {}
    for (start, end, surface), meta in zip(source_row.get("sudachi_b", ()), source_row.get("sudachi_meta", ())):
        reading = meta.get("prepared_reading", meta["reading"])
        kana = katakana(reading)
        corrected = corrected_reading(surface, kana)
        raw[start] = end, corrected
        if trace is not None:
            span = start, end
            change("sudachi_baseline_metadata", span, meta["reading"], reading)
            change("katakana", span, reading, kana)
            change("corrected_reading", span, kana, corrected)
    numeric_suffixes = {}
    for start, end, surface in source_row.get("sudachi_b", ()):
        if start not in raw:
            continue
        if (numeral := ARABIC_NUMERAL.match(surface)) and numeral.end() < len(surface):
            numeric_suffixes[start + numeral.end(), end] = raw[start][1]
        if surface.endswith("日間") and (surface == "日間" or ARABIC_NUMERAL.match(surface)):
            numeric_suffixes[end - 1, end] = raw[start][1]
    units = source_row["units"]
    text = "".join(surface for _, _, surface in units)
    prepared_defaults = {}
    if trace is not None:
        sources = {}

    def add_defaults(provider, *args):
        updates = provider(*args)
        prepared_defaults.update(updates)
        if trace is not None:
            sources.update(dict.fromkeys(updates, provider.__name__))

    add_defaults(local_defaults, text, units)
    add_defaults(prepared_alphabet_readings, text, dictionary)
    add_defaults(contextual_reading_defaults, text, units)
    add_defaults(weekend_day_readings, text)
    add_defaults(dated_weekday_symbols, text)
    add_defaults(range_day_readings, text, units)
    add_defaults(few_days_readings, units)

    def projected_reading(start, end):
        cursor, readings = start, []
        while cursor < end and cursor in raw:
            stop, reading = raw[cursor]
            if not cursor < stop <= end or not READING_KANA.fullmatch(reading):
                break
            readings.append(reading)
            cursor = stop
        joined = "".join(readings) if cursor == end else None
        if trace is not None:
            if start in raw and raw[start][0] == end:
                change("READING_KANA", (start, end), raw[start][1], joined)
            elif joined:
                change("join_sudachi_readings", (start, end), None, joined)
        return joined

    result = {}
    for start, end, surface in units:
        span = start, end
        if reading := COMPATIBILITY_SYMBOL_READINGS.get(surface):
            rule = "COMPATIBILITY_SYMBOL_READINGS"
        elif reading := at_kana_reading(surface):
            rule = "at_kana_reading"
        elif reading := kilogram_reading(surface):
            rule = "kilogram_reading"
        elif surface in FIXED_EXPRESSION_READINGS:
            reading = FIXED_EXPRESSION_READINGS[surface]
            rule = "FIXED_EXPRESSION_READINGS"
        else:
            reading = prepared_defaults.get(span)
            if trace is not None:
                rule = sources.get(span)
        if reading:
            result[span] = reading
            if trace is not None:
                change(rule, span, projected_reading(start, end), reading)
            continue
        if surface in {"一昨日", "一昨年"} and (start not in raw or raw[start][0] != end):
            # The individual fragments do not establish a reading of the merged word.
            if trace is not None:
                change("ambiguous_date", span, projected_reading(start, end), None)
            continue
        # Joining fragments such as 2 and 1st does not make their raw readings a reading of 21st.
        if (start not in raw or raw[start][0] != end) and (numeral := ARABIC_NUMERAL.match(surface)):
            if numeral.end() + 2 == len(surface) and has_english_ordinal_suffix(surface, 0, numeral.end()):
                if len(candidates := lookup(surface)) == 1:
                    result[span] = candidates[0]
                if trace is not None:
                    change("english_ordinal_lookup", span, projected_reading(start, end), result.get(span))
                continue
        projected = projected_reading(start, end)
        if projected is not None:
            result[span] = projected
        exception = EXCEPTIONS.get(numeric_form_key(surface))
        allowed = exception or NATIVE_COUNTS.get(surface)
        if allowed and result.get(span) not in allowed:
            if len(allowed) == 1:
                result[span] = allowed[0]
            else:
                result.pop(span, None)
            if trace is not None:
                change("EXCEPTIONS" if exception else "NATIVE_COUNTS", span, projected, result.get(span))
        elif span in numeric_suffixes:
            candidates = lookup(surface)
            compatible = [kana for kana in candidates if numeric_suffixes[span].endswith(kana)]
            if len(compatible) == 1:
                result[span] = compatible[0]
            elif len(candidates) == 1:
                result[span] = candidates[0]
            if trace is not None:
                change("numeric_suffix_lookup", span, projected, result.get(span))
    if tuned:
        # Splitting a larger raw token can leave no whole-token baseline.
        # Recover unambiguous entries, except deliberately ambiguous dates.
        for a, b, word in units:
            if ((a, b) not in result and word not in {"一昨日", "一昨年"}
                    and re.fullmatch("[一-龥々ぁ-ん]+", word) and not word.isnumeric()
                    and reading_target(word) and len(candidates := lookup(word)) == 1):
                result[a, b] = candidates[0]
                if trace is not None:
                    change("unambiguous_dictionary_lookup", (a, b), None, candidates[0])
        result.update(tuned_defaults(units, result, trace=trace))
        predictions = classifier_defaults(text, units, result)
        if trace is not None and predictions:
            trace("reading-classifier.json", {span: result[span] for span in predictions}, predictions)
        result.update(predictions)
    # An estimated spelling is not evidence against a known dictionary reading.
    if spell_unknown:
        for a, b, word in units:
            if (a, b) not in result and (fallback := alphabet_fallback(word)):
                result[a, b] = fallback
                if trace is not None:
                    change("alphabet_fallback", (a, b), None, fallback)
    return result


def local_reading_row(text, prepared, readings, *, dictionary=None, trace=None):
    """Run the final numeric rules independently, using only the local readings."""
    # Saved Sudachi baselines don't include the full annotation metadata.
    source = {"kaomoji_spans": (), "kanji_digit_runs": (), **prepared, "text": text}
    _, units = reading_view(source, source["units"], dictionary=dictionary)
    for unit in units:
        if "number" in unit:
            unit["reading"] = (unit.get("fixed_reading") or unit["reading"]
                               or readings.get(tuple(unit["span"])))
        if trace is not None:
            span = tuple(unit["span"])
            if readings.get(span) != unit["reading"]:
                rule = "range_day_readings" if "fixed_reading" in unit else unit["method"]
                trace.readings(rule, {span: readings.get(span)}, {span: unit["reading"]})
    row = dict(text=text, number=0, units=units)
    replacements = finalize_numeric_units(row, trace=trace.numeric if trace is not None else None)
    return row, replacements
