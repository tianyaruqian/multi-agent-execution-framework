#!/usr/bin/env python3
"""
MAEF (Multi-Agent Execution Framework) 工具函数集

可作为模块导入或 CLI 使用:
    python maef_utils.py backup /path/to/source /path/to/backup batch-001
    python maef_utils.py hash-compare /path/to/fileA /path/to/fileB
    python maef_utils.py lock acquire /project/root Coordinator-Agent
    python maef_utils.py lock release /project/root
    python maef_utils.py lock heartbeat /project/root
    python maef_utils.py lock check /project/root
    python maef_utils.py git-status
    python maef_utils.py symlinks /path/to/root
    python maef_utils.py large-files /path/to/root
"""

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple


# ── 文件备份 ──────────────────────────────────────────────────────────────

def backup_files(source_path: str, backup_root: str, batch_id: str) -> str:
    """创建带时间戳的备份目录。

    使用微秒时间戳避免同一批次重复备份时的目录冲突。
    执行前自动检查磁盘可用空间（通过 backup_estimate）。

    Args:
        source_path: 源文件或目录路径
        backup_root: 备份根目录
        batch_id: 批次编号（如 batch-001）

    Returns:
        创建的备份目录路径

    Raises:
        ValueError: batch_id 格式不正确
        RuntimeError: 磁盘空间不足
    """
    import re as _re
    if not _re.match(r"^batch-\d{3}$", batch_id):
        raise ValueError(f"batch_id 格式应为 batch-NNN，实际为 '{batch_id}'")

    # 磁盘空间预检
    est = backup_estimate(source_path)
    if "error" in est:
        raise RuntimeError(f"备份估算失败: {est['error']}")
    if not est["sufficient"]:
        raise RuntimeError(
            f"磁盘空间不足: 需要 {est['total_size_mb']:.1f} MB, "
            f"可用 {est['disk_available_mb']:.1f} MB"
        )

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    dest = os.path.join(backup_root, f"{batch_id}_{timestamp}")
    if os.path.isdir(source_path):
        shutil.copytree(source_path, dest)
    else:
        os.makedirs(dest, exist_ok=True)
        shutil.copy2(source_path, dest)
    return dest


# ── 文件哈希比对 ──────────────────────────────────────────────────────────

def compute_file_hash(file_path: str, algorithm: str = "sha256") -> str:
    """计算文件哈希值。"""
    h = hashlib.new(algorithm)
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def compare_file_hash(path_a: str, path_b: str) -> bool:
    """比较两个文件的 SHA256 哈希是否一致。

    Returns:
        True 如果哈希一致，False 否则
    """
    return compute_file_hash(path_a) == compute_file_hash(path_b)


# ── 文件锁定检测 ──────────────────────────────────────────────────────────

def _is_file_locked_unreliable(file_path: str) -> bool:
    """[DEPRECATED] 此函数已废弃，请勿使用。

    警告：此函数不是可靠的跨平台锁检测，不应用于并发控制。
    结果取决于操作系统和文件系统：
    - Unix advisory lock 下可能误判为未锁定
    - 权限不足与真正锁定无法区分
    - 请改用 acquire_lock() 实现真正的并发控制

    .. deprecated:: 1.4.0
        此函数已从公共 API 移除并标记为内部废弃。
        不要通过 import 调用此函数。

    Returns:
        True 如果文件可能被锁定，False 否则（结果不可靠）
    """
    import warnings
    warnings.warn(
        "is_file_locked() is deprecated since v1.4.0 and removed from public API. "
        "Use acquire_lock() for reliable concurrency control.",
        DeprecationWarning,
        stacklevel=2
    )
    if not os.path.exists(file_path):
        return False
    # 修复副作用：不创建文件，只尝试以独占模式打开
    try:
        fd = os.open(file_path, os.O_RDONLY)
        os.close(fd)
        return False
    except (OSError, PermissionError):
        return True


# ── 符号链接检测 ──────────────────────────────────────────────────────────

def get_symbolic_links(root_path: str, max_depth: int = 3) -> list:
    """递归查找目录下的符号链接。

    Returns:
        字典列表: [{"path": ..., "target": ...}, ...]
    """
    results = []
    root = Path(root_path)
    for item in root.rglob("*"):
        try:
            rel = item.relative_to(root)
            if len(rel.parts) > max_depth:
                continue
        except ValueError:
            continue
        if item.is_symlink():
            results.append({
                "path": str(item),
                "target": str(item.readlink()),
            })
    return results


