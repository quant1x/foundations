# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""logo 流水线 4/6：白底版 -> 只保留内圈（带红边、篆书鼠）。

输入  temp/logo/mouse-round-{size}-white.png
      docs/assets/seal-shu.png              篆书字形（白底黑字，任意尺寸）
输出  temp/logo/mouse-round-{size}-white-seal-inner.png

与第 3 步的区别：篆书字的位置改成与红圈内沿自动保持 GAP 像素，
另外内层补一圈均匀红环并沿其外沿圆形裁切，圈外彻底透明。
因此本步直接从白底版重做篆字，不依赖第 3 步的成品。
"""

import argparse
import os

import cv2
import numpy as np

from logo_common import fit_circle, load, load_glyph, resize_rgba, save, scale_glyph, stamp

CUT = 400.0              # 裁切半径（1024 基准）
RING_WIDTH = 12          # 补画红边的线宽
RING_INSET = 5           # 红边中心距裁切线
FILL = 0.86              # 字高占开光内径比例
THICKEN = 1.2
GAP = 2.0                # 字顶与红圈内沿的目标间隙
DY0 = 12.0               # 字顶初始下移量，仅作为迭代起点
INK_COLOR = (28, 37, 198)
CENTER_HINT = (530, 200)


def main():
    """把开光圆内涂白, 只保留内圈。
    """
    ap = argparse.ArgumentParser(description="只保留内圈")
    ap.add_argument("--src", default="temp/logo/mouse-round-{size}-white.png")
    ap.add_argument("--glyph", default="docs/assets/seal-shu.png")
    ap.add_argument("--out-dir", default="temp/logo")
    ap.add_argument("--sizes", default="1024,666")
    args = ap.parse_args()

    ink = load_glyph(args.glyph)
    for size in [int(s) for s in args.sizes.split(",")]:
        k = size / 1024.0
        rgb, alpha = load(args.src.format(size=size))
        h, w = alpha.shape

        cx, cy, r = fit_circle(alpha, (CENTER_HINT[0] * k, CENTER_HINT[1] * k),
                               r_lo=75 * k, r_hi=140 * k)
        r_in = r - 8 * k
        yy, xx = np.indices((h, w))
        rgb[(xx - cx) ** 2 + (yy - cy) ** 2 <= r_in**2] = 255

        glyph = scale_glyph(ink, 2 * r_in * FILL, thicken=THICKEN * k)
        gh, gw = glyph.shape
        left = int(round(cx - gw / 2))

        # 字顶与红圈内沿对齐到 GAP：逐列算出圈内沿高度，取最紧的一列
        ring_in = CUT * k - (RING_INSET + RING_WIDTH / 2) * k
        top = cy + DY0 * k - gh / 2
        for _ in range(4):
            gaps = []
            for i in range(gw):
                col = np.nonzero(glyph[:, i] > 0.5)[0]
                if not len(col):
                    continue
                dx = (left + i) - w / 2.0
                y_ring = h / 2.0 - np.sqrt(max(ring_in**2 - dx**2, 1.0))
                gaps.append((top + col.min()) - y_ring)
            g = min(gaps)
            if abs(g - GAP * k) < 0.5:
                break
            top += GAP * k - g
        top = int(round(top))

        stamp(rgb, glyph, left, top, INK_COLOR)

        # 内层补一圈均匀红边，再沿其外沿圆形裁切
        cv2.circle(rgb, (int(w / 2), int(h / 2)), int(round((CUT - RING_INSET) * k)),
                   INK_COLOR, int(round(RING_WIDTH * k)), lineType=cv2.LINE_AA)
        d = np.hypot(xx - w / 2.0, yy - h / 2.0)
        alpha = alpha * np.clip((CUT * k) + 0.75 - d, 0, 1)

        side = int(round(CUT * 2 * 1.024 * k))
        x0, y0 = int(round(w / 2 - side / 2)), int(round(h / 2 - side / 2))
        rgb, alpha = resize_rgba(rgb[y0:y0 + side, x0:x0 + side],
                                 alpha[y0:y0 + side, x0:x0 + side], size)

        path = os.path.join(args.out_dir, f"mouse-round-{size}-white-seal-inner.png")
        save(path, rgb, alpha)
        print(f"wrote {path}  字顶间隙 {g:.1f}px 裁切半径 {CUT * k:.0f}")


if __name__ == "__main__":
    main()
