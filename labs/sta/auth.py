# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""身份与账套级权限。

- 身份来自 `Authorization: Bearer <token>`, 服务端只存 token 的 sha256 —— 客户端不能再
  靠自定义头自称是谁; 角色也从用户表取, 不信请求头。
- 账套级范围: 用户绑定可访问的主体, 空表示全部; 越界访问在读接口同样拦截。
- 用户表落在 `data/auth/users.yaml`(已被 .gitignore 排除), 由本模块的命令行写入哈希。
"""

from __future__ import annotations

import argparse
import hashlib
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

import yaml

AUTH_PATH = Path(__file__).parent / 'data' / 'auth' / 'users.yaml'


class AuthError(ValueError):
    """认证失败或越权。"""

    def __init__(self, status: int, message: str):
        """构造: 带上 HTTP 状态码与消息

        :param status: HTTP 状态码
        :param message: 错误消息
        """
        super().__init__(message)
        self.status = status
        self.message = message


def digest(token: str) -> str:
    """算摘要: token 的 sha256, 用户表只存这个

    :param token: 明文 token
    :return: 十六进制摘要
    """
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


@dataclass(frozen=True)
class User:
    id: str
    name: str
    role: str
    entities: tuple[str, ...]      # 空表示全部主体
    token_sha256: str


class Auth:
    def __init__(self, users: Sequence[User]):
        """构造: 按 token 摘要建索引

        :param users: 用户列表
        """
        self.users = list(users)
        self._by_token: Dict[str, User] = {u.token_sha256: u for u in self.users}

    @classmethod
    def load(cls, path: Path | None = None) -> Auth | None:
        """读用户表: 文件不存在时返回 `None`, 表示未启用认证

        :param path: 用户表路径; `None` 表示取默认路径
        :return: 认证对象; 用户表不存在时为 `None`
        """
        file = Path(path or AUTH_PATH)
        if not file.exists():
            return None
        raw = yaml.safe_load(file.read_text(encoding='utf-8')) or []
        return cls([User(id=str(r['id']), name=str(r['name']), role=str(r['role']),
                         entities=tuple(str(x) for x in (r.get('entities') or ())),
                         token_sha256=str(r['token_sha256'])) for r in raw])

    def authenticate(self, headers) -> User:
        """认身份: 从 `Authorization: Bearer <token>` 取用户

        :param headers: 请求头
        :return: 命中的用户
        :raises AuthError: 缺认证头或 token 无效
        """
        raw = (headers.get('Authorization') or '').strip()
        if not raw.startswith('Bearer '):
            raise AuthError(401, '缺少 Authorization: Bearer <token>')
        user = self._by_token.get(digest(raw[7:].strip()))
        if user is None:
            raise AuthError(401, 'token 无效')
        return user

    @staticmethod
    def scope(user: User, entity_id: str) -> None:
        """校验范围: 用户能否访问该主体

        :param user: 用户
        :param entity_id: 主体代号
        :raises AuthError: 越界访问
        """
        if user.role == 'admin' or not user.entities:
            return
        if entity_id not in user.entities:
            raise AuthError(403, '用户 %s 无权访问主体 %s' % (user.id, entity_id))

    def allowed(self, user: User, entity_ids: Iterable[str]) -> List[str]:
        """筛可访问: 从主体列表里留出用户能访问的

        :param user: 用户
        :param entity_ids: 主体代号
        :return: 可访问的主体代号列表
        """
        if user.role == 'admin' or not user.entities:
            return list(entity_ids)
        return [e for e in entity_ids if e in user.entities]


def add_user(user_id: str, name: str, role: str, entities: Sequence[str],
             token: str | None = None, path: Path | None = None) -> tuple[User, str]:
    """写用户: 写入或覆盖一个用户, 返回用户与明文 token

    token 只在此时可见, 用户表里只存摘要。

    :param user_id: 用户 id
    :param name: 显示名
    :param role: 角色
    :param entities: 可访问主体; 空表示全部
    :param token: 指定 token; `None` 表示随机生成
    :param path: 用户表路径
    :return: `(用户, 明文 token)`
    """
    file = Path(path or AUTH_PATH)
    raw = yaml.safe_load(file.read_text(encoding='utf-8')) if file.exists() else []
    rows = [r for r in (raw or []) if str(r.get('id')) != user_id]
    plain = token or secrets.token_urlsafe(24)
    rows.append({'id': user_id, 'name': name, 'role': role,
                 'entities': list(entities), 'token_sha256': digest(plain)})
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(yaml.safe_dump(rows, allow_unicode=True, sort_keys=False), encoding='utf-8')
    return User(user_id, name, role, tuple(entities), digest(plain)), plain


def main(argv: Sequence[str] | None = None) -> int:
    """命令行: 写入用户并打印 token

    :param argv: 命令行参数; `None` 表示取 `sys.argv[1:]`
    :return: 退出码
    """
    parser = argparse.ArgumentParser(prog='python -m labs.sta.auth', description='STA 用户管理')
    parser.add_argument('--user', required=True, help='用户 id')
    parser.add_argument('--name', default=None, help='显示名, 缺省同 id')
    parser.add_argument('--role', required=True, choices=['maker', 'checker', 'bookkeeper', 'admin'])
    parser.add_argument('--entities', default='', help='可访问主体, 逗号分隔; 空表示全部')
    parser.add_argument('--token', default=None, help='指定 token; 缺省随机生成')
    parser.add_argument('--file', default=None, help='用户表路径')
    args = parser.parse_args(argv)

    entities = [e.strip() for e in args.entities.split(',') if e.strip()]
    user, token = add_user(args.user, args.name or args.user, args.role, entities,
                           args.token, args.file)
    print('已写入用户 %s(%s), 可访问主体: %s' % (user.id, user.role, ','.join(user.entities) or '全部'))
    print('token(仅显示一次): %s' % token)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
