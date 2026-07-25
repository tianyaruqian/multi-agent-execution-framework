#!/usr/bin/env python3
"""
最小可运行示例：Worker 执行（每个 Worker 独立处理自己的 manifest）

用法:
    python run_workers.py <project_root> --batch batch-001
    python run_workers.py <project_root> --batch batch-002
"""

import argparse
import csv
import shutil
import sys
from pathlib import Path


# ── 固定输入清单 ────────────────────────────────────────────────────────

BATCH_MANIFEST = {
    "batch-001": {
        "files": [f"file-{i}.md" for i in range(1, 6)],
        "dest": "inbox/a",
    },
    "batch-002": {
        "files": [f"file-{i}.md" for i in range(6, 11)],
        "dest": "inbox/b",
    },
}


# ── 内联哈希（避免依赖 scripts/maef_utils） ──────────────────────────────

def file_hash(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


# ── Worker 执行 ─────────────────────────────────────────────────────────

def run_worker(project_root: str, batch_id: str) -> int:
    """执行一个 batch 的迁移工作。

    Returns:
        成功文件数，-1 表示失败
    """
    root = Path(project_root)
    manifest = BATCH_MANIFEST.get(batch_id)
    if not manifest:
        print(f"[ERROR] 未知批次: {batch_id}")
        return -1

    files = manifest["files"]
    dest_dir = root / manifest["dest"]
    errors = 0

    # 1. 备份
    backup_dir = root / "备份" / f"{batch_id}_backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for name in files:
        src = root / "inbox/pending" / name
        if src.exists():
            shutil.copy2(str(src), str(backup_dir / name))

    # 2. 复制
    for name in files:
        src = root / "inbox/pending" / name
        if not src.exists():
            print(f"[{batch_id}] ERROR: 源文件不存在: {name}")
            errors += 1
            continue
        shutil.copy2(str(src), str(dest_dir / name))

    # 3. 哈希校验
    mapping_rows = []
    for name in files:
        src = root / "inbox/pending" / name
        dst = dest_dir / name
        if not src.exists() or not dst.exists():
            continue
        src_h = file_hash(src)
        dst_h = file_hash(dst)
        if src_h != dst_h:
            print(f"[{batch_id}] ERROR: 哈希不匹配: {name}")
            errors += 1
            continue
        mapping_rows.append({
            "source": f"inbox/pending/{name}",
            "target": f"{manifest['dest']}/{name}",
            "sha256": src_h,
        })

    # 4. 写入独立映射表
    report_dir = root / "执行报告"
    report_dir.mkdir(exist_ok=True)
    csv_path = report_dir / f"{batch_id}-path-mapping.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as csvf:
        writer = csv.DictWriter(csvf, fieldnames=["source", "target", "sha256"])
        writer.writeheader()
        writer.writerows(mapping_rows)

    # 5. 写入批次报告
    report_path = report_dir / f"{batch_id}-report.md"
    report_path.write_text(f"""# {batch_id} 执行报告

- 角色: Migrator-Agent
- 输入文件数: {len(files)}
- 成功: {len(mapping_rows)}
- 失败: {errors}
- 输出映射: {csv_path.name}
- 备份目录: {backup_dir}
""", encoding="utf-8")

    if errors:
        print(f"[{batch_id}] 完成: {len(mapping_rows)} 成功, {errors} 失败")
        return -1

    print(f"[{batch_id}] 完成: {len(mapping_rows)} 个文件已迁移")
    return len(mapping_rows)


def main():
    parser = argparse.ArgumentParser(description="MAEF 最小示例 Worker")
    parser.add_argument("project_root", help="项目根目录")
    parser.add_argument("--batch", required=True, choices=["batch-001", "batch-002"],
                        help="批次编号")
    args = parser.parse_args()

    result = run_worker(args.project_root, args.batch)
    sys.exit(0 if result >= 0 else 1)


if __name__ == "__main__":
    main()
