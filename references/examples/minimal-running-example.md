# 最小可运行示例

这个示例演示框架能否正常工作。只需 3 个文件，5 分钟完成。

## 场景

把 `test-data/inbox/` 下的 10 个测试文件分类到 `test-data/a/` 或 `test-data/b/`。

**并行隔离设计**：两个 batch 各有固定的输入清单（manifest），输出到独立目录和独立 CSV，Coordinator 在所有 Worker 完成后串行合并。

## 步骤

### 1. 准备测试数据

```python
import os
from pathlib import Path

base = Path(os.environ.get("TEMP", "/tmp")) / "maef-test"
for d in ["inbox/a", "inbox/b", "inbox/pending", "归档/pending-已分类",
          "执行报告", "验收报告"]:
    (base / d).mkdir(parents=True, exist_ok=True)

# 创建 10 个测试文件
for i in range(1, 11):
    content = f"""\
---
title: "测试文件 {i}"
status: pending
---

这是测试文件 {i} 的内容。
"""
    (base / "inbox/pending" / f"file-{i}.md").write_text(content, encoding="utf-8")
```

### 2. 创建 CURRENT.md

```yaml
---
创建时间: 2026-07-25
更新时间: 2026-07-25T14:30:00
项目名: 最小可运行示例
当前阶段: Stage-1
已完成批次: []
系统状态: IDLE
风险等级: 低
---
```

### 3. 创建 TASKS.md

```markdown
## 进行中
- [ ] batch-001
  - 角色: Migrator-Agent
  - 范围: inbox/pending/file-{1,2,3,4,5}.md → inbox/a/
  - 安全级别: BACKUP
  - 并行: true
  - 依赖: []

- [ ] batch-002
  - 角色: Migrator-Agent
  - 范围: inbox/pending/file-{6,7,8,9,10}.md → inbox/b/
  - 安全级别: BACKUP
  - 并行: true
  - 依赖: []
```

### 4. Worker 执行（每个 batch 独立）

每个 Worker 只处理自己的 manifest，输出到自己的报告和映射文件。

**Worker A — batch-001**（file-1 到 file-5 → inbox/a/）：

```python
import shutil
import csv
from pathlib import Path
from scripts.maef_utils import compute_file_hash, compare_file_hash

project = Path("<project-root>")
batch_id = "batch-001"
manifest = [f"file-{i}.md" for i in range(1, 6)]  # 固定输入清单
dest_dir = project / "inbox/a"
mapping_rows = []

# 1. 复制
for name in manifest:
    src = project / "inbox/pending" / name
    if src.exists():
        shutil.copy2(src, dest_dir / name)

# 2. 哈希校验
for name in manifest:
    src = project / "inbox/pending" / name
    dst = dest_dir / name
    if src.exists() and dst.exists():
        src_hash = compute_file_hash(str(src))
        dst_hash = compute_file_hash(str(dst))
        if src_hash != dst_hash:
            print(f"[ERROR] 哈希不匹配: {name}")
        else:
            mapping_rows.append({
                "source": f"inbox/pending/{name}",
                "target": f"inbox/a/{name}",
                "sha256": src_hash,
            })

# 3. 写入独立映射表（只写自己的，不写共享文件）
report_dir = project / "执行报告"
report_dir.mkdir(exist_ok=True)
csv_path = report_dir / f"{batch_id}-path-mapping.csv"
with open(csv_path, "w", newline="", encoding="utf-8") as csvf:
    writer = csv.DictWriter(csvf, fieldnames=["source", "target", "sha256"])
    writer.writeheader()
    writer.writerows(mapping_rows)

print(f"[{batch_id}] 完成: {len(mapping_rows)} 个文件已迁移")
```

**Worker B — batch-002**（file-6 到 file-10 → inbox/b/）：

```python
# 同样的逻辑，但 manifest 和目标不同
batch_id = "batch-002"
manifest = [f"file-{i}.md" for i in range(6, 11)]
dest_dir = project / "inbox/b"
# 输出到: 执行报告/batch-002-path-mapping.csv
```

