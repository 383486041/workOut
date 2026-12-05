# -*- coding: utf-8 -*-
"""把主题截图合成为带交叉淡入淡出的演示 GIF（用于 README / 官网）。

用法::

    python tools/make_gif.py [输出路径] [宽度]
"""
from __future__ import annotations

import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "docs", "assets")
SOURCES = ["popup-aurora.png", "popup-sunset.png", "popup-midnight.png", "popup-forest.png"]
HOLD_MS = 1400      # 每张图停留
FADE_STEPS = 5      # 交叉淡入步数
FADE_MS = 90


def main(out_path: str, width: int = 860) -> int:
    images = []
    for name in SOURCES:
        path = os.path.join(ASSETS, name)
        if not os.path.exists(path):
            print("缺少截图:", path)
            return 1
        image = Image.open(path).convert("RGB")
        height = round(image.height * width / image.width)
        images.append(image.resize((width, height), Image.LANCZOS))

    frames = []
    durations = []
    for index, image in enumerate(images):
        nxt = images[(index + 1) % len(images)]
        frames.append(image)
        durations.append(HOLD_MS)
        for step in range(1, FADE_STEPS + 1):
            alpha = step / (FADE_STEPS + 1)
            frames.append(Image.blend(image, nxt, alpha))
            durations.append(FADE_MS)

    frames[0].save(
        out_path,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    size = os.path.getsize(out_path) / 1024
    print(f"已生成 {out_path} ({frames[0].width}x{frames[0].height}, {len(frames)} 帧, {size:.0f} KB)")
    return 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ASSETS, "demo.gif")
    target_width = int(sys.argv[2]) if len(sys.argv) > 2 else 860
    sys.exit(main(target, target_width))
