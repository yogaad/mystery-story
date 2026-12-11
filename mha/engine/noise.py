"""Deterministic value noise. MUST stay identical to web/engine.js."""
import math

M32 = 0xFFFFFFFF


def _imul(a, b):
    return (a * b) & M32


def hash01(i, seed):
    h = (_imul(i & M32, 374761393) + _imul(seed & M32, 668265263)) & M32
    h = _imul(h ^ (h >> 13), 1274126177)
    h = (h ^ (h >> 16)) & M32
    return h / 4294967295.0


def noise1(x, seed=0):
    """Smooth 1D value noise in [0,1]."""
    i = math.floor(x)
    f = x - i
    a = hash01(int(i), seed)
    b = hash01(int(i) + 1, seed)
    u = f * f * (3 - 2 * f)
    return a + (b - a) * u


def fbm(x, seed=0):
    """Two-octave noise in [0,1]."""
    return (noise1(x, seed) * 0.67 + noise1(x * 2.13 + 11.7, seed + 7) * 0.33)
