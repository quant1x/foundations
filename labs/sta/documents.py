# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""票据: 系统的主数据。

一张票只描述事实 —— 票种、开票日期、价税合计、票面税率、供应商类型、用途、原件出处。
科目、税额、抵扣与否全部由规则按开票日期推导, 票据本身不携带任何会计判断。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable, List

from mpr.yaml import loads

CENT = Decimal('0.01')


def money(value) -> Decimal:
    """取金额: 统一成两位小数、四舍五入

    :param value: 任意可转 `Decimal` 的取值
    :return: 两位小数的金额
    """
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Document:
    """一张原始票据。"""
    id: str                      # 票号(或内部流水号)
    kind: str                    # 票种 id, 对应 doc_kinds.yaml
    issued: date                 # 开票/发生日期 —— 决定适用哪一版规则
    amount: Decimal              # 价税合计
    rate: Decimal                # 票面税率(0 表示不含税/无票)
    purpose: str                 # 用途: office / welfare / petty / service
    supplier: str = 'general'    # general 一般纳税人 / small 小规模
    memo: str = ''
    source: str = ''             # 原件出处(文件路径或批次号), 稽查据此调阅
    vendor: str = ''             # 供应商名称(四流一致核对用)
    contract: str = ''           # 关联合同号
    entity: str = ''                 # 所属会计主体(必填)
    business: str = ''               # 业务线/分部(终止经营标记按它挂靠)
    counterparty: str = ''           # 交易对方主体(内部交易)
    currency: str = 'CNY'            # 币种; 非 CNY 时 amount 为原币, fx_amount 同义
    event: str = 'office_purchase'   # 业务类型: 决定用哪张规则表
    cost: Decimal = Decimal('0.00')  # 销售成本(仅 sales)
    fx_amount: Decimal = Decimal('0.00')  # 原币金额(外币业务)
    fx_rate: Decimal = Decimal('0.00')    # 录入的参考汇率(原币 -> 本位币); 0 表示取汇率表
    origin: Decimal = Decimal('0.00')  # 资产原值(仅 disposal)
    accumulated: Decimal = Decimal('0.00')  # 处置时已提折旧(仅 disposal)
    source_doc: str = ''             # 关联原票据(进项转出等追溯场景)
    ratio: Decimal = Decimal('0.00')  # 转出比例
    withholding: Decimal = Decimal('0.00')  # 代扣个税(仅 payroll)

    @property
    def fingerprint(self) -> str:
        """查重指纹: 票种 + 票号 + 金额 + 开票日期

        同一张票换个文件再导入也不会重复入账。

        :return: 指纹文本
        """
        return '%s|%s|%s|%s' % (self.kind, self.id, self.amount, self.issued)

    @property
    def net(self) -> Decimal:
        """不含税金额: 价税合计按票面税率还原

        :return: 不含税金额; 票面税率为零时为价税合计本身
        """
        if self.rate <= 0:
            return self.amount
        return money(self.amount / (Decimal(1) + self.rate))

    @property
    def tax(self) -> Decimal:
        """票面税额: 价税合计减不含税金额, 保证两者相加等于票面金额

        :return: 税额
        """
        return self.amount - self.net


def document_from(item: dict, where: str = 'document') -> Document:
    """转票据: 把字段字典 (来自 YAML 或接口 JSON) 转成票据

    :param item: 字段字典
    :param where: 出处, 用在报错信息里
    :return: 票据
    :raises ValueError: 缺 `entity` 或其它必填字段
    """
    if not str(item.get('entity', '')).strip():
        raise ValueError('%s: 缺少字段 entity(会计主体)' % where)
    try:
        return Document(
            id=str(item['id']),
            kind=str(item['kind']),
            issued=item['issued'] if isinstance(item['issued'], date)
            else date.fromisoformat(str(item['issued'])),
            amount=money(item['amount']),
            rate=Decimal(str(item.get('rate', 0))),
            purpose=str(item['purpose']),
            supplier=str(item.get('supplier', 'general')),
            memo=str(item.get('memo', '')),
            source=str(item.get('source', '')),
            vendor=str(item.get('vendor', '')),
            contract=str(item.get('contract', '')),
            entity=str(item['entity']),
            business=str(item.get('business', '')),
            counterparty=str(item.get('counterparty', '')),
            currency=str(item.get('currency', 'CNY')),
            fx_amount=money(item.get('fx_amount', 0)),
            fx_rate=Decimal(str(item.get('fx_rate', 0))),
            event=str(item.get('event', 'office_purchase')),
            cost=money(item.get('cost', 0)),
            origin=money(item.get('origin', 0)),
            accumulated=money(item.get('accumulated', 0)),
            source_doc=str(item.get('source_doc', '')),
            ratio=Decimal(str(item.get('ratio', 0))),
            withholding=money(item.get('withholding', 0)),
        )
    except KeyError as e:
        raise ValueError('%s: 缺少字段 %s' % (where, e)) from e


def load_documents(path: Path) -> List[Document]:
    """读票据: 从 YAML 批次文件读票据, 现阶段代替 OCR 的输入口

    :param path: 批次文件路径
    :return: 票据列表
    :raises ValueError: 顶层不是列表或某条缺必填字段
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value
    if not isinstance(raw, list):
        raise ValueError('%s: 顶层应为列表' % path)
    return [document_from(item, '%s[%d]' % (Path(path).name, i))
            for i, item in enumerate(raw)]


def dedupe(docs: Iterable[Document]) -> List[Document]:
    """批内去重: 按查重指纹保留首次出现, 跨批去重由 `Importer` 负责

    :param docs: 票据
    :return: 去重后的票据列表
    """
    seen, out = set(), []
    for doc in docs:
        if doc.fingerprint in seen:
            continue
        seen.add(doc.fingerprint)
        out.append(doc)
    return out
