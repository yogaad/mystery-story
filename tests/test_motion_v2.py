import json
import math
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw

from mha import geomap, models, validator, library
from mha.engine.easing import ease
from mha.engine.evaluate import scene_plan
from mha.motion_v2 import prepare, route, route_error, word_time


class MotionV2(unittest.TestCase):
    def test_motif_selection_and_rebuild(self):
        p=models.new_project('A')
        p['scenes']=[]
        for i,text in enumerate(['Tanpa lentera.', 'Lentera itu padam.', 'Lentera menyala.', 'Catatan pelaut.', 'Gunung es.', 'Baling-baling.']):
            s=models.new_scene(i+1,narration=text,duration=5)
            s['image']={'source':'ai'}
            p['scenes'].append(s)
        for _ in range(2):
            prepare(p)
            self.assertEqual([s['motion_v2'].get('selected',{}).get('id') for s in p['scenes']],
                             [None,'lantern',None,'archive','ice','propeller'])
            for s in p['scenes']:
                self.assertEqual(len(s['layers']),len(set(l['id'] for l in s['layers'])))
                for l in s['layers']:
                    self.assertTrue((Path(library.ASSETS)/l['asset']).is_file())
                    self.assertTrue(all(0<=k['start']<k['end']<=5 for k in l['keyframes']))
        p['scenes'][1]['motif']='off'
        prepare(p)
        self.assertFalse(p['scenes'][1]['layers'])

    def test_offshore_no_shortcut(self):
        mask=Image.new('L',(1080,1920))
        d=ImageDraw.Draw(mask)
        d.rectangle((440,0,640,1050),fill=255)
        d.rectangle((250,850,320,960),fill=255)
        proj=geomap.Proj([-5,5],[0])
        ports=[dict(zip(('lon','lat'),proj.ll(x,900))) for x in [280,800]]
        with patch.object(geomap,'land_mask',return_value=mask):
            leg=geomap.offshore(proj,ports,48)[0]
            self.assertTrue(geomap.coast_clear(mask,leg,48))
            self.assertFalse(geomap.coast_clear(mask,[leg[0],leg[-1]],48))
            d.rectangle((440,900,640,1919),fill=255)
            with self.assertRaisesRegex(ValueError,'MAP02'):
                geomap.offshore(proj,ports,48)

    def js(self, expression, data):
        code = "const e=require('./web/engine.js'),d=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify("+expression+"))"
        return json.loads(subprocess.check_output(['node','-e',code],input=json.dumps(data),text=True,cwd=Path(__file__).resolve().parents[1]))

    def test_easing_parity_and_legacy(self):
        self.assertAlmostEqual(ease('easeInQuad',.5),.5)
        self.assertEqual(ease('easeInQuad',.5,2),.25)
        self.assertGreater(ease('easeOutBack',.8,2),1)
        curves = ['easeInQuad','easeOutBack','easeInOutQuart',{'type':'spring','stiffness':104,'damping':5},
                  {'type':'cubic-bezier','points':[.22,.6,.65,1]}]
        samples = [(c,t/20) for c in curves for t in range(21)]
        for (c,t),v in zip(samples,self.js('d.map(([c,t])=>e.ease(c,t,2))', samples)):
            self.assertAlmostEqual(ease(c,t,2),v,places=8)

    def test_seed_and_sync(self):
        p=models.new_project('A')
        p['scenes']=[models.new_scene(1)]
        prepare(p)
        first=json.dumps(p,sort_keys=True)
        prepare(p)
        self.assertEqual(first,json.dumps(p,sort_keys=True))
        q=models.new_project('B')
        q['scenes']=[models.new_scene(1)]
        prepare(q)
        self.assertNotEqual(p['scenes'][0]['motion_v2']['period'],q['scenes'][0]['motion_v2']['period'])
        self.assertNotIn('motion_version',models.normalize_project({'title':'legacy'}))
        ch=[dict(start=2,text='ke pelabuhan',words=[dict(w='pelabuhan,',at=.35)])]
        self.assertEqual(word_time(ch,'pelabuhan',4),2.35)
        self.assertEqual(word_time(ch,'hilang',4),4)

    def test_route_parity_and_offset_gate(self):
        p=models.new_project('test')
        s=models.new_scene(1,duration=5)
        p['scenes']=[s]
        l=models.new_layer('v','subject')
        l.update(width=.1,depth=1,anchor=[.5,.5],route=route([[40,40],[40,40],[40,140],[740,140]],0,5))
        s.update(camera=dict(zoom=1.6,center=[.42,.53],rotation=7),layers=[l])
        samples=self.js('Array.from({length:51},(_,i)=>e.scenePlan(d,i/10,1080,1920).images)',s)
        for i,(trail,icon) in enumerate(samples):
            line,op=scene_plan(s,i/10,1080,1920)['images']
            self.assertEqual(trail['points'][-1],[icon['x'],icon['y']])
            self.assertLess(math.dist(line['points'][-1],trail['points'][-1]),1e-6)
            self.assertAlmostEqual(op['rot'],icon['rot'])
        self.assertEqual(route_error(s),0)
        s['camera']={}
        self.assertAlmostEqual(scene_plan(s,2.5,1080,1920)['images'][-1]['x'],340)
        l['anchor'][1]=.78
        self.assertGreater(route_error(s),4)
        self.assertIn('MAP01',[x['code'] for x in validator.validate(p)['issues']])
