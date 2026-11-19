from types import SimpleNamespace
import unittest

import numpy as np

import preflight_sentence_fluency as study


class SentenceFluencyTest(unittest.TestCase):
    def test_scores_all_original_center_tokens_and_only_adjacent_visible_context(self):
        encoded = []
        calls = []
        tokens = {'左': list(range(33)), '取扱Ａ': [50, 51, 52, 53]}
        def encode(text, *, add_special_tokens):
            self.assertFalse(add_special_tokens)
            encoded.append(text)
            return SimpleNamespace(ids=tokens[text])
        def losses_at(sequences, starts, widths):
            calls.append((sequences, starts, widths))
            return [np.array([1, 2, 5, 8])]
        grammar = np.zeros(64, dtype=bool)
        grammar[[50, 52]] = True
        model = SimpleNamespace(bos=60, tokenizer=SimpleNamespace(encode=encode),
                                grammar=grammar, losses_at=losses_at)
        parts = [SimpleNamespace(text=s) for s in ('never read', '左', '取扱Ａ')]
        self.assertEqual(study.center_scores(parts, set(), 2, model), ((4, 3), True))
        self.assertEqual(encoded, ['左', '取扱Ａ'])
        self.assertEqual(calls[-1], ([[60] + list(range(5, 33)) + tokens['取扱Ａ']], [28], [4]))
        grammar[:] = False
        encoded.clear()
        self.assertEqual(study.center_scores(parts, {1}, 2, model), ((4, None), False))
        self.assertEqual(calls[-1], ([[60, 50, 51, 52, 53]], [0], [4]))
        self.assertEqual(encoded, ['取扱Ａ'])
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            study.center_scores(parts, {2}, 2, model)

    def test_six_global_flags_tie_by_blind_rank_and_do_not_fill_in_unscoreable_rows(self):
        arms = ['retained', 'precision_omitted'] * 5
        labels = ['both_malformed', 'both_usable', 'both_usable', 'disagreement_with_uncertain',
                  'both_usable', 'both_usable', 'both_malformed', 'both_usable',
                  'both_usable', 'both_usable']
        measurements = [(1, None), (1, 1), (1, 1), (1, 1), (1, 1), (1, 1),
                        (1, 1), (1, 1), (1, 1), (1, 1)]
        results, residual = study.tabulate(arms, labels, measurements)
        self.assertEqual(results[study.SCORES[0]]['retained']['flagged_quality'],
                         {'both_malformed': 1, 'both_usable': 2})
        self.assertEqual(results[study.SCORES[1]]['retained']['scoreable'], 4)
        self.assertEqual(results[study.SCORES[1]]['precision_omitted']['flagged_quality'],
                         {'both_usable': 2, 'disagreement_with_uncertain': 1})
        self.assertEqual(residual, {'available': 2, 'flagged_by_both': 0, 'flagged_by_either': 2})
        self.assertEqual(study.consensus('?', 'u'), 'disagreement_with_uncertain')
        self.assertEqual(study.consensus('b', 'i'), 'disagreement_other')
        self.assertEqual(study.consensus('?', '?'), 'both_uncertain')
        unlabelled, no_residual = study.tabulate(arms, None, measurements)
        self.assertIsNone(no_residual)
        for score, panel in unlabelled.items():
            for arm, stats in panel.items():
                self.assertEqual(stats, {k: results[score][arm][k] for k in ('scoreable', 'flagged')})

    def test_reader_matrix_preserves_direction_and_zero_cells(self):
        table = study.agreement(['a', 'a', 'a', 'b'], [('usable', 'usable'), ('uncertain', 'usable'),
                                                      ('uncertain', 'usable'), ('usable', 'uncertain')])
        names = table['category_order']
        usable, unsure = names.index('usable'), names.index('uncertain')
        first = table['panels']['a']
        self.assertEqual((first['assessed'], first['exact_agreements']), (3, 1))
        rows = first['reader_a_rows_reader_b_columns']
        self.assertEqual((rows[unsure][usable], rows[usable][unsure]), (2, 0))
        self.assertEqual(table['panels']['b']['reader_a_rows_reader_b_columns'][usable][unsure], 1)


if __name__ == '__main__':
    unittest.main()
