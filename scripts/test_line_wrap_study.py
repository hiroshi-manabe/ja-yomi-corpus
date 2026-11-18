import unittest
from types import SimpleNamespace

import line_wrap_study as study
import precision_preflight
import source_snapshot


class LineWrapStudyTest(unittest.TestCase):
    def test_diagnostic_requires_a_real_single_break_before_a_new_fragment(self):
        for gap in ('', '　', 'x\n'):
            self.assertEqual(study.transition('天気が悪くても', gap), 'same_line')
        self.assertEqual(study.transition('雨の日でも', '\r\n '), 'concessive')
        self.assertEqual(study.transition('雨の日でも', '\n \n'), 'blank_line')
        self.assertEqual(study.transition('会場については', '\n'), 'case_or_connective')

    def test_complete_turns_and_typed_punctuation_stay_separate_from_particle_diagnostic(self):
        for sentence in ('受付はまだです。', '「入り口はどちらですか？」'):
            self.assertEqual(study.transition(sentence, '\n'), 'terminal')
        for sentence in ('「あとで」', 'まあいいか（笑）'):
            self.assertEqual(study.transition(sentence, '\n'), 'closed_turn')
        self.assertEqual(study.transition('営業日と営業時間', '\n'), 'other_unpunctuated')

    def test_frozen_candidate_limits_topic_stubs_lists_and_new_turns(self):
        import line_wrap_candidate as rule
        for left in ('予定が変わっても', '利用する人は', '準備しておかないと'):
            self.assertTrue(rule.flags(left, '\r\n', '開始時間に間に合いません。'))
        for left in ('参加するには', 'この機能とは', '地域の会合では', '【受付】利用者は', '後で', '受付終了。'):
            self.assertFalse(rule.flags(left, '\n', '開始を待ちます。'))
        self.assertFalse(rule.flags('待っていても', '\n\n', '雨は続きます。'))
        self.assertFalse(rule.flags('この仕組みは', '\n', '「まず一度試したい」'))

    def test_only_the_previous_document_frames_can_be_reopened(self):
        config={'frame_recipe':{'seed':2026111917,'stride':64}}
        for shard in source_snapshot.shards()[:precision_preflight.SHARDS]:
            groups=[source_snapshot.Group(i,shard.first_row+i*1000,1000) for i in range(shard.groups)]
            draws=list(study.frames(shard,config,SimpleNamespace(groups=groups),set()))
            self.assertEqual([len(rows) for _,_,rows in draws],[64,64,12,8])
            self.assertEqual(len({g for _,g,_ in draws}),4)
            final,_=study.audit.frame_group(shard,config,final=True)
            self.assertNotIn(final,[g for _,g,_ in draws])


if __name__=='__main__':
    unittest.main()
