# Python 工具函数集

可在任何阶段复用的 Python 工具。所有函数已实现在 `scripts/maef_utils.py` 中，支持模块导入和 CLI 调用。

## 文件备份

```python
from scripts.maef_utils import backup_files

dest = backup_files("/path/to/source", "/path/to/backup", "batch-001")
# 创建: /path/to/backup/batch-001_20260725-143000/
```

## 文件哈希比对

```python
from scripts.maef_utils import compare_file_hash, compute_file_hash

# 比较两个文件
match = compare_file_hash("/path/to/fileA", "/path/to/fileB")
# True = 哈希一致, False = 不一致

# 计算单个文件哈希
hash_value = compute_file_hash("/path/to/file")
```

## 文件锁定检测

```python
from scripts.maef_utils import is_file_locked

if is_file_locked("/path/to/file"):
    print("文件被锁定，稍后重试")
```

## 符号链接检测

```python
from scripts.maef_utils import get_symbolic_links

links = get_symbolic_links("/path/to/root", max_depth=3)
for link in links:
    print(f"{link['path']} -> {link['target']}")
```

## 大文件过滤

```python
from scripts.maef_utils import get_large_files

large = get_large_files("/path/to/root", max_size_bytes=50*1024*1024)
for f in large:
    print(f"{f['size_mb']} MB  {f['path']}")
```

## Git 状态检查

```python
from scripts.maef_utils import get_git_status_summary

summary = get_git_status_summary("/path/to/repo")
# 返回: "干净" 或 "有 2 新增, 1 修改, 0 删除 (未提交)"
```

## 错误日志

```python
from scripts.maef_utils import write_error_log

write_error_log(
    source="batch-001",
    error_type="HashMismatch",
    message="file-003.md 哈希不匹配",
    log_file="error-log.csv"
)
```

## 执行锁管理

```python
from scripts.maef_utils import acquire_lock, release_lock, heartbeat_lock, check_lock, acquire_lock_force

# 获取锁（原子创建，返回 owner_token 或 None）
owner_token = acquire_lock("/project/root", "Coordinator-Agent", "session-abc")
if owner_token:
    print("锁已获取")

# 强制接管过期锁（仅当锁确实过期时生效）
owner_token = acquire_lock_force("/project/root", "Coordinator-Agent", "session-abc")

# 更新心跳（长任务每 5 分钟调用一次，需要 owner_token）
heartbeat_lock("/project/root", owner_token)

# 检查锁状态（不暴露 owner_token）
info = check_lock("/project/root")
if info and info["expired"]:
    print("锁已过期")

# 释放锁（需要 owner_token）
release_lock("/project/root", owner_token)
```

## 路径冲突检测

```python
from scripts.maef_utils import detect_path_conflict

if detect_path_conflict("/data/a/", "/data/a/sub/"):
    print("路径有重叠，需串行执行")
```

## CLI 用法

所有函数也可通过命令行直接调用：

```bash
# 备份
python scripts/maef_utils.py backup /source /backup batch-001

# 哈希比对
python scripts/maef_utils.py hash-compare /fileA /fileB

# 计算哈希
python scripts/maef_utils.py hash /path/to/file

# 锁管理
python scripts/maef_utils.py lock acquire /project/root --role Coordinator-Agent
python scripts/maef_utils.py lock acquire /project/root --force  # 强制接管过期锁
python scripts/maef_utils.py lock heartbeat /project/root --token <owner-token>
python scripts/maef_utils.py lock check /project/root
python scripts/maef_utils.py lock release /project/root --token <owner-token>

# Git 状态
python scripts/maef_utils.py git-status --repo /path/to/repo

# 符号链接
python scripts/maef_utils.py symlinks /path/to/root --depth 3

# 大文件
python scripts/maef_utils.py large-files /path/to/root --max-mb 50

# 错误日志
python scripts/maef_utils.py error-log batch-001 HashMismatch "文件哈希不匹配"

# 路径冲突
python scripts/maef_utils.py conflict /data/a/ /data/a/sub/
```
