# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

import os.path

from loguru import logger as __logger

from mpr.base import app, filesystem

__user_home = filesystem.homedir()
__user_home = os.path.expanduser(__user_home)
__logger_path = os.path.join(__user_home, ".quant1x", "logs")

_, filename, _ = app.application()
if filename == 'pythonservice':
    filename = 'quant1x'
log_file = f"{__logger_path}/{filename}.log"
__logger.add(log_file, rotation="00:00", retention="10 days")

logger = __logger

if __name__ == '__main__':
    logger.warning("test")
