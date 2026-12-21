"""Compile seeded motion once into the scene, before saving the production draft."""
import hashlib
import math
import random
import re

from .compile import focus_point, MAX_ZOOM_SPEED
from .engine.evaluate import eval_camera, eval_layer, route_ops


def word_time(chunks, phrase, fallback):
    words = [(token, c['start']+w['at']) for c in chunks for w in c.get('words', [])
             for token in re.findall(r'\w+', w['w'].casefold())]
    target = re.findall(r'\w+', (phrase or '').casefold())
    for i, (_, at) in enumerate(words):
        if target and [w for w,_ in words[i:i+len(target)]] == target:
            return at
    for chunk in chunks:
        if phrase and phrase.casefold() in chunk['text'].casefold():
            return chunk['start']
    return fallback


def route(pts, start, end):
    points, lengths = [list(pts[0])], [0.0]
    for pt in pts[1:]:
        d = math.dist(pt, points[-1])
        if d > 1e-6:
            points.append(list(pt))
            lengths.append(lengths[-1]+d)
    if not lengths[-1] or end <= start:
        raise ValueError('Rute perlu dua titik berbeda dan durasi positif')
    return dict(points=points, lengths=lengths, start=start, end=end, easing='easeInOutSine')


def route_error(sc):
    worst = 0.
    for layer in sc.get('layers', []):
        if not layer.get('route'):
            continue
        r = layer['route']
        for i in range(math.ceil((r['end']-r['start'])*10)+1):
            t = min(r['end'], r['start']+i/10)
            line, op = route_ops(layer, eval_layer(layer,t), eval_camera(sc.get('camera'),t), t,1080,1920)
            dx,dy = [(0.5-a+off)*w for a,off,w in zip(op['anchor'], (op['offset_x'],op['offset_y']), (op['w'],op['w']*76/120))]
            angle = math.radians(op['rot'])
            center = (op['x']+dx*math.cos(angle)-dy*math.sin(angle), op['y']+dx*math.sin(angle)+dy*math.cos(angle))
            worst = max(worst,math.dist(center,line['points'][-1]))
    return worst


def prepare(p):
    if p.get('motion_version') != 2:
        return
    prev = 0
    from .motifs import compose
    used = set()
    for sc in p.get('scenes', []):
        sc['motion_version'] = 2
        seed = int(hashlib.sha256(f"{p.get('seed',p['id'])}:{sc['id']}".encode()).hexdigest()[:8],16)
        rng = random.Random(seed)
        dur = sc['duration']
        m = sc.setdefault('motion_v2', {})
        m.setdefault('seed', seed)
        m.setdefault('lag', rng.uniform(.12,.32))
        m.setdefault('overshoot', rng.uniform(1.1,1.65))
        m.setdefault('period',rng.uniform(2.8,4.4))
        m.setdefault('drift',rng.choice([-1,1])*rng.uniform(.8,1.15))
        m.setdefault('stagger',[rng.uniform(-.15,.15) for _ in range(22)])
        cam = sc['camera']
        dx = 0
        for k in cam.get('keyframes',[]):
            if k['property']=='center':
                dx += k['to'][0]-k['from'][0]
        for l in sc['layers']:
            if (l.get('asset') or '').endswith('_full.png'):
                focus = (sc.get('staging') or {}).get('focal_point')
                x,y = focus if isinstance(focus,list) and len(focus)==2 else focus_point(sc)
                if x==y==.5:
                    x,y = .5+.16*m['drift'], rng.uniform(.35,.65)
                dx,dy = [max(-.016,min(.016,(v-.5)*.085)) for v in (x,y)]
                a,b = 1.045,1.045+min(.075,dur*.024)
                if rng.choice([True,False]):
                    a,b=b,a
                keys = [dict(property=prop, **{'from':v}, to=w, start=dur*.08, end=dur*.94,
                             easing='easeInOutSine', motion_version=2) for prop,v,w in
                        [('scale',a,b),('position',[.5+dx*.4,.5+dy*.4],[.5-dx,.5-dy])]]
                m['picture'] = keys
                for pic in sc['layers']:
                    if pic is l or pic['id']=='as_water':
                        pic['parallax']=0
                        pic['keyframes']=[k for k in pic['keyframes'] if k['property'] not in ('scale','position')]+keys
                break
        m['direction'] = 'left' if prev+dx<0 else 'right'
        sc.setdefault('transition_in',{})['direction']=m['direction']
        prev=dx
        style(sc)
        compose(sc, used)


def style(sc):
    m = sc.get('motion_v2')
    if not m:
        return
    cam = sc['camera']
    for obj in [cam]+sc['layers']:
        for k in obj.get('keyframes',[]):
            k['motion_version']=2
            if obj is cam and k['property'] in ('zoom','center'):
                k['easing']='easeInOutSine'
                if k['property']=='zoom':
                    limit=MAX_ZOOM_SPEED*max(0,k['end']-k['start'])
                    k['to']=k['from']+max(-limit,min(limit,k['to']-k['from']))
        for motion in obj.get('motions',[]):
            if motion.get('preset')=='subtle_camera_breathing' and obj is cam:
                motion.update(type='noise',seed=m['seed'],ramp=.5,channels=[dict(prop=p,amp=.0008,speed=.45,seed=i) for i,p in enumerate(('x','y'))])
            if motion.get('v2'):
                continue
            if motion.get('type') in ('oscillate','drift'):
                for ch in motion.get('channels',[]):
                    if 'period' in ch:
                        ch['period']*=m['period']/3.6
                        ch['amp']*=abs(m['drift'])
                        ch['lag']=max(.1,min(.4,ch.get('lag') or m['lag']))
                    if ch.get('prop')=='offset_x' and 'velocity' in ch:
                        ch['velocity']*=m['drift']
                motion['v2']=True
        if obj is cam or obj.get('type')!='image' or obj.get('entry_v2'):
            continue
        if not (obj['id'].startswith(('lbl_', 'place_', 'person_', 'stamp')) or obj.get('role')=='evidence' or obj.get('route')):
            continue
        if obj['id'].startswith(('plan_', 'track_')):
            continue
        keys=obj.get('keyframes',[])
        fade=next((k for k in keys if k['property']=='opacity' and k['from']==0 and k['to']>0),None)
        if not fade:
            continue
        start=fade['start']
        if obj['id'].startswith(('person_', 'crew_', 'lbl_place_')) and obj['id'].split('_')[-1].isdigit():
            index=int(obj['id'].split('_')[-1])
            lag=abs(m['stagger'][index%22])*.2
            for k in keys:
                k['start']+=lag
                k['end']+=lag
            start+=lag
            for motion in obj.get('motions',[]):
                if motion.get('type')=='oscillate':
                    motion.update(start=start+m['lag'],ramp=.3)
        scale=next((k for k in keys if k['property']=='scale'),None)
        if scale and abs(scale['start']-start)>.05:
            continue
        target=scale['to'] if scale else obj.get('scale',1)
        if scale:
            keys.remove(scale)
        for a,b,u,v,curve in [(0,.1,.94,.91,'easeInQuad'),(.1,.55,.91,1,{'type':'easeOutBack','overshoot':m['overshoot']})]:
            keys.append({'property':'scale','from':target*u,'to':target*v,'start':start+a,'end':start+b,'easing':curve,'motion_version':2})
        obj['entry_v2']=True
