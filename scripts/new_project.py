#!/usr/bin/env python3
"""
MAEF 项目初始化工具

从模板创建新的 CURRENT.md 和 TASKS.md 文件。

用法:
    python new_project.py <project_root> --name "项目名称"
    python new_project.py <project_root> --name "项目名称" --skill-dir /path/to/skill

模板占位符: {{ name }} {{ date }} {{ datetime }}
"""

import argparse
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path


# ── 内嵌默认模板 ───────────────────────────────────────────────────────

DEFAULT_CURRENT = """\
---
创建时间: {date}
更新时间: {datetime}
项目名: {name}
当前阶段: Stage-1
已完成批次: []
运行中任务: null
系统状态: IDLE
风险等级: 低
---

# CURRENT

## 当前状态

- 系统阶段：Stage-1
- 执行状态：IDLE
- 最近完成任务：无
- Git：等待初始化

## 系统规模

| 类别 | 数量 |
|------|------|
| 总文件数 | ? |
| 已处理 | 0 |
| 剩余 | ? |
| 跳过 | 0 |

## 当前风险

1. 无

## 下一步

1. 定义阶段和批次任务
"""

DEFAULT_TASKS = """\
---
创建时间: {date}
更新时间: {datetime}
项目名: {name}
状态: IDLE
---

# TASKS

## 已完成摘要

（暂无）

## 进行中

（暂无）

## 待排队

（暂无）

## 阻塞

（暂无）

## 执行规则

- 每完成一项，更新本队列和 CURRENT.md
- 删除/覆盖/批量移动/Git写操作必须获得用户确认
- 定时任务失败必须留下失败原因
"""


# ── 模板加载 ───────────────────────────────────────────────────────────

def _load_template(skill_dir: str, template_name: str) -> str:
    """从 skill_dir 加载模板，失败则返回 None。"""
    path = Path(skill_dir) / "references/templates" / f"{template_name}-template.md"
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")


def _render(content: str, name: str, date_str: str, dt_str: str) -> str:
    """渲染模板中的 {{ name }} {{ date }} {{ datetime }} 占位符。"""
    content = content.replace("{{ name }}", name)
    content = content.replace("{{ date }}", date_str)
    content = content.replace("{{ datetime }}", dt_str)
    return content


# ── 初始化 ─────────────────────────────────────────────────────────────

def init_project(project_root: str, name: str, skill_dir: str = None,
                 skip_validate: bool = False) -> int:
    """初始化一个新 MAEF 项目。

    优先从 skill_dir/references/templates/ 读取模板（{{ name }} 格式）；
    如果不存在，使用内嵌默认模板（{name} 格式）。

    Returns:
        0 = 成功，非 0 = 校验失败
    """
    root = Path(project_root)
    root.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    dt_str = now.strftime("%Y-%m-%dT%H:%M:%S")

    # 写 CURRENT.md
    current_path = root / "CURRENT.md"
    if current_path.exists():
        print(f"[跳过] {current_path} 已存在")
    else:
        template = _load_template(skill_dir, "CURRENT") if skill_dir else None
        if template:
            content = _render(template, name, date_str, dt_str)
        else:
            content = DEFAULT_CURRENT.format(name=name, date=date_str, datetime=dt_str)
        current_path.write_text(content, encoding="utf-8")
        print(f"[创建] {current_path}")

    # 写 TASKS.md
    tasks_path = root / "TASKS.md"
    if tasks_path.exists():
        print(f"[跳过] {tasks_path} 已存在")
    else:
        template = _load_template(skill_dir, "TASKS") if skill_dir else None
        if template:
            content = _render(template, name, date_str, dt_str)
        else:
            content = DEFAULT_TASKS.format(name=name, date=date_str, datetime=dt_str)
        tasks_path.write_text(content, encoding="utf-8")
        print(f"[创建] {tasks_path}")

    # 创建目录
    for dirname in ["执行报告", "验收报告", "问题报告", "备份", "隔离区"]:
        d = root / dirname
        d.mkdir(exist_ok=True)
        print(f"[创建] {d}/")

    phases_dir = root / "references/phases"
    phases_dir.mkdir(parents=True, exist_ok=True)
    print(f"[创建] {phases_dir}/")

    # 创建 .gitignore
    gitignore = root / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(
            "执行报告/\n验收报告/\n问题报告/\n备份/\n隔离区/\n"
            "*.csv\n.execution-lock\n"
            ".env\n.env.*\n!.env.example\n*.key\n*.pem\n"
            "__pycache__/\n*.pyc\n",
            encoding="utf-8"
        )
        print(f"[创建] {gitignore}")

    # 自动校验
    if not skip_validate:
        validator = Path(__file__).resolve().parent / "validate_state.py"
        if validator.exists():
            print(f"\n自动校验初始化结果...")
            result = subprocess.run(
                [sys.executable, str(validator), str(root)],
                capture_output=True, text=True
            )
            print(result.stdout.rstrip())
            if result.stderr:
                print(result.stderr.rstrip())
            if result.returncode == 1:
                print(f"\n[失败] 项目 '{name}' 初始化未通过校验（exit {result.returncode}）")
                return result.returncode

    print(f"\n[成功] 项目 '{name}' 初始化完成于 {root}")
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="初始化新的 MAEF 项目",
        epilog="示例: python new_project.py ./my-project --name '我的项目'"
    )
    parser.add_argument("project_root", help="项目根目录")
    parser.add_argument("--name", required=True, help="项目名称")
    parser.add_argument("--skill-dir", help="skill 目录路径（用于读取模板，可选）")
    parser.add_argument("--skip-validate", action="store_true",
                        help="跳过自动校验")
    args = parser.parse_args()

    result = init_project(args.project_root, args.name, args.skill_dir,
                          args.skip_validate)

    if result != 0:
        print("提示: 使用 --skip-validate 可跳过自动校验")
    sys.exit(result)


if __name__ == "__main__":
    main()
