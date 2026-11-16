# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""logo 流水线 2/6：透明镂空版 -> 圆内实心白底版。

输入  temp/logo/mouse-round-{1024,666}.png
输出  temp/logo/mouse-round-{1024,666}-white.png

把图案的镂空与圆内空隙补成不透明白色（纸面效果），圆外仍保持透明。
白色边缘做 0.8px 柔化，与红色 AA 边对齐。
"""

import argparse
import os

import cv2
import numpy as np

from logo_common import load, save

EDGE_BLUR = 0.8


def main():
    """给圆内补白底。
    """
    ap = argparse.ArgumentParser(description="补圆内白底")
    ap.add_argument("--src", default="temp/logo/mouse-round-{size}.png")
    ap.add_argument("--out-dir", default="temp/logo")
    ap.add_argument("--sizes", default="1024,666")
    args = ap.parse_args()

    for size in [int(s) for s in args.sizes.split(",")]:
        src = args.src.format(size=size)
        rgb, alpha = load(src)
        h, w = alpha.shape

        binm = (alpha >= 0.5).astype(np.uint8)
        filled = binm.copy()
        fmask = np.zeros((h + 2, w + 2), np.uint8)
        cv2.floodFill(filled, fmask, (0, 0), 1)
        disc = (binm | (filled == 0)).astype(np.float32)
        disc = cv2.GaussianBlur(disc, (0, 0), EDGE_BLUR)[..., None]

        a = alpha[..., None]
        out_a = np.clip(a + disc * (1 - a), 0, 1)
        out_rgb = (rgb * a + 255.0 * disc * (1 - a)) / np.maximum(out_a, 1e-6)

        path = os.path.join(args.out_dir, f"mouse-round-{size}-white.png")
        save(path, out_rgb, out_a[..., 0])
        print("wrote", path)


if __name__ == "__main__":
    main()