### 5. Coordinator 汇总（所有 Worker 完成后串行执行）

```python
import shutil
import csv
from pathlib import Path
from scripts.maef_utils import compute_file_hash

project = Path("<project-root>")

# 1. 合并所有 batch 映射表到总表
all_rows = []
for csv_file in sorted((project / "执行报告").glob("batch-*-path-mapping.csv")):
    with open(csv_file, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        all_rows.extend(reader)

total_csv = project / "path-mapping.csv"
with open(total_csv, "w", newline="", encoding="utf-8") as csvf:
    writer = csv.DictWriter(csvf, fieldnames=["source", "target", "sha256"])
    writer.writeheader()
    writer.writerows(all_rows)

# 2. 归档源文件（确认所有文件都已迁移后）
archive_dir = project / "归档/pending-已分类"
for f in (project / "inbox/pending").glob("*.md"):
    shutil.move(str(f), str(archive_dir / f.name))

# 3. 更新 CURRENT.md（串行写入，只有 Coordinator 做）
# ... 更新已完成批次、系统状态等
```

## 验收标准

- [ ] 所有 10 个文件已分类
- [ ] inbox/a/ 有 5 个文件，inbox/b/ 有 5 个文件
- [ ] inbox/pending/ 为空
- [ ] 归档/pending-已分类/ 有 10 个源文件
- [ ] 执行报告/batch-001-path-mapping.csv 有 5 行
- [ ] 执行报告/batch-002-path-mapping.csv 有 5 行
- [ ] path-mapping.csv（总表）有 10 行
- [ ] 所有文件 SHA256 哈希与映射表一致
- [ ] 两个 Worker 没有写入同一个文件

### 6. 验证

```python
import os
import csv
from pathlib import Path
from scripts.maef_utils import compute_file_hash

base = Path(os.environ.get("TEMP", "/tmp")) / "maef-test"
a_count = len(list((base / "inbox/a").glob("*.md")))
b_count = len(list((base / "inbox/b").glob("*.md")))
pending_count = len(list((base / "inbox/pending").glob("*.md")))
archive_count = len(list((base / "归档/pending-已分类").glob("*.md")))

print(f"a/ = {a_count}, b/ = {b_count}, pending/ = {pending_count}, 归档/ = {archive_count}")
assert a_count == 5, f"预期 a/ = 5, 实际 {a_count}"
assert b_count == 5, f"预期 b/ = 5, 实际 {b_count}"
assert pending_count == 0, f"预期 pending/ = 0, 实际 {pending_count}"
assert archive_count == 10, f"预期 归档/ = 10, 实际 {archive_count}"

# 哈希复核
with open(base / "path-mapping.csv", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        actual_hash = compute_file_hash(str(base / row["target"]))
        assert actual_hash == row["sha256"], f"哈希不匹配: {row['target']}"

print("全部验收通过 ✓")
```

## 关键设计要点

| 规则 | 实现 |
|------|------|
| Worker 只读自己的 manifest | batch-001 只处理 file-1~5，batch-002 只处理 file-6~10 |
| Worker 写独立输出 | `执行报告/batch-001-path-mapping.csv` 和 `batch-002-path-mapping.csv` |
| 不共享 CSV | 每个 batch 独立文件，Coordinator 串行合并 |
| Coordinator 独占状态文件 | 只有 Coordinator 更新 CURRENT.md / TASKS.md |
| 归档而非删除 | 源文件移入 `归档/`，不直接删除 |

## 模拟 session 中断（测试恢复）

修改 CURRENT.md：

```yaml
---
更新时间: 2026-07-25T14:35:00
当前阶段: Stage-1
已完成批次: [batch-001]
系统状态: RUNNING
运行中任务: batch-002
---
```

然后说 **"继续执行"**，框架应该：
1. 读 CURRENT.md → 发现 batch-001 已完成，batch-002 正在运行
2. 从 batch-002 继续
3. 完成后更新状态
