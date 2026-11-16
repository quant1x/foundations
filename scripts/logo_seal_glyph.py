# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""logo 流水线 3/6：白底版 -> 开光内换成篆书「鼠」。

输入  temp/logo/mouse-round-{size}-white.png
      docs/assets/seal-shu.png            篆书字形（白底黑字，任意尺寸）
输出  temp/logo/mouse-round-{size}-white-seal.png

先拟合开光圆环，清掉环内的原美术字，再把篆书字形按内径比例放入。
"""

import argparse
import os

import numpy as np

from logo_common import fit_circle, load, load_glyph, save, scale_glyph, stamp

FILL = 0.86              # 字高占开光内径的比例
THICKEN = 1.2            # 笔画加粗半径（按 1024 基准，随尺寸缩放）
DY = 12.0                # 相对开光中心的垂直偏移（按 1024 基准）
INK_COLOR = (28, 37, 198)   # 纸红 BGR
CENTER_HINT = (530, 200)    # 开光中心的粗略位置（1024 基准）


def main():
    """在开光内换上篆书字。
    """
    ap = argparse.ArgumentParser(description="开光内换篆书字")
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
        top = int(round(cy + DY * k - gh / 2))
        stamp(rgb, glyph, left, top, INK_COLOR)

        path = os.path.join(args.out_dir, f"mouse-round-{size}-white-seal.png")
        save(path, rgb, alpha)
        print(f"wrote {path}  开光 c=({cx:.0f},{cy:.0f}) r={r:.0f} 字 {gw}x{gh}")


if __name__ == "__main__":
    main()
