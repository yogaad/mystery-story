"""Auto subtitle chunks from narration: short phrases (<= max_words), timed by word count."""
import re

from .models import word_count


def split_phrases(text, max_words=7):
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text:
        return []
    sentences = re.split(r"(?<=[.!?…])\s+", text)
    out = []
    for s in sentences:
        parts = re.split(r"(?<=[,;:])\s+", s)
        for part in parts:
            words = part.split()
            while len(words) > max_words:
                cut = max_words if len(words) - max_words >= 3 else len(words) // 2 + 1
                out.append(" ".join(words[:cut]))
                words = words[cut:]
            if words:
                if out and len(words) <= 2 and len(out[-1].split()) + len(words) <= max_words + 2 and not re.search(r"[.!?…]$", out[-1]):
                    out[-1] += " " + " ".join(words)
                else:
                    out.append(" ".join(words))
    return out


def auto_chunks(narration, duration, lead_in=0.35, tail=0.35, gap=0.12, max_words=7):
    phrases = split_phrases(narration, max_words)
    if not phrases:
        return []
    usable = max(0.5, duration - lead_in - tail)
    counts = [max(1, word_count(p)) for p in phrases]
    total = sum(counts)
    t = lead_in
    chunks = []
    for p, c in zip(phrases, counts):
        d = usable * c / total
        chunks.append({"text": p, "start": round(t, 3), "end": round(t + max(0.4, d - gap), 3)})
        t += d
    return chunks
