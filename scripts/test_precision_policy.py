import hashlib
import unittest
from unittest.mock import patch, Mock

import precision_policy
import selection_manifest as manifest


class PrecisionTests(unittest.TestCase):
    def test_known_source_and_specific_occurrences_have_distinct_effects(self):
        p=precision_policy.PrecisionPolicy(Mock(flags=Mock(return_value=False)))
        text='今日は雨でした。明日は晴れそうです。'
        entries=[manifest.Entry.from_text(2,a,b,text) for a,b in ((0,8),(8,len(text)))]
        record={'text':text, 'url':'https://example.invalid'}
        with patch.object(p,'privacy_hold',return_value=False):
            self.assertEqual(p.choose(record,entries),entries)
            doc=hashlib.sha256(text.encode()).hexdigest()
            a=entries[0]
            p.omit_occurrences={doc:{(a.start,a.end,a.digest)}}
            self.assertEqual(p.choose(record,entries),entries[1:])
            p.omit_pages.add(doc)
            self.assertEqual(p.choose(record,entries),[])
            with self.assertRaisesRegex(ValueError,'Source text differs'):
                p.choose(record,[manifest.Entry(2,0,4,b'?'*16)])

    def test_reviewed_fluency_exception_keeps_only_the_approved_occurrence(self):
        policy=precision_policy.PrecisionPolicy(Mock(flags=Mock(return_value=True)))
        text='夜明けを待ちました。海が明るくなりました。'
        a=text.index('。')+1
        entries=[manifest.Entry.from_text(0,l,r,text) for l,r in ((0,a),(a,len(text)))]
        doc=hashlib.sha256(text.encode()).hexdigest()
        accepted=entries[1]
        policy.rescued={doc:{(accepted.start,accepted.end,accepted.digest)}}
        self.assertEqual(policy.choose({'text':text},entries),[accepted])
        policy.omit_pages.add(doc)
        self.assertEqual(policy.choose({'text':text},entries),[])

    def test_privacy_referral_omits_the_source(self):
        policy=precision_policy.PrecisionPolicy(Mock(flags=Mock(return_value=False)))
        text='港に船が着きました。'
        entry=manifest.Entry.from_text(0,0,len(text),text)
        with patch('correspondence_review.referrals',return_value={'youth_personal_correspondence'}):
            self.assertTrue(policy.privacy_hold(text))
            self.assertEqual(policy.choose({'text':text},[entry]),[])

if __name__=='__main__':
    unittest.main()
