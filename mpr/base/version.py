# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

import os.path

from git import Repo


def detect_gitdir(path: str = './', retry_count: int = 0) -> str:
    """从给定目录向上找 git 仓库根(最多退三层)

    :param path: 起始目录
    :param retry_count: 已向上尝试的次数, 调用方一般不用传
    :return: 仓库根目录; 找不到时为 `./`
    """
    path = path.strip()
    path = os.path.abspath(path)
    dotgit = os.path.join(path, '.git')
    if os.path.exists(dotgit):
        return path
    elif retry_count > 2:
        return './'
    parent_path = os.path.dirname(path)
    retry_count += 1
    return detect_gitdir(parent_path, retry_count)


def project_version(incr: bool = False) -> tuple[str, str]:
    """取项目版本: 从 git tag 里挑最大的 `vX.Y.Z`; 发行后不可用, 只服务于打包

    :param incr: 是否把末位版本号加一
    :return: `(版本号, 首个带标注标签的打标人)`; 没有任何 tag 时为 `0.0.0`
    """
    author = 'unknown'
    path = detect_gitdir()
    repo = Repo(path)
    tags = []
    for __tag in repo.tags:
        if author == 'unknown':
            tag_obj = __tag.tag  # 轻量标签没有 tag 对象, 取不到打标人
            if tag_obj is not None:
                author = str(tag_obj.tagger.author())
        tag = str(__tag)
        if tag[0] == 'v':
            tag = tag[1:]
        tags.append(tag)
    tags.sort(key=lambda x: tuple(int(v) for v in x.split('.')))
    if len(tags) == 0:
        return "0.0.0", author
    latest = tags[-1]
    if not incr:
        return latest, author
    # print(latest)
    last_vs = latest.split('.')
    last_vs[-1] = str(int(last_vs[-1]) + 1)
    new_version = '.'.join(last_vs)
    return new_version, author


if __name__ == '__main__':
    v1 = project_version()
    print(v1)
    v2 = project_version(True)
    print(v2)
