# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""logo 流水线 1/6：原始生成图 -> 透明镂空版。

输入  docs/assets/new-red-page-mouse.png     带「元宝AI生成」水印的 1536×1536 原图
输出  temp/logo/mouse-round-{1024,666}.png    圆外透明、镂空处也透明

做三件事：抹掉右下角水印、裁到图案外接框并补成正方形、用红色强度反算 alpha。
"""

import argparse
import os

import cv2
import numpy as np

from logo_common import resize_rgba, save

# 水印位于 1536 图右下角的纯背景区，与图案不重叠；换图后需重新量这一块
WATERMARK_XY = (1350, 1392)
PAD = 0.012          # 四周留白比例
ALPHA_LO = 12.0      # 红色强度低于此值视为背景
ALPHA_SPAN = 45.0    # 边缘过渡带宽度


def main():
    """原图转透明镂空 logo。
    """
    ap = argparse.ArgumentParser(description="原始图 -> 透明镂空 logo")
    ap.add_argument("--src", default="docs/assets/new-red-page-mouse.png")
    ap.add_argument("--out-dir", default="temp/logo")
    ap.add_argument("--sizes", default="1024,666")
    args = ap.parse_args()

    im = cv2.imread(args.src, cv2.IMREAD_COLOR)
    if im is None:
        raise FileNotFoundError(args.src)
    im[WATERMARK_XY[1]:, WATERMARK_XY[0]:] = 255

    b, g, r = (im[..., i].astype(np.float32) for i in range(3))
    alpha = np.clip((r - (g + b) / 2.0 - ALPHA_LO) / ALPHA_SPAN, 0.0, 1.0)

    ys, xs = np.nonzero(alpha > 0.02)
    side = max(xs.max() - xs.min(), ys.max() - ys.min()) + 1
    side += int(round(side * PAD)) * 2
    cx, cy = (xs.min() + xs.max() + 1) // 2, (ys.min() + ys.max() + 1) // 2
    sx, sy = cx - side // 2, cy - side // 2

    bgra = np.dstack([im, (alpha * 255).astype(np.uint8)])
    M = np.array([[1, 0, -sx], [0, 1, -sy]], dtype=np.float32)
    bgra = cv2.warpAffine(bgra, M, (int(side), int(side)), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255, 0))

    rgb = bgra[..., :3].astype(np.float32)
    a = bgra[..., 3].astype(np.float32) / 255.0
    for size in [int(s) for s in args.sizes.split(",")]:
        out_rgb, out_a = resize_rgba(rgb, a, size)
        path = os.path.join(args.out_dir, f"mouse-round-{size}.png")
        save(path, out_rgb, out_a)
        print("wrote", path)


if __name__ == "__main__":
    main()
