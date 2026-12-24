from mha import models, recipes, validator

FAR = [dict(name='Greenhithe', lat=51.45, lon=.28), dict(name='King William', lat=69.62, lon=-98.6)]


def build(places, rid='route_map', **params):
    p = models.new_project('rute')
    sc = models.new_scene(1, narration='Kapal berlayar dari Inggris ke Arktik.', duration=8)
    sc['motion_version'] = 2
    recipes.set_recipe(sc, rid, dict(places=places, reached=2, **params))
    p['scenes'] = [sc]
    recipes.apply_project(p)
    return p, sc


def test_rute_tak_bisa_dilayari_hanya_penanda():
    for rid, params in (('route_map', {}), ('lost_map', {'text': 'Tidak satu pun kembali.', 'people': 6})):
        p, sc = build(FAR, rid, **params)
        ids = [l['id'] for l in sc['layers']]
        assert {'place_0', 'place_1'} <= set(ids)
        assert not any(l.get('route') for l in sc['layers'])
        assert not [i for i in validator.validate(p)['issues'] if i['code'] in ('MAP01', 'MAP02')]


def test_rute_yang_bisa_dilayari_tetap_berkapal():
    _, sc = build([FAR[0], dict(name='Disko', lat=69.25, lon=-53.6)])
    assert any(l.get('route') for l in sc['layers'])
