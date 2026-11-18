import copy
import json
import io
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import audit_final_selection as audit
import blind_selection_review as blind
import register_composition as registers


class RegisterCompositionTest(unittest.TestCase):
    def fixture(self):
        chosen={'retained':[(1,0),(2,0),(3,0)],'quality_excluded':[(4,0),(5,0),(6,0)]}
        contexts={i:([SimpleNamespace(text=f'合成{i}。',start=0,end=4)],{0} if i==3 else set())
                  for i in range(1,7)}
        quality={'retained':['usable','usable','privacy'],'quality_excluded':['usable','spam','usable']}
        state=({'policy':'synthetic'},chosen,contexts)
        return state,quality

    def test_mixed_second_pass_uses_only_usable_centers_and_keeps_row_labels_private(self):
        state,quality=self.fixture()
        assigned={1:'Tit',2:'Cc',4:'Ddri',6:'?'}
        pages=[]
        def show(hidden,pool,start,stop):
            self.assertEqual(set(hidden[1]),{'review'})
            self.assertIs(hidden[2],state[2])
            self.assertEqual(pool,'review')
            pages.append([r for r,_ in hidden[1][pool][start:stop]])
        def reply(_):
            return ' '.join(assigned[r] for r in pages[-1])
        with patch('source_snapshot.open_shard',side_effect=AssertionError('unexpected source retrieval')):
            codes=registers.rate(state,quality,show,read=reply,write=lambda _:None,page_size=2)
            result=audit.report(state,quality,registers=codes)
            audit.verify_report(state,result)
        self.assertCountEqual(sum(pages,[]),[1,2,4,6])
        details=result['register_composition']['panels']
        self.assertEqual(details['retained'],
            {'drawn':3,'usable':2,'forms':{'T':1,'C':1},'subjects':{'i':1,'t':1,'c':1},
             'informal_specialist':1,'dialect':{'marked':0,'unmarked_or_unknown':2}})
        self.assertEqual(details['quality_excluded']['forms'],{'D':1,'U':1})
        self.assertEqual(details['quality_excluded']['dialect'],{'marked':1,'unmarked_or_unknown':1})
        self.assertEqual(result['panels']['retained']['receipts'],[])
        self.assertNotIn('合成',json.dumps(result['register_composition'],ensure_ascii=False))
        audit.verify_report(state,audit.report(state,quality))

    def test_codebook_matches_previously_reviewed_union_without_assigning_new_labels(self):
        published=json.loads((Path(__file__).resolve().parents[1]/'docs/register-audit-labels.json').read_bytes())
        originals=published['web_blind_context_labels']
        labels={'+':'usable','-':'malformed','?':'uncertain','!':'privacy'}
        quality={'historical_union':[labels[v[0]] for v in originals]}
        codes={'historical_union':[v[1:] if v[0]=='+' else None for v in originals]}
        aggregate=registers.summarize(quality,codes)
        summary=aggregate['panels']['historical_union']
        self.assertEqual((summary['drawn'],summary['usable']),(223,158))
        self.assertEqual(summary['forms'],dict(Counter(v[1] for v in originals if v[0]=='+')))
        self.assertEqual(aggregate['codebook']['subjects'],published['codebook']['subjects'])
        self.assertNotIn('r',aggregate['codebook']['subjects'])
        self.assertEqual(aggregate['reference']['earlier_web']['usable'],39)
        self.assertEqual(aggregate['reference']['bccwj']['context_sample_per_register'],8)
        registers.validate(aggregate,{'historical_union':{'drawn':223,'verdict_counts':{'usable':158}}})

    def test_invalid_answers_cancellation_revision_and_withheld_centers(self):
        for code in ('','H','Trr','X','Ub','?r'):
            with self.assertRaises(ValueError):
                registers.parse(code)
        state,quality=self.fixture()
        answers=iter(['X','E','back','N','again','quit'])
        messages=[]
        self.assertIsNone(registers.rate(state,quality,lambda *args:None,read=lambda _:next(answers),
                                         write=messages.append,page_size=1))
        self.assertTrue(any('Choose a public' in m for m in messages))
        quality['retained'][2]='usable'
        with self.assertRaisesRegex(ValueError,'withheld'):
            registers.rate(state,quality,lambda *args:None)
        self.assertEqual(registers.rate(({}, {'empty':[]},{}),{'empty':[]},lambda *args:None),{'empty':[]})

    def test_replay_rejects_counts_metadata_and_accidental_private_details(self):
        state,quality=self.fixture()
        codes={'retained':['Tit','C',None], 'quality_excluded':['D',None,'?']}
        result=audit.report(state,quality,registers=codes)
        for key,value in [('usable',True),('drawn',8),('forms',{'H':2}),('subjects',{'c':3}),
                          ('dialect',{'marked':2,'unmarked_or_unknown':2}),
                          ('informal_specialist',2),('individuals',[42])]:
            changed=copy.deepcopy(result)
            changed['register_composition']['panels']['retained'][key]=value
            with self.assertRaises(ValueError):
                audit.verify_report(state,changed)
        changed=copy.deepcopy(result)
        changed['register_composition']['reference']['bccwj']['context_sample_per_register']=7
        with self.assertRaises(ValueError):
            audit.verify_report(state,changed)
        codes['retained'][2]='P'
        with self.assertRaisesRegex(ValueError,'Only usable'):
            audit.report(state,quality,registers=codes)

    def test_edit_replaces_the_previous_register_code(self):
        state,quality=self.fixture()
        answers=iter(['D','back','Q','?','E','T'])
        codes=registers.rate(state,quality,lambda *args:None,read=lambda _:next(answers),
                             write=lambda _:None,page_size=1)
        self.assertCountEqual([v for panel in codes.values() for v in panel if v],['Q','U','E','T'])
        from archive_release import _validate_metadata
        _validate_metadata(audit.report(state,quality,registers=codes)['register_composition'])

    def test_cli_combines_both_blind_stages_with_a_single_source_load(self):
        state,quality=self.fixture()
        verdict={'usable':'u','privacy':'p','spam':'s'}
        answers=' '.join(verdict[quality[pool][rank]] for pool,rank,_ in blind.ordered_positions(state[1]))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'review.json'
            args=['audit','--base',tmp,'--base-rules',tmp,'--pre-cap',tmp,'--stage-rules',tmp,
                  '--model',tmp,'--blind-review','--registers','--output',str(path)]
            with (patch.object(sys,'argv',args),patch.object(audit,'policy',return_value=({},'test')),
                  patch.object(audit,'fetch_frame',return_value=({},{})) as load,
                  patch.object(audit,'replay',return_value=state) as replay,
                  patch.object(audit,'show'), redirect_stdout(io.StringIO()),
                  patch.object(blind,'rate',partial(blind.rate,read=lambda _:answers,write=lambda _:None)),
                  patch.object(registers,'rate',partial(registers.rate,read=lambda _:'? D Ed Tir',write=lambda _:None))):
                audit.main()
            load.assert_called_once()
            replay.assert_called_once()
            result=json.loads(path.read_bytes())
            audit.verify_report(state,result)
            self.assertEqual(set(result['register_composition']['panels']),set(quality))


if __name__=='__main__':
    unittest.main()
