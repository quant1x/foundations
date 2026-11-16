# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""logo 流水线 6/6：整套图统一改色。

输入  temp/logo/*.png（第 1~5 步的全部成品）
输出  temp/logo/recolored/*.png

把红色统一映射到 TARGET，并按参考图当前的红色亮度整体缩放，保留纸纹
与浮雕的明暗结构；白底、透明区和浮雕投影的中性灰不动（按饱和度加权）。
本步放在流水线最后，重复运行会再次偏移，需从原始色重新出图后再跑。
"""

import argparse
import glob
import os

import cv2
import numpy as np

from logo_common import save

TARGET = (238, 28, 37)      # #EE1C25 国旗红（RGB）
REF_FILE = "mouse-round-1024-white-seal-inner.png"   # 用来量"当前红"的基准图
REF_PERCENTILE = 75         # 取第 75 分位当作纸面主色，避开纸纹暗部
SAT_LO, SAT_HI = 12, 32     # 饱和度低于 LO 视为中性灰，高于 HI 全量改色


def paper_red(bgr, q=REF_PERCENTILE):
    """取图案红色的基准值, 按分位数统计。

    :param bgr: BGR 图
    :param q: 分位数
    :return: RGB 三元组
    """
    b, g, r = (bgr[..., i].astype(np.int16) for i in range(3))
    strong = (r - (g + b) / 2) > 90
    px = bgr[..., :3][strong].reshape(-1, 3)
    return np.percentile(px, q, axis=0)[::-1]      # -> RGB


def to_hsv(rgb):
    """RGB 转 OpenCV 的 HSV。

    :param rgb: RGB 三元组
    :return: HSV 三元组
    """
    patch = np.array([[list(rgb[::-1])]], dtype=np.uint8)
    return cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)[0, 0].astype(np.float32)


def main():
    """按目标色对整套 logo 改色。
    """
    ap = argparse.ArgumentParser(description="整套 logo 改色")
    ap.add_argument("--src-dir", default="temp/logo")
    ap.add_argument("--out-dir", default="temp/logo/recolored")
    ap.add_argument("--pattern", default="mouse-round-*.png")
    ap.add_argument("--target", default="#EE1C25")
    args = ap.parse_args()

    hexs = args.target.lstrip("#")
    target = tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))

    ref = os.path.join(args.src_dir, REF_FILE)
    cur_rgb = paper_red(cv2.imread(ref, cv2.IMREAD_UNCHANGED))
    hsv_cur = to_hsv(cur_rgb)
    hsv_tgt = to_hsv(np.array(target, np.float32))
    print(f"当前红 RGB {tuple(int(v) for v in cur_rgb)} -> 目标 {target}")

    os.makedirs(args.out_dir, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(args.src_dir, args.pattern))):
        im = cv2.imread(f, cv2.IMREAD_UNCHANGED)
        if im is None:
            print("  跳过(无法读取):", os.path.basename(f))
            continue
        rgb = im[..., :3].astype(np.float32)
        hsv = cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2HSV).astype(np.float32)

        wgt = np.clip((hsv[..., 1] - SAT_LO) / (SAT_HI - SAT_LO), 0, 1)[..., None]
        h2 = np.full_like(hsv[..., 0], hsv_tgt[0])
        s2 = np.clip(hsv[..., 1] * (hsv_tgt[1] / max(hsv_cur[1], 1e-6)), 0, 255)
        v2 = np.clip(hsv[..., 2] * (hsv_tgt[2] / max(hsv_cur[2], 1e-6)), 0, 255)

        new = cv2.cvtColor(np.dstack([h2, s2, v2]).astype(np.uint8), cv2.COLOR_HSV2BGR)
        out_rgb = rgb * (1 - wgt) + new.astype(np.float32) * wgt

        dst = os.path.join(args.out_dir, os.path.basename(f))
        save(dst, out_rgb, im[..., 3].astype(np.float32) / 255.0)
        print("  ", os.path.basename(f), "->",
              tuple(int(v) for v in paper_red(cv2.imread(dst, cv2.IMREAD_UNCHANGED))))


if __name__ == "__main__":
    main()
