"""Narration-driven inserts. All drawing and timing decisions live in scene layers."""
import re

from .library import motion_motifs
from .motion_v2 import word_time
from .recipes import img, kf


def compose(sc, used):
    layers = sc['layers']
    layers[:] = [l for l in layers if not l.get('motif')]
    m = sc['motion_v2']
    m.pop('selected', None)
    mode = sc.get('motif', 'auto')
    dur = sc['duration']
    if (mode == 'off' or dur < 3 or (sc.get('image') or {}).get('source') != 'ai'
            or (sc.get('recipe') or {}).get('id') not in (None, 'ai_scene')
            or sc.get('stage') or any(b.get('type') != 'label' for b in sc.get('beats') or [])):
        return
    catalog = motion_motifs()
    if mode != 'auto' and mode not in catalog:
        raise ValueError(f'Unknown motif: {mode}')
    text = sc.get('narration','').casefold()
    for name, rule in catalog.items():
        if (mode == 'auto' and name in used) or mode not in ('auto', name):
            continue
        cue = None
        for word in rule['words']:
            hit = re.search(r'\b'+re.escape(word)+r'\b', text)
            if hit and not re.search(r'\b(?:tanpa|bukan|tidak|tak|never|no|without)(?:\s+\w+){0,2}\s+$', text[:hit.start()]):
                cue = word
                break
        if cue or name == mode:
            break
    else:
        return
    used.add(name)
    span = min(rule['seconds'], dur-.5)
    at = word_time(sc.get('subtitles',{}).get('chunks',[]), cue, dur*.4)
    start = max(.25, min(at-.55, dur-span-.15))
    end = start+span
    m['selected'] = dict(id=name, cue=cue, start=start, end=end)
    direction = 1 if m['drift'] > 0 else -1

    def part(asset, width, y=.515, x=.5, anchor=(.5,.5), delay=0):
        layer = img('motif_'+asset, 'overlay', 'motifs/'+asset+'.png', (x,y), width,
                    depth=0, anchor=anchor, motif=name)
        layer['keyframes'] = [kf('opacity',0,1,start+delay,start+delay+.32),kf('opacity',1,0,end-.42,end)]
        layers.append(layer)
        return layer['keyframes']

    part('shadow',1)
    if name == 'propeller':
        part('housing',.59).append(kf('rotation',-12*direction,0,start,start+.85,'easeOutCubic'))
        rotor = part('rotor',.445,delay=.12)
        rotor.extend([kf('rotation',0,-9*direction,start+.1,start+.36),
                      kf('rotation',-9*direction,540*direction,start+.36,end,'easeInOutSine')])
    elif name == 'lantern':
        pivot = .5-.16*direction
        angle = 0 if direction==1 else 180
        beam = part('beam',.74,x=pivot,anchor=(0,.5),delay=.23)
        beam.append(kf('rotation',angle+17*direction,angle-14*direction,start+.24,end-.2))
        part('lamp',.23,x=pivot).append(kf('rotation',-7*direction,0,start,start+1.4,'gentleSpring'))
        glow = part('glow',.49,x=pivot,delay=.12)
        for i in range(6):
            glow.append(kf('scale',.86 if i%2 else 1,1 if i%2 else .86,start+i*span/6,start+(i+1)*span/6))
    elif name == 'archive':
        page = part('ledger',.72)
        page.extend([kf('position',[.5,.557],[.5,.515],start,start+.62,'easeOutCubic'),
                     kf('rotation',-5*direction,0,start,start+.68,'smoothDamped')])
        mark = part('underline',.225,x=.55,y=.54,anchor=(0,.5),delay=.64)
        mark.append(kf('reveal',0,1,start+.66,start+1.22,'easeOutCubic'))
    elif name == 'ice':
        for asset, anchor, delay in [('berg',1,0),('submerged',0,.45)]:
            keys = part(asset,.63,y=.48,anchor=(.5,anchor),delay=delay)
            keys.append(kf('position',[.5-.023*direction,.48],[.5+.023*direction,.48],start,end))
        part('waterline',.78,y=.48,delay=.18).append(kf('position',[.53,.48],[.47,.48],start+.18,end))
    for layer in layers:
        if layer.get('motif'):
            for key in layer['keyframes']:
                key['motion_version'] = 2
