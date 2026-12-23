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
