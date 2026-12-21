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


def ease(name, t, version=1):
    t = _clamp(t)
    opts = name if isinstance(name, dict) else {}
    name = opts.get('type') if isinstance(name, dict) else name
    if version == 2:
        if t in (0, 1):
            return t
        if name == 'easeInQuad':
            return t*t
        if name == 'easeInOutQuart':
            return 8*t**4 if t < .5 else 1-8*(1-t)**4
        if name == 'easeOutBack':
            return 1+(t-1)**2*(t-1+opts.get('overshoot', 1.7)*t)
        if name == 'spring':
            k, d = opts.get('stiffness', 81), opts.get('damping', 6)
            return 1-(1-t*t)*math.exp(-max(0,d)*t)*math.cos(math.sqrt(max(0,k))*t)
        if name == 'cubic-bezier':
            x,y,u,v = opts['points']
            def curve(a,b,q):
                return 3*q*(1-q)*((1-q)*a+q*b)+q**3
            lo,hi = 0.,1.
            for _ in range(28):
                mid = (lo+hi)/2
                if curve(x,u,mid) < t:
                    lo = mid
                else:
                    hi = mid
            return curve(y,v,(lo+hi)/2)
    fn = EASINGS.get(name or "easeInOutSine", easeInOutSine)
    return fn(t)
