#!/usr/bin/env python3
"""
MAEF 项目初始化工具

从模板创建新的 CURRENT.md 和 TASKS.md 文件。

用法:
    python new_project.py <project_root> --name "项目名称"
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path


def _read_template(template_path: Path) -> str:
    """读取模板文件，提取 YAML frontmatter 和正文。"""
    if not template_path.exists():
        return ""
    content = template_path.read_text(encoding="utf-8")
    # 模板文件可能包含 markdown 标题和代码围栏，提取实际内容
    # 如果有 ```yaml ... ``` 块，提取其中内容
    import re
    m = re.search(r"```ya?ml\s*\n(.*?)\n```", content, re.DOTALL)
    if m:
        return m.group(1)
    # 如果有 frontmatter，直接返回
    if content.startswith("---"):
        return content
    return content


def init_project(project_root: str, name: str, skill_dir: str = None) -> None:
    """初始化一个新 MAEF 项目。

    优先从 skill_dir/references/templates/ 读取模板；
    如果不存在，使用内嵌默认模板。
    """
    root = Path(project_root)
    root.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    dt_str = now.strftime("%Y-%m-%dT%H:%M:%S")

    # 尝试从 skill 目录读取模板
    skill_path = Path(skill_dir) if skill_dir else None
    current_template_path = skill_path / "references/templates/CURRENT-template.md" if skill_path else None
    tasks_template_path = skill_path / "references/templates/TASKS-template.md" if skill_path else None

    # 写 CURRENT.md
    current_path = root / "CURRENT.md"
    if current_path.exists():
        print(f"[跳过] {current_path} 已存在")
    else:
        if current_template_path and current_template_path.exists():
            content = _read_template(current_template_path)
            content = content.replace("{date}", date_str).replace("{datetime}", dt_str).replace("{name}", name)
            current_path.write_text(content, encoding="utf-8")
        else:
            current_path.write_text(_default_current(name, date_str, dt_str), encoding="utf-8")
        print(f"[创建] {current_path}")

    # 写 TASKS.md
    tasks_path = root / "TASKS.md"
    if tasks_path.exists():
        print(f"[跳过] {tasks_path} 已存在")
    else:
        if tasks_template_path and tasks_template_path.exists():
            content = _read_template(tasks_template_path)
            content = content.replace("{date}", date_str).replace("{datetime}", dt_str).replace("{name}", name)
            tasks_path.write_text(content, encoding="utf-8")
        else:
            tasks_path.write_text(_default_tasks(name, date_str, dt_str), encoding="utf-8")
        print(f"[创建] {tasks_path}")

    # 创建报告目录
    for dirname in ["执行报告", "验收报告", "问题报告", "备份", "隔离区"]:
        d = root / dirname
        d.mkdir(exist_ok=True)
        print(f"[创建] {d}/")

    # 创建 references/phases/ 目录
    phases_dir = root / "references/phases"
    phases_dir.mkdir(parents=True, exist_ok=True)
    print(f"[创建] {phases_dir}/")

    # 创建 .gitignore（如果不存在）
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

    print(f"\n项目 '{name}' 初始化完成于 {root}")


def _default_current(name: str, date: str, dt: str) -> str:
    return f"""\
---
创建时间: {date}
更新时间: {dt}
项目名: {name}
当前阶段: Stage-1
已完成批次: []
运行中任务: null
系统状态: IDLE
风险等级: 低
---

# CURRENT

## 当前状态

- 系统阶段：Stage-1 (<阶段名称>)
- 执行状态：IDLE
- 最近完成任务：无
- Git：<状态摘要>

## 系统规模

| 类别 | 数量 |
|------|------|
| 总文件数 | N |
| 已处理 | 0 |
| 剩余 | N |
| 跳过 | 0 |

## 当前风险

1. 无

## 下一步

1. 定义阶段和批次
"""


def _default_tasks(name: str, date: str, dt: str) -> str:
    return f"""\
---
创建时间: {date}
更新时间: {dt}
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


def main():
    parser = argparse.ArgumentParser(
        description="初始化新的 MAEF 项目",
        epilog="示例: python new_project.py ./my-project --name '我的项目'"
    )
    parser.add_argument("project_root", help="项目根目录")
    parser.add_argument("--name", required=True, help="项目名称")
    parser.add_argument("--skill-dir", help="skill 目录路径（用于读取模板，可选）")
    args = parser.parse_args()

    init_project(args.project_root, args.name, args.skill_dir)


if __name__ == "__main__":
    main()
