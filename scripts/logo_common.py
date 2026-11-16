# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""logo 生成流水线共用的图像工具。

本文件不单独运行，供 logo_*.py 各阶段脚本导入。
"""

import os

import cv2
import numpy as np


def load(path):
    """读取 RGBA 图，返回 (BGR float32, alpha float32 0..1)。

    :param path: 图片路径
    :return: (BGR 图, alpha); 无 alpha 通道时按全不透明处理
    """
    im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if im is None:
        raise FileNotFoundError(path)
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    if im.shape[2] == 3:
        alpha = np.full(im.shape[:2], 255.0, np.float32)
    else:
        alpha = im[..., 3].astype(np.float32)
    return im[..., :3].astype(np.float32), alpha / 255.0


def save(path, rgb, alpha):
    """按预乘 alpha 写 PNG，避免缩放后边缘发灰。目录不存在时自动创建。

    :param path: 目标路径
    :param rgb: BGR 图
    :param alpha: 0..1 的不透明度
    """
    a = np.clip(alpha, 0, 1)
    q = np.dstack([np.clip(rgb, 0, 255), a * 255]).round().astype(np.uint8)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if not cv2.imwrite(path, q):
        raise OSError(f"写入失败: {path}")


def resize_rgba(rgb, alpha, size):
    """预乘 alpha 后缩放到正方形尺寸，再还原。

    :param rgb: BGR 图
    :param alpha: 0..1 的不透明度
    :param size: 目标边长
    :return: (缩放后的 BGR 图, alpha)
    """
    f = np.dstack([rgb / 255.0, np.clip(alpha, 0, 1)])
    pre = np.dstack([f[..., :3] * f[..., 3:4], f[..., 3:4]])
    pre = cv2.resize(pre, (size, size), interpolation=cv2.INTER_AREA)
    a2 = np.clip(pre[..., 3:4], 0, 1)
    out = np.divide(pre[..., :3], np.maximum(a2, 1e-6))
    return np.clip(out, 0, 1) * 255.0, a2[..., 0]


def red_mask(bgr, thresh=60):
    """红色墨迹掩膜，用于提取图案本体。

    :param bgr: BGR 图
    :param thresh: 红分量高出绿蓝均值的阈值
    :return: 0/1 掩膜
    """
    b, g, r = (bgr[..., i].astype(np.int16) for i in range(3))
    return (((r - (g + b) / 2) > thresh)).astype(np.uint8)


def fit_circle(alpha, hint, r_lo: float = 75, r_hi: float = 140, iters=4):
    """最小二乘拟合开光圆环，返回 (cx, cy, r)。

    :param alpha: 0..1 的不透明度
    :param hint: 圆心初值
    :param r_lo: 首轮半径下限
    :param r_hi: 首轮半径上限
    :param iters: 迭代次数
    :return: (cx, cy, r)
    """
    ys, xs = np.nonzero(alpha > 0.5)
    cx, cy = hint

    def kasa(x, y):
        """Kåsa 圆拟合: 解线性最小二乘得圆心与半径。

        :param x: 样本点 x
        :param y: 样本点 y
        :return: (cx, cy, r)
        """
        A = np.c_[2 * x, 2 * y, np.ones(len(x))]
        sol, *_ = np.linalg.lstsq(A, x**2 + y**2, rcond=None)
        c0, c1 = sol[0], sol[1]
        return c0, c1, np.sqrt(sol[2] + c0**2 + c1**2)

    r = 0.0
    for i in range(iters):
        d = np.hypot(xs - cx, ys - cy)
        lo, hi = (r_lo, r_hi) if i == 0 else (r - 8, r + 8)
        sel = (d > lo) & (d < hi)
        cx, cy, r = kasa(xs[sel].astype(float), ys[sel].astype(float))
    return cx, cy, float(r)


def load_glyph(path, dark_base=250.0, span=190.0, thresh=0.15):
    """读取白底黑字的篆书图，返回 (ink 0..1, 墨迹外接框)。

    :param path: 图片路径
    :param dark_base: 视为全黑的灰度值
    :param span: 灰度跨度, 决定墨迹浓度的换算
    :param thresh: 判定有墨迹的阈值
    :return: 裁到墨迹外接框的墨迹浓度图
    """
    src = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if src is None:
        raise FileNotFoundError(path)
    ink = np.clip((dark_base - src.astype(np.float32)) / span, 0, 1)
    ys, xs = np.nonzero(ink > thresh)
    if not len(xs):
        raise ValueError(f"{path} 里没有找到墨迹")
    return ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def scale_glyph(ink, height, thicken=0.0, blur=0.7):
    """按指定高度等比缩放，并可选加粗笔画。

    :param ink: 墨迹浓度图
    :param height: 目标高度
    :param thicken: 加粗半径; 为 0 不加粗
    :param blur: 加粗后的高斯半径
    :return: 缩放后的墨迹浓度图
    """
    gh = int(round(height))
    gw = int(round(ink.shape[1] * height / ink.shape[0]))
    crop = cv2.resize(ink, (gw, gh), interpolation=cv2.INTER_AREA)
    if thicken > 0:
        hard = (crop > 0.5).astype(np.uint8)
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(thicken * 2) + 1,) * 2)
        crop = cv2.GaussianBlur(cv2.dilate(hard, k).astype(np.float32), (0, 0), blur)
    return crop


def stamp(rgb, glyph, left, top, color):
    """把字形按颜色盖到图上，left/top 为左上角整数坐标。

    :param rgb: 目标 BGR 图, 就地改写
    :param glyph: 墨迹浓度图
    :param left: 左上角 x
    :param top: 左上角 y
    :param color: 墨色
    :return: 改写后的图
    """
    gh, gw = glyph.shape
    region = rgb[top:top + gh, left:left + gw]
    a = glyph[..., None]
    rgb[top:top + gh, left:left + gw] = np.array(color, np.float32) * a + region * (1 - a)
    return rgb
