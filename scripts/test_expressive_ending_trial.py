import unittest

import body_length
import body_selection
import expressive_ending_trial as trial


class ExpressiveEndingTrialTest(unittest.TestCase):
    def guarded(self, middle):
        text = '「今日は来てくれたんだね。」\n' + middle + '\n「また明日ここで会おうね。」'
        parts, sets = body_length.evaluate_document(text)
        self.assertEqual(len(parts),3)
        self.assertEqual(text[parts[1].start:parts[1].end],middle)
        return 1 in sets['guarded']

    def test_original_and_alternative_only_change_finite_evidence(self):
        pairs = [('明日も楽しみだなぁ。','明日も楽しみだな。'),
                 ('「びっくりしたよっ！」','「びっくりしたよ！」'),
                 ('「明日も来てくださいね～。」','「明日も来てくださいね。」'),
                 ('「明日も来てくださいねー。」','「明日も来てくださいね。」'),
                 ('「明日も来てくださいね〜。」','「明日も来てくださいね。」')]
        for marked,ordinary in pairs:
            self.assertFalse(self.guarded(marked))
            self.assertTrue(self.guarded(ordinary))
            with trial.alternative_endings():
                self.assertTrue(self.guarded(marked))
            self.assertFalse(self.guarded(marked))
        for marked in ('「あっ、そうなんだね。」','「ねぇ、どうしたのかな。」','「ね～、もう行くのかな。」'):
            self.assertTrue(self.guarded(marked))

    def test_nonfinite_control_and_layout(self):
        before = body_selection.PREDICATE
        with trial.alternative_endings():
            self.assertFalse(self.guarded('「また来てね～。」'))
            self.assertFalse(self.guarded('「また来てね。」'))
            self.assertFalse(self.guarded('「次のメニューは折り紙〜。」'))
            self.assertFalse(self.guarded('※明日も楽しみだなぁ。'))
        self.assertIs(body_selection.PREDICATE,before)

    def test_persisted_precision_decision_can_be_reused_without_model_inference(self):
        class LocalSource:
            def __init__(self,keep):
                self.rescued = {}
                self.keep = keep
            def choose(self,record,entries):
                return self.keep
        from selection_manifest import Entry
        text = '「また明日ここで会おうね。」'
        entry = Entry.from_text(7,0,len(text),text)
        never = lambda: self.fail('Should reuse exact observed precision decision')
        for observed,passed in ((set(),False),({entry},True)):
            self.assertEqual(trial.precision_for_page(LocalSource([entry]),never,{'text':text},[entry],observed),
                             (passed,'actual_q5_witness'))
