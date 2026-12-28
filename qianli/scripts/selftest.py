"""Run the offline regression suite with python -B scripts/selftest.py."""
from pathlib import Path
from decimal import Decimal
from tempfile import TemporaryDirectory
import json
import os
import subprocess
import sys
import unittest
from board import compile_plan, compile_sections, unique_pairs
from continuity import advance
from grouping import partition, generation_files
from review import check_source, quote_spans
from workprint import documents

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'


def sample(name):
    return json.loads((ASSETS/(name+'.json')).read_text('utf8'), object_pairs_hook=unique_pairs)


def run_cli(*args):
    return subprocess.run([sys.executable, '-B', str(ROOT/'scripts'/'board.py'), *args],
                          cwd=ROOT, capture_output=True, text=True, encoding='utf8',
                          env={**os.environ,'PYTHONUTF8':'1'}, timeout=30)


class Regression(unittest.TestCase):
    def test_original_samples(self):
        with TemporaryDirectory() as td:
            for name in ('duel','door','direct45','ticket','watch','lamp'):
                with self.subTest(name=name):
                    out = Path(td,name)
                    r = run_cli(ASSETS/(name+'.json'),'--out',out)
                    self.assertEqual(r.returncode,0,r.stderr)
                    self.assertTrue(list(out.glob('*.html')))
                    for doc in out.glob('*.md'):
                        for shot in doc.read_text('utf8').split('\n## ')[1:]:
                            self.assertEqual(shot.count('\n**'),13)
                    if name == 'direct45':
                        self.assertEqual(len(list(out.glob('*.txt'))),1)
                        self.assertIn('40.1–45.0秒',(out/'45秒直出.txt').read_text('utf8'))
                    if name == 'ticket':
                        a,b = sorted(out.glob('*.txt'))
                        tail = a.read_text('utf8').split('结束位置：')[1].splitlines()[0]
                        head = b.read_text('utf8').split('开场站位｜')[1].splitlines()[0]
                        self.assertEqual(tail,head)

    def test_legacy_guards(self):
        p=sample('direct45')
        p['sections'][-1]['shots'][-1]['duration']=1
        with self.assertRaisesRegex(ValueError,'还差 0.1'): compile_sections(p)
        p=sample('ticket')
        p['tracks']['Seedance 2.5'][1]['shots'][0]['mm']=50
        with self.assertRaisesRegex(ValueError,'mm'): compile_plan(p)
        p=sample('door')
        p['sections'][-1]['shots'][0]['sound']='铃响'
        with self.assertRaisesRegex(ValueError,'静音'): compile_sections(p)
        p=sample('duel')
        p['sections'][1]['shots'][0]['line']['part']='你要是能让我往前挪半步。'
        with self.assertRaisesRegex(ValueError,'不连续'): compile_sections(p)

    def test_dynamic_pacing(self):
        p=sample('station')
        rows=compile_sections(p)
        self.assertEqual(sum(x['seconds'] for x in rows), Decimal('11.7'))
        shot=p['sections'][0]['shots'][2]
        del shot['pace']
        with self.assertRaisesRegex(ValueError,'4.5'): compile_sections(p)
        p['sections'][0]['pace']='悬疑'
        compile_sections(p)
        shot['pace']='动作'
        with self.assertRaisesRegex(ValueError,'动作'): compile_sections(p)
        del shot['pace'],shot['hold_reason']
        with self.assertRaisesRegex(ValueError,'hold_reason'): compile_sections(p)

    def test_real_credit_and_mouth(self):
        p=sample('door')
        s=p['sections'][2]['shots'][0]
        s['action']='母亲双唇紧闭，门外的小满张嘴打了个哈欠'
        compile_sections(p)
        s['action']='小满看着母亲，母亲张嘴回答'
        with self.assertRaisesRegex(ValueError,'闭口'): compile_sections(p)
        p=sample('ticket')
        p['events']['余票']['line'].update(kind='旁白',who='旁白')
        self.assertIn('独立旁白',compile_plan(p)['Seedance 2.5'][0]['body'])
        self.assertIn('旁白，画内人不做口型',next(iter(documents(p).values())))

    def test_missing_impact(self):
        p=sample('direct45')
        shot=p['sections'][1]['shots'][0]
        del shot['fight'],shot['sound']
        with self.assertRaisesRegex(ValueError,'打斗.*音效'): compile_sections(p)

    def test_independent_source(self):
        p=sample('station')
        for src in ('station.txt','station-check.json'):
            check_source(p,ASSETS/src,unique_pairs)
        p['source_lines'].pop()
        p['sections'][1]['shots'][1].pop('line')
        compile_sections(p)
        with self.assertRaisesRegex(ValueError,'原话第'): check_source(p,ASSETS/'station.txt',unique_pairs)
        self.assertEqual(quote_spans('“她说「你好」。”'),[{'text':'她说「你好」。'}])
        with self.assertRaisesRegex(ValueError,'引号'): quote_spans('“未闭合')

    def test_cues_and_speakers(self):
        p=sample('station')
        p['source_lines'][1]['who']='林岚'
        with self.assertRaisesRegex(ValueError,'声源'): check_source(p,ASSETS/'station-check.json',unique_pairs)
        p=sample('station')
        del p['sections'][1]['shots'][1]['sound']
        with self.assertRaisesRegex(ValueError,'缺少核准'): check_source(p,ASSETS/'station-check.json',unique_pairs)

    def test_memory(self):
        p=sample('station')
        a=advance(p)
        self.assertEqual(a['state']['props.旧车票.位置'],'弟弟左手')
        q=sample('station-next')
        b=advance(q,a)
        self.assertEqual(len(b['timeline']),2)
        self.assertEqual(len(a['timeline']),1)
        with self.assertRaisesRegex(ValueError,'缺少上场'): advance(q)
        with self.assertRaisesRegex(ValueError,'晚于'): advance(q,b)
        q['sections'][0]['shots'][0]['state_in']['props.旧车票.位置']='弟弟右手'
        with self.assertRaisesRegex(ValueError,'弟弟左手'): advance(q,a)
        q['project']['initial']={'props.旧车票.位置':'弟弟右手'}
        with self.assertRaisesRegex(ValueError,'重置'): advance(q,a)

    def test_multi_track_memory(self):
        p=sample('watch')
        p['project']={'name':'钟表铺','episode':1,'scene':1,'new':True,'summary':'怀表重新走动',
                      'profiles':{'props':{'表':'银壳怀表'}},'initial':{'props.表.秒针':'停'}}
        p['events']['跳针'].update(state_in={'props.表.秒针':'停'},state_out={'props.表.秒针':'走'})
        compile_plan(p)
        self.assertEqual(len(advance(p)['timeline'][0]['changes']),1)

    def test_grouping(self):
        rows=compile_sections(sample('station'))
        self.assertEqual(partition(rows,4,15)[0][1:],(Decimal('11.7'),12))
        with self.assertRaisesRegex(ValueError,'无法'): partition(rows,4,15,True)
        rows[1]['break_before']=True
        self.assertEqual(len(partition(rows,4,15)),2)
        rows=compile_sections(sample('door'))
        self.assertEqual(len(partition(rows,4,15)),2)
        with self.assertRaisesRegex(ValueError,'跨段原话'): partition(rows,4,8)
        rows=compile_sections(sample('duel'))
        txt,notes,panel=generation_files(rows,'Seedance 2.0',(4,15),only=True)
        self.assertFalse(panel)
        self.assertEqual(len(txt),2)
        self.assertIn('0.6',notes[0])
        self.assertEqual(''.join(txt.values()).count('镜号1：【'),5)
        exact=[dict(row,seconds=Decimal('4')) for row in rows[:2]]
        self.assertEqual(len(partition(exact,4,8,True)),1)
        exact[0]['isolate']=True
        self.assertEqual(len(partition(exact,4,8,True)),2)

    def test_cli_series(self):
        with TemporaryDirectory() as td:
            a,b=Path(td,'第一集'),Path(td,'第二集')
            opts=['assets/station.json','--source','assets/station.txt','--group','Seedance 2.0']
            r=run_cli(*opts,'--review','--out',a)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertTrue((a/'复核.md').exists())
            self.assertIn('<pre>'+(a/'生成段01.txt').read_text('utf8').strip()+'</pre>',
                          (a/'分镜台.html').read_text('utf8'))
            self.assertIn('11.7|12|0.3',(a/'生成计划.md').read_text('utf8'))
            snap=a/'场记.json'
            before=snap.read_bytes()
            r=run_cli('assets/station-next.json','--memory',snap,'--out',b)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(len(json.loads((b/'场记.json').read_text('utf8'))['timeline']),2)
            self.assertNotEqual(run_cli(*opts,'--out',a).returncode,0)
            self.assertEqual(snap.read_bytes(),before)
            c=Path(td,'纯正文')
            r=run_cli(*opts,'--prompts-only','--out',c)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual([f.name for f in c.iterdir()],['生成段01.txt'])

    def test_invalid_inputs_fail_before_export(self):
        with TemporaryDirectory() as td:
            out=Path(td,'bad')
            for cmd in (['assets/station.json','--source','assets/station.json'],
                        ['assets/duel.json','--source','assets/station.txt'],
                        ['assets/station-next.json'],
                        ['assets/direct45.json','--group','HappyWan'],
                        ['assets/watch.json','--group','HappyWan'],
                        ['assets/station.json','--group','Seedance 2.0','--exact']):
                r=run_cli(*cmd,'--out',out)
                self.assertNotEqual(r.returncode,0)
                self.assertNotIn('Traceback',r.stderr)
                self.assertFalse(out.exists())


if __name__=='__main__':
    unittest.main(verbosity=2)
