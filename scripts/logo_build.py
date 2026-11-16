# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""logo 流水线总入口：按顺序跑完 1~6 步。

    python scripts/logo_build.py
    python scripts/logo_build.py --out-dir output/logo --src docs/assets/new-red-page-mouse.png

各步的常量（颜色、半径、字高、浮雕强度等）写在对应脚本顶部，改完重跑即可。
"""

import argparse
import os
import subprocess
import sys

STEPS = [
    ("logo_prepare.py", ["--src", "{src}"]),
    ("logo_white_disc.py", ["--src", "{out}/mouse-round-{{size}}.png"]),
    ("logo_seal_glyph.py", ["--src", "{out}/mouse-round-{{size}}-white.png",
                            "--glyph", "{glyph}"]),
    ("logo_inner_circle.py", ["--src", "{out}/mouse-round-{{size}}-white.png",
                              "--glyph", "{glyph}"]),
    ("logo_emboss.py", ["--src", "{out}/mouse-round-{{size}}-white-seal-inner.png"]),
    ("logo_recolor.py", ["--src-dir", "{out}", "--out-dir", "{out}/recolored"]),
]


def main():
    """按 STEPS 依次调用各处理脚本, 出全套 logo。
    """
    ap = argparse.ArgumentParser(description="logo 全流程")
    ap.add_argument("--out-dir", default="temp/logo")
    ap.add_argument("--src", default="docs/assets/new-red-page-mouse.png")
    ap.add_argument("--glyph", default="docs/assets/seal-shu.png")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    for name, extra in STEPS:
        cmd = [sys.executable, os.path.join(here, name), "--out-dir", args.out_dir]
        cmd += [e.format(out=args.out_dir, src=args.src, glyph=args.glyph) for e in extra]
        print("\n>", name, *cmd[2:])
        subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
