# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""岗位分离与凭证审核。

财务内控的底线: 制单与审核不能是同一人, 未经审核的凭证不得入账。
系统自动生成的凭证(折旧、结转、计提)走 system 通道, 免审 —— 但仍然留 maker/checker 字段,
审计时可以区分"人做的"和"系统做的"。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Dict, List

from .audit_log import AuditLog, require
from .ledger import Ledger, LedgerError, Voucher

SYSTEM = 'system'


class ControlError(ValueError):
    """内控拒绝: 岗位未分离、越权审核、未审核入账。"""


@dataclass(frozen=True)
class Draft:
    voucher: Voucher
    maker: str
    status: str            # draft | approved
    checker: str = ''
    approved_at: str = ''


class Workflow:
    """人工凭证的提交-审核-入账流程。"""

    def __init__(self, ledger: Ledger, log: AuditLog | None = None):
        """构造: 绑上账簿与操作日志

        :param ledger: 账簿
        :param log: 操作日志; `None` 表示不记日志
        """
        self.ledger = ledger
        self.log = log
        self._drafts: Dict[str, Draft] = {}

    # --- 提交 ---------------------------------------------------------------
    def submit(self, voucher: Voucher, maker: str, role: str = 'maker') -> Draft:
        """提交: 登记为草稿, 系统凭证与借贷不平的凭证一律拒绝

        :param voucher: 凭证
        :param maker: 制单人
        :param role: 角色
        :return: 草稿
        :raises ControlError: 系统凭证 / 已在流程中 / 借贷不平
        """
        require(role, 'submit')
        if maker == SYSTEM:
            raise ControlError('系统凭证不需要走人工审核流程')
        if voucher.no in self._drafts:
            raise ControlError('凭证 %s 已在流程中' % voucher.no)
        if not voucher.balanced:
            raise ControlError('凭证 %s 借贷不平, 不能提交' % voucher.no)
        draft = Draft(voucher=voucher, maker=maker, status='draft')
        self._drafts[voucher.no] = draft
        if self.log:
            self.log.record(maker, role, 'submit', voucher.no, voucher.memo)
        return draft

    # --- 审核 ---------------------------------------------------------------
    def approve(self, no: str, checker: str, role: str = 'checker') -> Draft:
        """审核: 制单与审核不得同一人, 且只能审核草稿

        :param no: 凭证号
        :param checker: 审核人
        :param role: 角色
        :return: 审核后的草稿
        :raises ControlError: 不在流程中 / 已审核过 / 制单与审核同一人
        """
        require(role, 'approve')
        draft = self._get(no)
        if draft.status != 'draft':
            raise ControlError('凭证 %s 当前状态 %s, 不能重复审核' % (no, draft.status))
        if checker == draft.maker:
            raise ControlError('制单与审核不得为同一人: %s' % checker)
        approved = replace(draft, status='approved', checker=checker,
                           approved_at=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        self._drafts[no] = approved
        if self.log:
            self.log.record(checker, role, 'approve', no)
        return approved

    def reject(self, no: str, checker: str, reason: str, role: str = 'checker') -> Draft:
        """退回: 制单与审核不得同一人, 退回后移出流程

        :param no: 凭证号
        :param checker: 审核人
        :param reason: 退回原因
        :param role: 角色
        :return: 带退回状态的草稿
        :raises ControlError: 不在流程中 / 制单与审核同一人
        """
        require(role, 'reject')
        draft = self._get(no)
        if checker == draft.maker:
            raise ControlError('制单与审核不得为同一人: %s' % checker)
        self._drafts.pop(no)
        return replace(draft, status='rejected:%s' % reason, checker=checker)

    # --- 入账 ---------------------------------------------------------------
    def post(self, no: str, actor: str = '', role: str = 'bookkeeper') -> Voucher:
        """入账: 只有已审核的凭证能入账

        :param no: 凭证号
        :param actor: 记账人
        :param role: 角色
        :return: 已入账的凭证
        :raises ControlError: 不在流程中 / 未经审核
        """
        require(role, 'post')
        draft = self._get(no)
        if draft.status != 'approved':
            raise ControlError('凭证 %s 未经审核, 不得入账' % no)
        self.ledger.post(replace(draft.voucher, maker=draft.maker, checker=draft.checker))
        self._drafts.pop(no)
        if self.log:
            self.log.record(actor or role, role, 'post', no)
        return draft.voucher

    def pending(self) -> List[Draft]:
        """列待办: 还没审核通过的草稿

        :return: 草稿列表
        """
        return [d for d in self._drafts.values() if d.status != 'approved']

    def _get(self, no: str) -> Draft:
        """取草稿: 按凭证号取流程中的草稿

        :param no: 凭证号
        :return: 草稿
        :raises ControlError: 不在流程中
        """
        if no not in self._drafts:
            raise ControlError('凭证 %s 不在流程中' % no)
        return self._drafts[no]


def post_system(ledger: Ledger, voucher: Voucher) -> None:
    """系统入账: 直接入账, `maker` / `checker` 记为 `system`, 与人工凭证可区分

    :param ledger: 账簿
    :param voucher: 凭证
    :raises ControlError: 账簿拒收
    """
    try:
        ledger.post(voucher)
    except LedgerError as e:
        raise ControlError(str(e)) from e
