import io
import subprocess

import pytest
from mha.render_gpu import _save_video


@pytest.mark.parametrize('size,length,sha', [(0,None,None), (4,None,None), (2,None,None),
                                            (3,'4',None), (3,None,'0'*64), (3,None,None)])
def test_invalid_preserves_final(tmp_path, size, length, sha):
    dest = tmp_path / 'result.mp4'
    dest.write_bytes(b'old')
    r = io.BytesIO(b'bad')
    r.headers = {'Content-Length': length} if length else {}
    meta = {'bytes': size}
    if sha:
        meta['sha256'] = sha
    with pytest.raises(IOError):
        _save_video(r, dest, meta)
    assert dest.read_bytes() == b'old'
    assert list(tmp_path.iterdir()) == [dest]


def test_legacy_real_mp4(tmp_path):
    dest = tmp_path / 'result.mp4'
    data = subprocess.check_output(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=64x64:d=0.2',
                                    '-movflags', 'frag_keyframe+empty_moov', '-f', 'mp4', 'pipe:1'])
    r = io.BytesIO(data)
    r.headers = {}
    _save_video(r, dest, {'bytes': len(data)})
    assert dest.read_bytes() == data


def test_status_putus_tidak_render_lokal(monkeypatch, tmp_path):
    from mha import render_gpu as rg
    answers = [io.BytesIO(b'{"id":"j"}'), OSError('putus'), io.BytesIO(b'{"status":"failed"}')]

    def req(*a, **k):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(rg, '_req', req)
    monkeypatch.setattr(rg, 'bundle', lambda hf, m, dest: open(dest, 'wb').close() or dest)
    args = (str(tmp_path), 'renders/a.mp4', 30, 21, {'app': 'mystery-story'})
    with pytest.raises(RuntimeError, match='failed'):       # status akhir terbaca: boleh render lokal
        rg.render_cloud(*args, poll=0)
    answers[:] = [io.BytesIO(b'{"id":"j"}'), OSError('putus')]
    with pytest.raises(IOError, match='ditahan'):
        rg.render_cloud(*args, poll=0, lost_s=0)
