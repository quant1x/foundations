# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""权限矩阵与操作日志。

- 权限: 角色决定能做什么(制单/审核/记账), 越权在入口就被拒, 不靠 UI 隐藏按钮。
- 日志: 只追加, 每条带前一条的哈希, 形成哈希链 —— 事后改任何一条, 链路都对不上。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Sequence


class PermissionError_(ValueError):
    """越权或日志被篡改。"""


# 角色 → 允许的动作
ROLES: Dict[str, set] = {
    'maker': {'submit', 'view'},
    'checker': {'approve', 'reject', 'view'},
    'bookkeeper': {'post', 'import', 'view'},
    'admin': {'submit', 'approve', 'reject', 'post', 'import', 'correct', 'view'},
}


def require(role: str, action: str) -> None:
    if role not in ROLES:
        raise PermissionError_('未知角色: %s' % role)
    if action not in ROLES[role]:
        raise PermissionError_('角色 %s 无权执行 %s' % (role, action))


@dataclass(frozen=True)
class LogEntry:
    seq: int
    ts: str
    actor: str
    role: str
    action: str
    target: str
    detail: str
    prev: str
    digest: str

    def compute(self) -> str:
        raw = '|'.join([str(self.seq), self.ts, self.actor, self.role, self.action,
                        self.target, self.detail, self.prev])
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]


class AuditLog:
    """哈希链操作日志; 支持落盘与校验。"""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else None
        self.entries: List[LogEntry] = []
        if self.path and self.path.exists():
            self._load()

    def _load(self) -> None:
        path = self.path
        if path is None:
            return
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                self.entries.append(LogEntry(**json.loads(line)))

    def record(self, actor: str, role: str, action: str, target: str, detail: str = '') -> LogEntry:
        prev = self.entries[-1].digest if self.entries else '0' * 16
        entry = LogEntry(seq=len(self.entries) + 1,
                         ts=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                         actor=actor, role=role, action=action, target=target,
                         detail=detail, prev=prev, digest='')
        entry = LogEntry(**{**asdict(entry), 'digest': entry.compute()})
        self.entries.append(entry)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open('a', encoding='utf-8') as f:
                f.write(json.dumps(asdict(entry), ensure_ascii=False) + '\n')
        return entry

    def verify(self, entries: Sequence[LogEntry] | None = None) -> List[str]:
        """校验哈希链; 返回问题清单, 空表示完好。"""
        rows = list(entries if entries is not None else self.entries)
        problems = []
        prev = '0' * 16
        for i, e in enumerate(rows, 1):
            if e.seq != i:
                problems.append('第 %d 条序号断裂: %s' % (i, e.seq))
            if e.prev != prev:
                problems.append('第 %d 条前序哈希不匹配' % i)
            if e.digest != e.compute():
                problems.append('第 %d 条内容与摘要不符' % i)
            prev = e.digest
        return problems
