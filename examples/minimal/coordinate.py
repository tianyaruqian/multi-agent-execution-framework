#!/usr/bin/env python3
"""
最小可运行示例：Coordinator 汇总（所有 Worker 完成后串行执行）

用法:
    python coordinate.py <project_root>
"""

import csv
import shutil
import sys
from pathlib import Path


def file_hash(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def coordinate(project_root: str) -> int:
    """Coordinator：汇总所有 batch 结果，验证后归档源文件。"""
    root = Path(project_root)
    errors = 0

    # 1. 确认两个 batch 都有报告
    reports = sorted((root / "执行报告").glob("batch-*-report.md"))
    if len(reports) < 2:
        print(f"[ERROR] 只有 {len(reports)} 个批次报告，期望 2 个")
        errors += 1
        return errors

    # 2. 合并所有映射表到总表
    all_rows = []
    mapping_files = sorted((root / "执行报告").glob("batch-*-path-mapping.csv"))
    if len(mapping_files) < 2:
        print(f"[ERROR] 只有 {len(mapping_files)} 个映射文件，期望 2 个")
        errors += 1
        return errors

    for csv_file in mapping_files:
        with open(csv_file, encoding="utf-8") as f:
            all_rows.extend(csv.DictReader(f))

    # 3. 硬性断言：归档前必须通过所有检查
    if len(all_rows) != 10:
        print(f"[ERROR] 总映射 {len(all_rows)} 条，期望 10 条")
        errors += 1

    sources = [r["source"] for r in all_rows]
    if len(sources) != len(set(sources)):
        print("[ERROR] 映射表 source 列有重复")
        errors += 1

    targets = [r["target"] for r in all_rows]
    if len(targets) != len(set(targets)):
        print("[ERROR] 映射表 target 列有重复")
        errors += 1

    # 哈希验证
    for row in all_rows:
        dst_path = root / row["target"]
        if not dst_path.exists():
            print(f"[ERROR] 目标文件不存在: {row['target']}")
            errors += 1
            continue
        actual = file_hash(dst_path)
        if actual != row["sha256"]:
            print(f"[ERROR] 哈希不匹配: {row['target']}")
            errors += 1

    # 检查 pending 目录文件数
    pending_files = list((root / "inbox/pending").glob("*.md"))
    if len(pending_files) != 10:
        print(f"[ERROR] pending 目录有 {len(pending_files)} 个文件，期望 10 个")
        errors += 1

    # 如果任何检查失败，拒绝归档
    if errors > 0:
        print(f"\n[拒绝] 汇总发现 {errors} 个错误，拒绝归档源文件")
        return errors

    # 4. 写入总映射表
    total_csv = root / "path-mapping.csv"
    with open(total_csv, "w", newline="", encoding="utf-8") as csvf:
        writer = csv.DictWriter(csvf, fieldnames=["source", "target", "sha256"])
        writer.writeheader()
        writer.writerows(all_rows)

    # 5. 归档源文件（所有断言通过后）
    archive_dir = root / "归档/pending-已分类"
    for f in (root / "inbox/pending").glob("*.md"):
        shutil.move(str(f), str(archive_dir / f.name))

    # 6. 更新 CURRENT.md
    (root / "CURRENT.md").write_text(f"""---
创建时间: 2026-07-25
更新时间: 2026-07-25T15:00:00
项目名: 最小可运行示例
当前阶段: Stage-1
已完成批次: [batch-001, batch-002]
运行中任务: null
系统状态: COMPLETED
风险等级: 低
---
""", encoding="utf-8")

    # 7. 更新 TASKS.md
    (root / "TASKS.md").write_text(f"""## 已完成
- [x] batch-001
  - 角色: Migrator-Agent
  - 状态: COMPLETED
  - 安全级别: BACKUP
  - 并行: true
  - 依赖: []

- [x] batch-002
  - 角色: Migrator-Agent
  - 状态: COMPLETED
  - 安全级别: BACKUP
  - 并行: true
  - 依赖: []

## 执行规则
- 每完成一项，更新本队列和 CURRENT.md
""", encoding="utf-8")

    print(f"\n[成功] 汇总完成: {len(all_rows)} 个文件已迁移，源文件已归档")
    print(f"[成功] CURRENT.md / TASKS.md 已更新")
    return 0


def main():
    import argparse
    parser = argparse.ArgumentParser(description="MAEF 最小示例 Coordinator")
    parser.add_argument("project_root", help="项目根目录")
    args = parser.parse_args()

    result = coordinate(args.project_root)
    sys.exit(0 if result == 0 else 1)


if __name__ == "__main__":
    main()
