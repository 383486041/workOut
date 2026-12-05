# -*- coding: utf-8 -*-
"""压缩挂件插画资源（保持清晰度的前提下把仓库体积降下来）。

用法::

    python tools/optimize_assets.py [目标宽度]

默认把 1696×1376 的原图缩放到 832×675（3 倍于 260×212 的显示尺寸，
在 1.6 倍缩放 + 2 倍高分屏下依然清晰），并做 PNG 无损优化。
"""
from __future__ import annotations

import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PETS_DIR = os.path.join(ROOT, "app", "resources", "pets")


def main(target_width: int = 832) -> int:
    if not os.path.isdir(PETS_DIR):
        print("未找到资源目录:", PETS_DIR)
        return 1
    total_before = 0
    total_after = 0
    for name in sorted(os.listdir(PETS_DIR)):
        if not name.lower().endswith(".png"):
            continue
        path = os.path.join(PETS_DIR, name)
        before = os.path.getsize(path)
        total_before += before
        image = Image.open(path).convert("RGBA")
        if image.width > target_width:
            height = round(image.height * target_width / image.width)
            image = image.resize((target_width, height), Image.LANCZOS)
        image.save(path, format="PNG", optimize=True, compress_level=9)
        after = os.path.getsize(path)
        total_after += after
        print(f"{name}: {before / 1024:.0f} KB → {after / 1024:.0f} KB "
              f"({image.width}x{image.height})")
    print(f"合计: {total_before / 1024 / 1024:.1f} MB → {total_after / 1024 / 1024:.1f} MB")
    return 0


if __name__ == "__main__":
    width = int(sys.argv[1]) if len(sys.argv) > 1 else 832
    sys.exit(main(width))
