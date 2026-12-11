"""Easing functions. MUST stay identical to web/engine.js (parity test enforces it)."""
import math


def _clamp(t):
    return 0.0 if t < 0 else 1.0 if t > 1 else t


def linear(t):
    return t


def easeInOutSine(t):
    return -(math.cos(math.pi * t) - 1) / 2


def easeInOutCubic(t):
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def easeOutCubic(t):
    return 1 - (1 - t) ** 3


def easeInCubic(t):
    return t * t * t


def easeOutQuint(t):
    return 1 - (1 - t) ** 5


def easeInOutQuad(t):
    return 2 * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 2) / 2


_SPRING_K, _SPRING_W = 5.5, 7.0
_SPRING_N = 1 - math.exp(-_SPRING_K) * math.cos(_SPRING_W)


def gentleSpring(t):
    """Small overshoot (~8%) then settles exactly at 1."""
    return (1 - math.exp(-_SPRING_K * t) * math.cos(_SPRING_W * t)) / _SPRING_N


_DAMP_K = 7.0
_DAMP_N = 1 - (1 + _DAMP_K) * math.exp(-_DAMP_K)


def smoothDamped(t):
    """Critically damped approach, no overshoot."""
    return (1 - (1 + _DAMP_K * t) * math.exp(-_DAMP_K * t)) / _DAMP_N


EASINGS = {
    "linear": linear,
    "easeInOutSine": easeInOutSine,
    "easeInOutCubic": easeInOutCubic,
    "easeOutCubic": easeOutCubic,
    "easeInCubic": easeInCubic,
    "easeOutQuint": easeOutQuint,
    "easeInOutQuad": easeInOutQuad,
    "gentleSpring": gentleSpring,
    "smoothDamped": smoothDamped,
}


def ease(name, t):
    t = _clamp(t)
    fn = EASINGS.get(name or "easeInOutSine", easeInOutSine)
    return fn(t)
