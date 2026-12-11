"""Rebuild the 1080x1920 crops and the photo cards from assets/scenes/collage/raw/.
Run: python3 tools/ai/collage_fit.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from mha import ai_images  # noqa: E402

if __name__ == "__main__":
    print("\n".join(ai_images.recrop_all()))
