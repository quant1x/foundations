# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""SQLite 持久化。

存三样东西: 票据、凭证(含分录)、账套状态(期间锁与外币头寸)。契约(YAML)不入库 ——
契约是版本化配置, 应该跟代码一起走 Git, 放进数据库反而失去可审性。

金额一律以字符串存 TEXT: SQLite 的 REAL 是二进制浮点, 账上不能用。
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Iterable, List, Sequence

from .documents import Document, money
from .ledger import Ledger, Line, Voucher

SCHEMA = """
CREATE TABLE IF NOT EXISTS entities (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, region TEXT NOT NULL, capital TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'CNY', jurisdiction TEXT NOT NULL DEFAULT 'CN',
    management_currency TEXT NOT NULL DEFAULT '',
    listed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS documents (
    entity TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY (entity, id));
CREATE TABLE IF NOT EXISTS vouchers (
    entity TEXT NOT NULL, no TEXT NOT NULL, doc_id TEXT NOT NULL, date TEXT NOT NULL,
    memo TEXT NOT NULL, lines TEXT NOT NULL, source TEXT NOT NULL,
    maker TEXT NOT NULL, checker TEXT NOT NULL,
    PRIMARY KEY (entity, no));
CREATE TABLE IF NOT EXISTS periods (
    entity TEXT NOT NULL, year INTEGER NOT NULL, month INTEGER NOT NULL,
    PRIMARY KEY (entity, year, month));
CREATE TABLE IF NOT EXISTS ledger_state (
    entity TEXT PRIMARY KEY, version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS fx_positions (
    entity TEXT NOT NULL, account TEXT NOT NULL, currency TEXT NOT NULL,
    fx_amount TEXT NOT NULL, cny_amount TEXT NOT NULL, since TEXT,
    PRIMARY KEY (entity, account, currency));
"""


class StoreConflict(ValueError):
    """账套已被其他连接修改, 本次写入基于过期版本。"""


def _d(value) -> str:
    """格式化金额: 走 `money` 后转字符串, 以 TEXT 落库

    :param value: 金额
    :return: 两位小数的字符串
    """
    return str(money(value))


