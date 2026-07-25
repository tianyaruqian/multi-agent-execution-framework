#!/usr/bin/env python3
"""
最小可运行示例：验证脚本

用法:
    python verify.py <project_root>
"""

import csv
import sys
from pathlib import Path


def file_hash(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(project_root: str) -> int:
    root = Path(project_root)
    errors = 0

    # 验证文件分布
    a_files = list((root / "inbox/a").glob("*.md"))
    b_files = list((root / "inbox/b").glob("*.md"))
    pending = list((root / "inbox/pending").glob("*.md"))
    archive = list((root / "归档/pending-已分类").glob("*.md"))

    checks = [
        ("inbox/a/ 文件数 = 5", len(a_files) == 5),
        ("inbox/b/ 文件数 = 5", len(b_files) == 5),
        ("inbox/pending/ 为空", len(pending) == 0),
        ("归档/ = 10", len(archive) == 10),
    ]

    for desc, ok in checks:
        status = "OK" if ok else "FAIL"
        if not ok:
            errors += 1
        print(f"  [{status}] {desc}")

    # 验证总映射表
    total_csv = root / "path-mapping.csv"
    if total_csv.exists():
        with open(total_csv, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        print(f"  [{'OK' if len(rows) == 10 else 'FAIL'}] 总映射 = {len(rows)} 行")
        if len(rows) != 10:
            errors += 1

        # 哈希验证
        hash_ok = 0
        for row in rows:
            actual = file_hash(root / row["target"])
            if actual == row["sha256"]:
                hash_ok += 1
        print(f"  [{'OK' if hash_ok == 10 else 'FAIL'}] 哈希一致 = {hash_ok}/10")
        if hash_ok != 10:
            errors += 1
    else:
        print(f"  [FAIL] path-mapping.csv 不存在")
        errors += 1

    # 验证两个 batch 报告存在
    for bid in ["batch-001", "batch-002"]:
        report = root / "执行报告" / f"{bid}-report.md"
        csv_file = root / "执行报告" / f"{bid}-path-mapping.csv"
        if report.exists():
            print(f"  [OK] {bid}-report.md 存在")
        else:
            print(f"  [FAIL] {bid}-report.md 不存在")
            errors += 1
        if csv_file.exists():
            print(f"  [OK] {bid}-path-mapping.csv 存在")
        else:
            print(f"  [FAIL] {bid}-path-mapping.csv 不存在")
            errors += 1

    # 验证 CURRENT.md 已更新
    current = root / "CURRENT.md"
    if current.exists():
        content = current.read_text(encoding="utf-8")
        if "COMPLETED" in content:
            print(f"  [OK] CURRENT.md 状态已更新")
        else:
            print(f"  [WARN] CURRENT.md 状态可能未更新")
            errors += 1

    print()
    if errors == 0:
        print("All verification passed")
        return 0
    else:
        print(f"验证失败: {errors} 个问题")
        return 1


def main():
    import argparse
    parser = argparse.ArgumentParser(description="MAEF 最小示例验证脚本")
    parser.add_argument("project_root", help="项目根目录")
    args = parser.parse_args()
    result = verify(args.project_root)
    sys.exit(result)


if __name__ == "__main__":
    main()
