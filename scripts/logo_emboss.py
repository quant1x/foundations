# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""logo 流水线 5/6：内圈版 -> 轻微浮雕。

输入  temp/logo/mouse-round-{size}-white-seal-inner.png
输出  temp/logo/mouse-round-{size}-white-seal-inner-relief.png

把红色墨迹当作高度图做法线打光（光源在左上），笔画边缘形成一圈柔和的
高光与投影，另给整个圆盘一点球面隆起。幅度刻意压低，只求隐约可辨。
"""

import argparse
import os

import cv2
import numpy as np

from logo_common import load, save

SIGMA = 3.2        # 斜面宽度基准（1024 下的像素），随尺寸等比缩放
SLOPE = 7.0        # 高度图坡度放大倍数
STRENGTH = 0.275   # 明暗系数，0.275 约等于 ±13.5%
DOME = 0.35        # 圆盘整体隆起
SPEC = 30.0        # 转角高光强度
LIGHT = (-0.48, -0.60, 0.64)


def main():
    """给 logo 加轻微浮雕。
    """
    ap = argparse.ArgumentParser(description="加轻微浮雕")
    ap.add_argument("--src", default="temp/logo/mouse-round-{size}-white-seal-inner.png")
    ap.add_argument("--out-dir", default="temp/logo")
    ap.add_argument("--sizes", default="1024,666")
    args = ap.parse_args()

    lx, ly, lz = np.array(LIGHT) / np.linalg.norm(LIGHT)
    for size in [int(s) for s in args.sizes.split(",")]:
        rgb, alpha = load(args.src.format(size=size))
        h, w = alpha.shape
        k = w / 1024.0

        b, g, r = (rgb[..., i] for i in range(3))
        ink = np.clip((r - (g + b) / 2 - 20) / 90, 0, 1)
        height = cv2.GaussianBlur(ink, (0, 0), SIGMA * k)

        yy, xx = np.indices((h, w))
        d = np.hypot(xx - (w - 1) / 2, yy - (h - 1) / 2)
        r_disc = np.percentile(d[alpha > 0.5], 99.5)
        dome = np.clip(1.0 - (d / r_disc) ** 2, 0, 1) * (alpha > 0.5)
        height = height + dome * DOME

        gy, gx = np.gradient(height)
        nx, ny, nz = -gx * SLOPE, -gy * SLOPE, np.ones_like(height)
        norm = np.sqrt(nx**2 + ny**2 + nz**2)
        diffuse = np.clip(nx / norm * lx + ny / norm * ly + nz / norm * lz, 0, 1)

        effect = (diffuse - lz) / max(1 - lz, 1e-6)
        factor = np.clip(1 + STRENGTH * effect, 0.55, 1.45)
        out = np.clip(rgb * factor[..., None], 0, 255)
        spec = np.clip(effect, 0, 1) ** 3 * SPEC
        out = np.clip(out + spec[..., None], 0, 255)
        out = np.where(alpha[..., None] > 0, out, rgb)

        path = os.path.join(args.out_dir, f"mouse-round-{size}-white-seal-inner-relief.png")
        save(path, out, alpha)
        print("wrote", path)


if __name__ == "__main__":
    main()
