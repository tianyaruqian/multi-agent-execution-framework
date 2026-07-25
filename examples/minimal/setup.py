#!/usr/bin/env python3
"""
最小可运行示例：准备工作（创建测试数据和状态文件）

用法:
    python setup.py [--base /tmp/maef-test]
"""

import argparse
import shutil
import sys
from pathlib import Path


def setup(base_dir: str) -> Path:
    """准备测试环境。

    Returns:
        项目根目录 Path
    """
    base = Path(base_dir)
    if base.exists():
        shutil.rmtree(base)

    for d in ["inbox/a", "inbox/b", "inbox/pending",
              "归档/pending-已分类", "执行报告", "验收报告"]:
        (base / d).mkdir(parents=True, exist_ok=True)

    # 创建 10 个测试文件
    for i in range(1, 11):
        content = f"""---
title: "测试文件 {i}"
status: pending
---

这是测试文件 {i} 的内容。
"""
        (base / "inbox/pending" / f"file-{i}.md").write_text(content, encoding="utf-8")

    # 创建 CURRENT.md
    (base / "CURRENT.md").write_text(f"""---
创建时间: 2026-07-25
更新时间: 2026-07-25T14:00:00
项目名: 最小可运行示例
当前阶段: Stage-1
已完成批次: []
运行中任务: null
系统状态: RUNNING
风险等级: 低
---
""", encoding="utf-8")

    # 创建 TASKS.md
    (base / "TASKS.md").write_text("""## 进行中
- [ ] batch-001
  - 角色: Migrator-Agent
  - 状态: PENDING
  - 安全级别: BACKUP
  - 并行: true
  - 依赖: []

- [ ] batch-002
  - 角色: Migrator-Agent
  - 状态: PENDING
  - 安全级别: BACKUP
  - 并行: true
  - 依赖: []
""", encoding="utf-8")

    print(f"[setup] 测试数据已准备: {base}")
    return base


def main():
    parser = argparse.ArgumentParser(description="准备最小示例测试环境")
    parser.add_argument("--base", default="/tmp/maef-test",
                        help="项目根目录 (默认: /tmp/maef-test)")
    args = parser.parse_args()
    setup(args.base)


if __name__ == "__main__":
    main()