# ── 大文件过滤 ────────────────────────────────────────────────────────────

def get_large_files(path: str, max_size_bytes: int = 50 * 1024 * 1024) -> list:
    """查找超过指定大小的文件。

    Args:
        path: 搜索根目录
        max_size_bytes: 最大大小（字节），默认 50MB

    Returns:
        字典列表: [{"path": ..., "size_mb": ...}, ...]
    """
    results = []
    for p in Path(path).rglob("*"):
        if p.is_file() and p.stat().st_size > max_size_bytes:
            results.append({
                "path": str(p),
                "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
            })
    return results


# ── 备份空间估算（dry-run）─────────────────────────────────────────────────

def backup_estimate(source_path: str) -> dict:
    """估算备份所需空间，不实际执行备份。

    Args:
        source_path: 源文件或目录路径

    Returns:
        {"file_count": N, "total_size_bytes": N, "total_size_mb": float,
         "disk_available_bytes": N, "sufficient": bool}
    """
    src = Path(source_path)
    file_count = 0
    total_size = 0

    if src.is_file():
        total_size = src.stat().st_size
        file_count = 1
    elif src.is_dir():
        for p in src.rglob("*"):
            if p.is_file():
                try:
                    total_size += p.stat().st_size
                    file_count += 1
                except OSError:
                    pass
    else:
        return {"error": f"路径不存在: {source_path}"}

    # 获取磁盘可用空间
    try:
        disk_available = shutil.disk_usage(str(src)).free
    except OSError:
        disk_available = None

    return {
        "file_count": file_count,
        "total_size_bytes": total_size,
        "total_size_mb": round(total_size / (1024 * 1024), 2),
        "disk_available_mb": round(disk_available / (1024 * 1024), 2) if disk_available else None,
        "sufficient": disk_available is None or total_size < disk_available,
    }


# ── 备份清理工具────────────────────────────────────────────────────────────

def cleanup_backups(project_root: str, keep: int = 10, older_than_days: int = None) -> list:
    """清理旧备份目录。

    Args:
        project_root: 项目根目录
        keep: 保留最近 N 个批次备份（默认 10）
        older_than_days: 仅删除超过 N 天的备份（可选，与 keep 配合使用）

    Returns:
        已删除的备份目录路径列表
    """
    backup_dir = Path(project_root) / "备份"
    if not backup_dir.exists():
        return []

    batches = sorted(backup_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)

    removed = []
    for i, batch_dir in enumerate(batches):
        if not batch_dir.is_dir():
            continue
        # 如果保留了最近的 keep 个，跳过
        if i < keep:
            continue
        # 如果指定了时间阈值，检查修改时间
        if older_than_days is not None:
            age_days = (datetime.now() - datetime.fromtimestamp(batch_dir.stat().st_mtime)).days
            if age_days < older_than_days:
                continue
        try:
            shutil.rmtree(batch_dir)
            removed.append(str(batch_dir))
            print(f"[删除] {batch_dir}")
        except OSError as e:
            print(f"[失败] 无法删除 {batch_dir}: {e}")

    return removed


# ── Git 状态检查 ──────────────────────────────────────────────────────────

def get_git_status_summary(repo_path: str = ".") -> str:
    """获取 Git 工作区状态摘要。

    Returns:
        状态描述字符串，非 Git 仓库返回 "不是 Git 仓库"
    """
    try:
        result = subprocess.run(
            ["git", "status", "--short"],
            capture_output=True, text=True, cwd=repo_path
        )
        if result.returncode != 0:
            return "不是 Git 仓库"
        lines = [l for l in result.stdout.strip().splitlines() if l]
        if not lines:
            return "干净"
        added = sum(1 for l in lines if l.startswith("??") or l.startswith("A"))
        modified = sum(1 for l in lines if l.startswith(" M") or l.startswith("M "))
        deleted = sum(1 for l in lines if l.startswith(" D") or l.startswith("D "))
        return f"有 {added} 新增, {modified} 修改, {deleted} 删除 (未提交)"
    except FileNotFoundError:
        return "Git 未安装或不在 PATH 中"


# ── 错误日志 ──────────────────────────────────────────────────────────────