class Store:
    def __init__(self, path: Path | str):
        """打开库: 建表、补列并打开 WAL

        多进程或多线程共用一个库时, WAL 允许并发读, `busy_timeout` 让瞬时锁冲突等一会儿再说。

        :param path: 库文件路径
        """
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        # 多进程/多线程共用同一库: WAL 允许并发读, busy_timeout 避免瞬时锁冲突直接失败
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.execute('PRAGMA busy_timeout=5000')
        self.conn.execute('PRAGMA synchronous=NORMAL')
        self.conn.executescript(SCHEMA)
        columns = {row[1] for row in self.conn.execute('PRAGMA table_info(entities)')}
        if 'currency' not in columns:                 # 旧库补列, 默认人民币
            self.conn.execute("ALTER TABLE entities ADD COLUMN currency TEXT NOT NULL DEFAULT 'CNY'")
        if 'jurisdiction' not in columns:
            self.conn.execute("ALTER TABLE entities ADD COLUMN jurisdiction TEXT NOT NULL DEFAULT 'CN'")
        if 'management_currency' not in columns:
            self.conn.execute("ALTER TABLE entities ADD COLUMN management_currency TEXT NOT NULL DEFAULT ''")
        if 'listed' not in columns:
            self.conn.execute('ALTER TABLE entities ADD COLUMN listed INTEGER NOT NULL DEFAULT 0')
        self.conn.commit()

    # --- 主体 ---------------------------------------------------------------
    def save_entities(self, entities: Iterable) -> None:
        """存主体: 覆盖写入全部主体

        :param entities: 主体列表
        """
        with self.conn:
            for e in entities:
                self.conn.execute('REPLACE INTO entities VALUES (?,?,?,?,?,?,?,?)',
                                  (e.id, e.name, e.region, _d(e.capital),
                                   e.currency, e.jurisdiction, e.management_currency,
                                   1 if e.listed else 0))

    def load_entities(self):
        """读主体: 按代号排序取出全部主体

        :return: 主体列表
        """
        from .multi import Entity
        rows = self.conn.execute(
            'SELECT id,name,region,capital,currency,jurisdiction,management_currency,listed '
            'FROM entities ORDER BY id').fetchall()
        return [Entity(id=r[0], name=r[1], region=r[2], capital=money(r[3]),
                       jurisdiction=r[5], management_currency=r[6],
                       listed=bool(r[7])) for r in rows]

    # --- 票据 ---------------------------------------------------------------
    def save_documents(self, entity_id: str, docs: Sequence[Document]) -> None:
        """存票据: 一次事务写入该主体的全部票据

        :param entity_id: 主体代号
        :param docs: 票据
        """
        with self.conn:
            self._write_documents(entity_id, docs)

    def _write_documents(self, entity_id: str, docs: Sequence[Document]) -> None:
        """写票据行: 金额转字符串, 其余字段按 JSON 落库

        :param entity_id: 主体代号
        :param docs: 票据
        """
        for doc in docs:
            payload = asdict(doc)
            payload['issued'] = doc.issued.isoformat()
            payload['amount'] = _d(doc.amount)
            payload['cost'] = _d(doc.cost)
            payload['withholding'] = _d(doc.withholding)
            payload['origin'] = _d(doc.origin)
            payload['accumulated'] = _d(doc.accumulated)
            payload['fx_amount'] = _d(doc.fx_amount)
            payload['ratio'] = str(doc.ratio)
            self.conn.execute('REPLACE INTO documents VALUES (?,?,?)',
                              (entity_id, doc.id,
                               json.dumps(payload, ensure_ascii=False, default=str)))

    def load_documents(self, entity_id: str) -> List[Document]:
        """读票据: 按代号排序取出该主体的票据, 金额还原成 `Decimal`

        :param entity_id: 主体代号
        :return: 票据列表
        """
        rows = self.conn.execute('SELECT payload FROM documents WHERE entity=? ORDER BY id',
                                 (entity_id,)).fetchall()
        docs = []
        for (payload,) in rows:
            raw = json.loads(payload)
            raw['issued'] = date.fromisoformat(raw['issued'])
            for field in ('amount', 'cost', 'withholding', 'origin', 'accumulated',
                          'fx_amount', 'rate'):
                raw[field] = Decimal(raw[field])
            raw['ratio'] = Decimal(raw['ratio'])
            docs.append(Document(**raw))
        return docs

    # --- 账套 ---------------------------------------------------------------
    def save_ledger(self, entity_id: str, ledger: Ledger) -> None:
        """存账套: 一次事务写入凭证、期间锁与外币头寸

        :param entity_id: 主体代号
        :param ledger: 账簿
        :raises StoreConflict: 账簿版本与库中不一致
        """
        with self.conn:
            self._write_ledger(entity_id, ledger)

    def save_import(self, entity_id: str, ledger: Ledger,
                    docs: Sequence[Document]) -> None:
        """存导入: 票据与凭证同一次提交

        不允许出现「票存了、账没存」的半截状态。

        :param entity_id: 主体代号
        :param ledger: 账簿
        :param docs: 票据
        :raises StoreConflict: 账簿版本与库中不一致
        """
        with self.conn:
            self._write_documents(entity_id, docs)
            self._write_ledger(entity_id, ledger)

    def has_data(self) -> bool:
        """判有账: 库里是否已有凭证

        :return: 已有凭证为 `True`
        """
        return self.conn.execute('SELECT COUNT(*) FROM vouchers').fetchone()[0] > 0

    def version_of(self, entity_id: str) -> int:
        """取版本: 该主体账套的版本号

        :param entity_id: 主体代号
        :return: 版本号; 没写过为 0
        """
        row = self.conn.execute('SELECT version FROM ledger_state WHERE entity=?',
                                (entity_id,)).fetchone()
        return int(row[0]) if row else 0

    def _write_ledger(self, entity_id: str, ledger: Ledger) -> None:
        """写账套: 按 `doc_id` 做增量同步, 并刷新期间锁、外币头寸与版本号

        逐票录入时每存一次只写新凭证, 不再全表删除重插。

        :param entity_id: 主体代号
        :param ledger: 账簿, 成功后版本号加一
        :raises StoreConflict: 账簿版本与库中不一致
        """
        current = self.version_of(entity_id)
        if ledger.version != current:
            raise StoreConflict('%s 账套版本 %d 与库中 %d 不一致, 请重新加载后再写'
                                % (entity_id, ledger.version, current))
        # 按 doc_id 做增量同步: 逐票录入时每存一次只写新凭证, 不再全表删除重插
        existing = {row[0]: row[1:] for row in self.conn.execute(
            'SELECT doc_id,no,date,memo,lines,source,maker,checker FROM vouchers '
            'WHERE entity=?', (entity_id,))}
        incoming = set()
        for v in ledger.vouchers:
            incoming.add(v.doc_id)
            lines = [{'account': l.account, 'amount': _d(l.amount), 'sub': l.sub,
                      'jurisdiction': l.jurisdiction, 'aux': list(l.aux)}
                     for l in v.lines]
            row = (v.no, v.date.isoformat(), v.memo, json.dumps(lines, ensure_ascii=False),
                   v.source, v.maker, v.checker)
            if existing.get(v.doc_id) == row:
                continue                     # 内容未变, 不重写
            self.conn.execute('REPLACE INTO vouchers VALUES (?,?,?,?,?,?,?,?,?)',
                              (entity_id, v.no, v.doc_id, v.date.isoformat(), v.memo,
                               row[3], v.source, v.maker, v.checker))
        for doc_id in existing.keys() - incoming:
            self.conn.execute('DELETE FROM vouchers WHERE entity=? AND doc_id=?',
                              (entity_id, doc_id))
        self.conn.execute('DELETE FROM periods WHERE entity=?', (entity_id,))
        for year, month in sorted(ledger.closed):
            self.conn.execute('REPLACE INTO periods VALUES (?,?,?)', (entity_id, year, month))
        self.conn.execute('DELETE FROM fx_positions WHERE entity=?', (entity_id,))
        for (account, currency), (fx_amount, cny_amount, since) in ledger.fx_positions.items():
            self.conn.execute('REPLACE INTO fx_positions VALUES (?,?,?,?,?,?)',
                              (entity_id, account, currency, str(fx_amount), str(cny_amount),
                               since.isoformat() if since else None))
        self.conn.execute('REPLACE INTO ledger_state VALUES (?,?)', (entity_id, current + 1))
        ledger.version = current + 1

    def load_ledger(self, entity_id: str) -> Ledger:
        """读账套: 还原凭证、期间锁、外币头寸与版本号

        :param entity_id: 主体代号
        :return: 账簿
        """
        ledger = Ledger()
        ledger.version = self.version_of(entity_id)
        for no, doc_id, day, memo, lines, source, maker, checker in self.conn.execute(
                'SELECT no,doc_id,date,memo,lines,source,maker,checker FROM vouchers '
                'WHERE entity=? ORDER BY date, no', (entity_id,)):
            parsed = tuple(Line(r['account'], Decimal(r['amount']), r['sub'],
                                jurisdiction=r.get('jurisdiction', ''),
                                aux=tuple(r.get('aux') or ()))
                           for r in json.loads(lines))
            ledger.vouchers.append(Voucher(no=no, doc_id=doc_id, date=date.fromisoformat(day),
                                           memo=memo, lines=parsed, source=source,
                                           maker=maker, checker=checker))
            ledger._posted_docs[doc_id] = no
        for year, month in self.conn.execute(
                'SELECT year,month FROM periods WHERE entity=?', (entity_id,)):
            ledger.closed.add((year, month))
        for account, currency, fx_amount, cny_amount, since in self.conn.execute(
                'SELECT account,currency,fx_amount,cny_amount,since FROM fx_positions '
                'WHERE entity=?', (entity_id,)):
            ledger.fx_positions[(account, currency)] = (
                Decimal(fx_amount), Decimal(cny_amount),
                date.fromisoformat(since) if since else None)
        return ledger

    def close(self) -> None:
        """关库: 断开连接
        """
        self.conn.close()


def main() -> int:
    """演示: 建账 → 存盘 → 重载 → 比对

    :return: 退出码
    """
    from .contracts import Book
    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook

    book = Book.load()
    docs = load_documents(FIXTURE)
    entities = load_entities()
    ledgers = build_ledgers(book, RuleBook.load(), docs, load_flows(), entities, fx=FxBook.load())

    path = Path(__file__).parent / 'data' / 'sta.db'
    for suffix in ('', '-wal', '-shm'):
        file = Path(str(path) + suffix)
        if file.exists():
            file.unlink()
    store = Store(path)
    store.save_entities(entities)
    for entity in entities:
        store.save_documents(entity.id, [d for d in docs if d.entity == entity.id])
        store.save_ledger(entity.id, ledgers[entity.id])
    print('已写入', path)

    for entity in entities:
        loaded = store.load_ledger(entity.id)
        same = loaded.digest() == ledgers[entity.id].digest()
        print('%s 重载凭证 %d 张, 与原账一致: %s' % (entity.id, len(loaded.vouchers), same))
    store.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
