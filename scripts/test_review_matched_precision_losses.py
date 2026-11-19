import random
import unittest
from collections import Counter
from unittest.mock import Mock, patch

import review_matched_precision_losses as review
import selection_manifest as manifest
from passage_methods import Fragment


def item(row, arm='loss'):
    entry=manifest.Entry.from_text(row,0,2,'関数。')
    return review.Case(arm,entry,('technical',),((), '関数', ()),str(row//2))


class MatchedLossContextTest(unittest.TestCase):
    def test_loss_requires_absence_of_every_q5_occurrence_on_the_page(self):
        a,b,c,d=(item(i).entry for i in range(4))
        different=manifest.Entry.from_text(a.row,2,3,'関数。')
        self.assertEqual(dict(review.eligible_loss_rows([a,different,b,c,d],[different],{b.row},{c.row})),
                         {d.row:[d]})
        with self.assertRaises(ValueError):
            review.eligible_loss_rows([a],[different],set(),set())

    def test_draw_is_uniform_over_occurrences_and_orders_only_permute_same_panel(self):
        pool={'loss':[item(i) for i in reversed(range(40))],
              'control':[item(i,'control') for i in range(100,120)]}
        counts={k:Counter() for k in pool}
        selected, orders, result=review.draw(pool,counts)
        expected=random.Random(20261120041).sample(list(range(40)),24)
        self.assertEqual([x.entry.row for x in selected[:24]],expected)
        self.assertEqual(result['arms']['control']['drawn'],12)
        self.assertNotEqual(orders[0],orders[1])
        self.assertEqual(set(orders[0]),set(orders[1]))
        ratings=review.results(selected,orders,[['u']*36,['b' if selected[i].arm=='loss' else 'u' for i in orders[1]]])
        self.assertEqual(ratings['loss']['one_usable'],24)
        self.assertEqual(ratings['control']['two_usable'],12)
        self.assertNotIn('entry',str(result))

    def test_whole_page_and_presentation_guards_precede_view(self):
        record={"text":"関数。","url":"https://example.test"}
        entry=manifest.Entry.from_text(1,0,3,record['text'])
        overlay=Mock()
        overlay.privacy_hold.return_value=False
        with patch.object(review.audit,'evidence',return_value=([Fragment("関数。",0,3)], {0})):
            self.assertEqual(review.texts_for(record,[entry],'loss',{},overlay,Counter()),[])
        source='https://example.test/ '+record['text']
        e=manifest.Entry.from_text(1,len(source)-3,len(source),source)
        sections=[Fragment(source[:-4],0,len(source)-4),Fragment("関数。",e.start,e.end)]
        with (patch.object(review.audit,'evidence',return_value=(sections,set())),
              patch.object(review.audit,'allowed_source',return_value=True),
              patch.object(review.privacy_screen,'private_spans',return_value=set()),
              patch.object(review.refine_selection,'final_source_hold',return_value=None)):
            tally=Counter()
            self.assertEqual(review.texts_for({**record,'text':source},[e],'loss',{},overlay,tally),[])
            self.assertEqual(tally['withheld_by_display_check'],1)
            with self.assertRaisesRegex(ValueError,'source surface|Source surface'):
                review.texts_for(record,[e],'loss',{},overlay,tally)


if __name__=='__main__':
    unittest.main()