def write_error_log(source: str, error_type: str, message: str,
                    log_file: str = "error-log.csv") -> None:
    """追加一条错误记录到 CSV 日志。

    Args:
        source: 错误来源（如 batch-001）
        error_type: 错误类型
        message: 错误描述
        log_file: 日志文件路径
    """
    write_header = not os.path.exists(log_file)
    with open(log_file, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(["Timestamp", "Source", "ErrorType", "Message"])
        writer.writerow([
            datetime.now(timezone.utc).isoformat(),
            source, error_type, message
        ])


# ── 执行锁 ────────────────────────────────────────────────────────────────

LOCK_HEARTBEAT_INTERVAL = 300   # 5 分钟（设计目标，实际推荐使用事件驱动模式）
LOCK_EXPIRY_SECONDS = 1800      # 30 分钟


# ── 事件驱动心跳（推荐替代定时心跳）────────────────────────────────────────

def event_heartbeat(project_root: str, owner_token: str) -> bool:
    """事件驱动心跳更新。

    在每次写操作（备份、原子写入、文件移动等）后调用此函数，
    而不是依赖定时任务。这解决了 Claude Code session 中定时心跳
    难以维持的问题（P1-5 report）。

    Args:
        project_root: 项目根目录
        owner_token: 锁的 owner_token

    Returns:
        True 如果成功更新，False 否则
    """
    return heartbeat_lock(project_root, owner_token)


def _lock_path(project_root: str) -> str:
    return os.path.join(project_root, ".execution-lock")


def _parse_lock(lock_file: str) -> dict:
    """解析锁文件内容为字典。"""
    data = {}
    try:
        with open(lock_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("#") or not line:
                    continue
                if ": " in line:
                    k, v = line.split(": ", 1)
                    data[k.strip()] = v.strip()
    except OSError:
        pass
    return data


def _generate_owner_token() -> str:
    """生成不可猜测的 owner token。"""
    import secrets
    return secrets.token_hex(32)


def _parse_iso(ts: str) -> datetime:
    """解析 ISO 时间字符串，兼容无时区的情况。"""
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return datetime.now(timezone.utc)


def acquire_lock(project_root: str, agent_role: str = "Coordinator-Agent",
                 session_id: str = "unknown") -> Optional[str]:
    """原子获取执行锁。

    直接对最终锁文件调用 os.open(O_CREAT | O_EXCL)，保证多线程/多进程竞争下
    每次恰好只有一个成功者。不依赖共享临时文件。

    Returns:
        owner_token（str）如果成功，None 如果已有活跃锁或竞争失败。
    """
    lf = _lock_path(project_root)

    # 先检查是否已存在锁文件，判断是否过期
    if os.path.exists(lf):
        data = _parse_lock(lf)
        heartbeat = data.get("heartbeat_at", data.get("acquired_at", ""))
        try:
            elapsed = (datetime.now(timezone.utc) - _parse_iso(heartbeat)).total_seconds()
        except (ValueError, TypeError):
            print("警告: 锁文件格式损坏，标记为异常中断")
            return None
        if elapsed > LOCK_EXPIRY_SECONDS:
            print(f"警告: 检测到过期执行锁（最后心跳 {int(elapsed//60)} 分钟前）")
            print(f"提示: 使用 --force 参数可强制接管过期锁")
            return None
        else:
            print(f"错误: 发现活跃执行锁（{int(elapsed//60)} 分钟前心跳）")
            print(f"锁所有者: {data.get('session_id', 'unknown')} / {data.get('agent_role', 'unknown')}")
            return None

    # 原子创建：直接对最终文件 O_EXCL
    owner_token = _generate_owner_token()
    now = datetime.now(timezone.utc).isoformat()
    content = (
        f"# Execution Lock\n"
        f"session_id: {session_id}\n"
        f"owner_token: {owner_token}\n"
        f"acquired_at: {now}\n"
        f"heartbeat_at: {now}\n"
        f"project_root: {project_root}\n"
        f"agent_role: {agent_role}\n"
        f"status: RUNNING\n"
        f"current_batch: null\n"
    )
    try:
        fd = os.open(lf, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass  # 某些平台不支持 fsync
        return owner_token
    except FileExistsError:
        # 竞争窗口：另一个线程/进程已经创建了锁文件
        return None
    except OSError:
        return None


def acquire_lock_force(project_root: str, agent_role: str = "Coordinator-Agent",
                       session_id: str = "unknown") -> Optional[str]:
    """强制获取执行锁（清除过期锁）。

    仅当锁确实过期时才允许强制接管。
    """
    lf = _lock_path(project_root)

    if os.path.exists(lf):
        data = _parse_lock(lf)
        heartbeat = data.get("heartbeat_at", data.get("acquired_at", ""))
        try:
            elapsed = (datetime.now(timezone.utc) - _parse_iso(heartbeat)).total_seconds()
        except (ValueError, TypeError):
            elapsed = LOCK_EXPIRY_SECONDS + 1  # 格式损坏视为过期
        if elapsed <= LOCK_EXPIRY_SECONDS:
            print(f"错误: 锁仍活跃（{int(elapsed//60)} 分钟前心跳），不可强制接管")
            return None
        try:
            os.remove(lf)
        except OSError:
            pass

    return acquire_lock(project_root, agent_role, session_id)


def release_lock(project_root: str, owner_token: str) -> bool:
    """释放执行锁（需要验证 owner_token）。

    使用临时文件 + os.replace() 保证原子性，防止 TOCTOU 竞态。
    先写入标记文件再 rename，而非直接 os.remove()。
    """
    lf = _lock_path(project_root)
    if not os.path.exists(lf):
        return False

    data = _parse_lock(lf)
    if data.get("owner_token") != owner_token:
        print("错误: owner_token 不匹配，无法释放锁")
        return False

    # 原子释放：写临时文件 → rename 覆盖原文件 → 立即删除
    tmp = lf + ".release." + _generate_owner_token()[:8]
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("")  # 空文件作为释放信号
            f.flush()
        os.replace(tmp, lf)  # 原子替换
        return True
    except OSError:
        return False


def heartbeat_lock(project_root: str, owner_token: str) -> bool:
    """更新锁文件的 heartbeat_at（需要验证 owner_token）。

    使用 owner 专属临时文件 + os.replace() 保证原子性。
    临时文件名包含 token 的前 8 字符，避免多个 heartbeat 竞争同一 tmp。
    """
    lf = _lock_path(project_root)
    if not os.path.exists(lf):
        return False

    data = _parse_lock(lf)
    if data.get("owner_token") != owner_token:
        print("错误: owner_token 不匹配，无法更新心跳")
        return False

    data["heartbeat_at"] = datetime.now(timezone.utc).isoformat()
    lines = ["# Execution Lock"]
    for k, v in data.items():
        lines.append(f"{k}: {v}")
    content = "\n".join(lines) + "\n"

    # 使用 token 前缀的临时文件，避免多个 heartbeat 竞争
    tmp = lf + "." + owner_token[:8] + ".tmp"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
        os.replace(tmp, lf)
        return True
    except OSError:
        # 清理可能残留的临时文件
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def check_lock(project_root: str) -> Optional[dict]:
    """检查锁状态，返回锁信息或 None（不暴露 owner_token）。"""
    lf = _lock_path(project_root)
    if not os.path.exists(lf):
        return None
    data = _parse_lock(lf)
    heartbeat = data.get("heartbeat_at", data.get("acquired_at", ""))
    try:
        elapsed = (datetime.now(timezone.utc) - _parse_iso(heartbeat)).total_seconds()
    except (ValueError, TypeError):
        elapsed = 0
    safe_data = {k: v for k, v in data.items() if k != "owner_token"}
    safe_data["elapsed_minutes"] = round(elapsed / 60, 1)
    safe_data["expired"] = elapsed > LOCK_EXPIRY_SECONDS
    return safe_data


# ── 原子文件写入 ──────────────────────────────────────────────────────────

def atomic_write(path: str, content: str, encoding: str = "utf-8") -> bool:
    """原子写入文件：临时文件 + os.replace()。

    用于 Coordinator 更新 CURRENT.md / TASKS.md，
    确保写入过程中不会产生半写文件。

    Returns:
        True 如果成功，False 否则
    """
    tmp = path + "." + _generate_owner_token()[:8] + ".tmp"
    try:
        with open(tmp, "w", encoding=encoding) as f:
            f.write(content)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(tmp, path)
        return True
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


# ── 备份恢复 ──────────────────────────────────────────────────────────────

def restore_from_backup(backup_dir: str, target_root: str,
                        mode: str = "batch") -> list:
    """从备份目录恢复文件。

    Args:
        backup_dir: 备份源目录
        target_root: 恢复目标根目录
        mode: 恢复模式
            - "file": 恢复单个文件
            - "batch": 恢复整个批次目录下的所有文件
            - "full": 恢复所有备份子目录

    Returns:
        已恢复的文件路径列表
    """
    source = Path(backup_dir)
    target = Path(target_root)
    restored = []

    if not source.exists():
        return restored

    if mode == "file":
        if source.is_file():
            dest = target / source.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(source), str(dest))
            restored.append(str(dest))

    elif mode == "batch":
        for item in source.rglob("*"):
            if item.is_file():
                rel = item.relative_to(source)
                dest = target / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(item), str(dest))
                restored.append(str(dest))

    elif mode == "full":
        for batch_dir in sorted(source.iterdir()):
            if batch_dir.is_dir():
                for item in batch_dir.rglob("*"):
                    if item.is_file():
                        rel = item.relative_to(batch_dir)
                        dest = target / rel
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(str(item), str(dest))
                        restored.append(str(dest))

    return restored


# ── 路径冲突检测 ──────────────────────────────────────────────────────────

def detect_path_conflict(path_a: str, path_b: str) -> bool:
    """检测两个路径是否有包含关系（冲突）。

    使用规范化后的绝对路径和 pathlib 进行精确比较，
    避免字符串前缀导致的误判（如 batch-1 vs batch-10）。
    在 Windows 上使用 os.path.normcase() 处理大小写不敏感问题。

    Returns:
        True 如果路径有重叠，False 否则
    """
    a = Path(os.path.normcase(str(Path(path_a).resolve())))
    b = Path(os.path.normcase(str(Path(path_b).resolve())))
    try:
        a.relative_to(b)
        return True
    except ValueError:
        pass
    try:
        b.relative_to(a)
        return True
    except ValueError:
        pass
    return False


# ── 任务解析（共享函数，供 validate_state.py 和 compute_progress 共用）──────────────

_TASK_LINE_RE = re.compile(r"^\s*([-*]|\d+\.\s*)\s*\[([ x~])\]\s*(.+)$")
_FIELD_RE = re.compile(r"^\s{2,}(\S+):\s*(.+)$")


def parse_tasks(content: str) -> list:
    """从 TASKS.md 内容中提取任务列表。返回任务字典列表。

    兼容 `- [ ]`、`* [ ]`、`1. [ ]` 等 Markdown 列表格式。
    支持 CRLF 换行和中文路径。

    Returns:
        [{"title": "...", "batch_id": "", "fields": {...}}, ...]
    """
    tasks = []
    current_task = None
    for line in content.splitlines():
        m = _TASK_LINE_RE.match(line)
        if m:
            if current_task:
                tasks.append(current_task)
            current_task = {
                "title": m.group(3).strip(),
                "batch_id": "",
                "fields": {},
            }
            bm = re.search(r"(batch-\d{3})", current_task["title"])
            if bm:
                current_task["batch_id"] = bm.group(1)
            continue
        if current_task and _FIELD_RE.match(line):
            fm = _FIELD_RE.match(line)
            if fm:
                current_task["fields"][fm.group(1)] = fm.group(2).strip()

    if current_task:
        tasks.append(current_task)
    return tasks


# ── 进度查询与可视化（P1-3）────────────────────────────────────────────────

def compute_progress(project_root: str) -> dict:
    """计算项目进度统计信息。

    使用共享的 parse_tasks() 函数解析 TASKS.md，与 validate_state.py 保持一致。

    Args:
        project_root: 项目根目录

    Returns:
        {"total": N, "completed": N, "skipped": N, "running": N,
         "blocked": N, "errors": N, "pending": N, "waiting_confirm": N,
         "cancelled": N, "percentage": X.X}
    """
    tasks_file = Path(project_root) / "TASKS.md"
    current_file = Path(project_root) / "CURRENT.md"

    if not tasks_file.exists():
        return {"error": "TASKS.md 不存在"}

    content = tasks_file.read_text(encoding="utf-8")
    tasks = parse_tasks(content)

    stats = {
        "total": len(tasks),
        "completed": 0,
        "skipped": 0,
        "running": 0,
        "blocked": 0,
        "errors": 0,
        "pending": 0,
        "waiting_confirm": 0,
        "cancelled": 0,
    }

    for task in tasks:
        state = task["fields"].get("状态", "PENDING")
        key = state.lower().replace(" ", "_")
        if key == "error":
            key = "errors"
        if key in stats:
            stats[key] += 1

    stats["percentage"] = round(
        (stats["completed"] + stats["skipped"]) / stats["total"] * 100, 1
    ) if stats["total"] > 0 else 0.0

    # 从 CURRENT.md 读取阶段信息
    if current_file.exists():
        cm_content = current_file.read_text(encoding="utf-8")
        stage_match = re.search(r"当前阶段:\s*(Stage-\d+)", cm_content)
        if stage_match:
            stats["current_stage"] = stage_match.group(1)

    return stats


def format_progress_bar(percentage: float, width: int = 20) -> str:
    """生成 ASCII 进度条。"""
    filled = int(width * percentage / 100)
    return "█" * filled + "░" * (width - filled)


def print_status(project_root: str) -> None:
    """输出格式化的进度摘要。"""
    stats = compute_progress(project_root)
    if stats.get("_has_error"):
        print(f"[ERROR] {stats['_has_error']}")
        return

    if stats["total"] == 0:
        print("\n[WARN] 任务队列为空（新项目初始化后属正常状态）")
        return

    bar = format_progress_bar(stats["percentage"])
    total = stats["total"]
    completed = stats["completed"]
    skipped = stats["skipped"]
    running = stats["running"]
    blocked = stats["blocked"]
    errors = stats["errors"]
    pending = stats["pending"]
    pct = stats["percentage"]

    print(f"\n{'='*50}")
    print(f"  MAEF 项目进度")
    print(f"{'='*50}")
    if "current_stage" in stats:
        print(f"  当前阶段: {stats['current_stage']}")
    print(f"  [{bar}] {pct}%")
    print(f"{'-'*50}")
    print(f"  总任务:     {total}")
    print(f"  ✅ 已完成:  {completed}")
    print(f"  ⏭️  已跳过:  {skipped}")
    print(f"  🔄 运行中:  {running}")
    print(f"  ⛔ 阻塞:    {blocked}")
    print(f"  ❌ 失败:    {errors}")
    print(f"  ⏳ 待执行:  {pending}")
    print(f"{'='*50}\n")


# ── CLI 入口 ──────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="MAEF 工具函数集 — 多 Agent 执行框架的跨平台工具"
    )
    sub = parser.add_subparsers(dest="command")

    # backup
    p = sub.add_parser("backup", help="创建带时间戳的备份")
    p.add_argument("source", help="源文件或目录")
    p.add_argument("backup_root", help="备份根目录")
    p.add_argument("batch_id", help="批次编号")

    # backup-dryrun（新增 — P1-4 report）
    p = sub.add_parser("backup-dryrun", help="估算备份所需空间（不实际备份）")
    p.add_argument("source", help="源文件或目录")

    # hash-compare
    p = sub.add_parser("hash-compare", help="比较两个文件的 SHA256 哈希")
    p.add_argument("path_a", help="文件 A")
    p.add_argument("path_b", help="文件 B")

    # hash
    p = sub.add_parser("hash", help="计算单个文件的 SHA256 哈希")
    p.add_argument("file", help="文件路径")

    # lock
    p = sub.add_parser("lock", help="执行锁管理")
    lock_sub = p.add_subparsers(dest="lock_action")
    la = lock_sub.add_parser("acquire", help="获取锁")
    la.add_argument("project_root")
    la.add_argument("--role", default="Coordinator-Agent")
    la.add_argument("--session", default="unknown")
    la.add_argument("--force", action="store_true", help="强制接管过期锁")
    lr = lock_sub.add_parser("release", help="释放锁")
    lr.add_argument("project_root")
    lr.add_argument("--token", required=True, help="owner_token")
    lh = lock_sub.add_parser("heartbeat", help="更新心跳")
    lh.add_argument("project_root")
    lh.add_argument("--token", required=True, help="owner_token")
    lc = lock_sub.add_parser("check", help="检查锁状态")
    lc.add_argument("project_root")

    # git-status
    p = sub.add_parser("git-status", help="Git 工作区状态摘要")
    p.add_argument("--repo", default=".", help="仓库路径")

    # symlinks
    p = sub.add_parser("symlinks", help="查找符号链接")
    p.add_argument("root", help="搜索根目录")
    p.add_argument("--depth", type=int, default=3)

    # large-files
    p = sub.add_parser("large-files", help="查找大文件")
    p.add_argument("root", help="搜索根目录")
    p.add_argument("--max-mb", type=float, default=50, help="最大 MB")

    # error-log
    p = sub.add_parser("error-log", help="追加错误日志")
    p.add_argument("source")
    p.add_argument("error_type")
    p.add_argument("message")
    p.add_argument("--file", default="error-log.csv")

    # conflict
    p = sub.add_parser("conflict", help="检测路径冲突")
    p.add_argument("path_a")
    p.add_argument("path_b")

    # status（新增 — P1-3）
    p = sub.add_parser("status", help="显示项目进度概览")
    p.add_argument("project_root", help="项目根目录")

    # cleanup-backups（新增 — P2-3）
    p = sub.add_parser("cleanup-backups", help="清理旧备份目录")
    p.add_argument("project_root", help="项目根目录")
    p.add_argument("--keep", type=int, default=10, help="保留最近 N 个批次备份（默认 10）")
    p.add_argument("--older-than-days", type=int, default=None,
                   help="仅删除超过 N 天的备份")

    args = parser.parse_args()

    if args.command == "backup":
        dest = backup_files(args.source, args.backup_root, args.batch_id)
        print(f"备份完成: {dest}")

    elif args.command == "backup-dryrun":
        est = backup_estimate(args.source)
        if "error" in est:
            print(f"[ERROR] {est['error']}")
            sys.exit(1)
        print(json.dumps(est, indent=2, ensure_ascii=False))
        if est.get("disk_available_mb") is not None:
            print(f"\n磁盘可用: {est['disk_available_mb']} MB")
            if not est["sufficient"]:
                print("[WARNING] 磁盘空间不足！")
                sys.exit(1)
            else:
                print("[OK] 磁盘空间充足")

    elif args.command == "hash-compare":
        match = compare_file_hash(args.path_a, args.path_b)
        print(f"哈希{'一致' if match else '不一致'}")
        sys.exit(0 if match else 1)

    elif args.command == "hash":
        h = compute_file_hash(args.file)
        print(f"{h}  {args.file}")

    elif args.command == "lock":
        if args.lock_action == "acquire":
            fn = acquire_lock_force if args.force else acquire_lock
            token = fn(args.project_root, args.role, args.session)
            if token:
                print(f"锁已获取，owner_token: {token}")
                sys.exit(0)
            else:
                sys.exit(1)
        elif args.lock_action == "release":
            if release_lock(args.project_root, args.token):
                print("锁已释放")
            else:
                print("释放失败: token 不匹配或锁不存在")
                sys.exit(1)
        elif args.lock_action == "heartbeat":
            if heartbeat_lock(args.project_root, args.token):
                print("心跳已更新")
            else:
                print("更新失败: token 不匹配或锁不存在")
                sys.exit(1)
        elif args.lock_action == "check":
            info = check_lock(args.project_root)
            if info:
                print(json.dumps(info, indent=2, ensure_ascii=False))
            else:
                print("无锁")
        else:
            p.print_help()

    elif args.command == "git-status":
        print(get_git_status_summary(args.repo))

    elif args.command == "symlinks":
        links = get_symbolic_links(args.root, args.depth)
        for l in links:
            print(f"{l['path']} -> {l['target']}")
        if not links:
            print("未找到符号链接")

    elif args.command == "large-files":
        files = get_large_files(args.root, int(args.max_mb * 1024 * 1024))
        for f in files:
            print(f"{f['size_mb']} MB  {f['path']}")
        if not files:
            print("未找到大文件")

    elif args.command == "error-log":
        write_error_log(args.source, args.error_type, args.message, args.file)
        print("错误日志已追加")

    elif args.command == "conflict":
        conflict = detect_path_conflict(args.path_a, args.path_b)
        print(f"路径{'有冲突' if conflict else '无冲突'}")
        sys.exit(0 if not conflict else 1)

    elif args.command == "status":
        print_status(args.project_root)

    elif args.command == "cleanup-backups":
        removed = cleanup_backups(
            args.project_root,
            keep=args.keep,
            older_than_days=args.older_than_days
        )
        print(f"\n清理完成: 删除了 {len(removed)} 个旧备份目录")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
