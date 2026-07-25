#!/usr/bin/env python3
"""
CURRENT.md / TASKS.md 状态文件校验工具

用法:
    python validate_state.py <project_root>
    python validate_state.py <project_root> --schema-dir <dir>

退出码:
    0 — 校验通过（无错误）
    1 — 校验失败（有错误）
    2 — 仅警告（无错误但有警告）
"""

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False


# ── 合法枚举值（与 schemas/ 保持一致，同时可从 Schema 动态加载）───────────

VALID_SYSTEM_STATES = {"IDLE", "RUNNING", "WAITING_CONFIRM", "BLOCKED", "ERROR", "COMPLETED"}
VALID_TASK_STATES = {"PENDING", "RUNNING", "COMPLETED", "BLOCKED", "ERROR", "CANCELLED", "WAITING_CONFIRM", "SKIPPED"}
VALID_SECURITY_LEVELS = {"AUTO", "BACKUP", "CONFIRM"}
VALID_RISK_LEVELS = {"低", "中", "高"}
VALID_ROLES = {
    "Scanner-Agent", "Builder-Agent", "Migrator-Agent",
    "Auditor-Agent", "Fixer-Agent", "Coordinator-Agent",
}
VALID_FAILURE_MODES = {"graceful", "atomic"}
VALID_RERUN_POLICIES = {"always", "skip_if_verified", "never"}

# 禁止的状态迁移
FORBIDDEN_TRANSITIONS = {
    ("COMPLETED", "RUNNING"),
    ("CANCELLED", "RUNNING"),
    ("SKIPPED", "RUNNING"),
    ("PENDING", "COMPLETED"),  # 不可跳过执行直接标记完成
    ("PENDING", "SKIPPED"),    # 跳过需明确标记原因（应经 PENDING→SKIPPED 而非直接 COMPLETED）
}

# 合法状态迁移表（从 Schema 加载，此处为默认值）
DEFAULT_STATE_TRANSITIONS = {
    "PENDING":        ["RUNNING", "BLOCKED", "ERROR", "CANCELLED", "SKIPPED"],
    "RUNNING":        ["COMPLETED", "BLOCKED", "ERROR", "CANCELLED", "SKIPPED", "WAITING_CONFIRM"],
    "BLOCKED":        ["PENDING"],
    "ERROR":          ["PENDING"],
    "WAITING_CONFIRM": ["PENDING", "COMPLETED", "BLOCKED", "SKIPPED"],
    "COMPLETED":      [],          # 终态
    "CANCELLED":      [],          # 终态
    "SKIPPED":        [],          # 终态
}

# CURRENT.md 必填字段
CURRENT_REQUIRED_FIELDS = {"创建时间", "更新时间", "项目名", "当前阶段", "已完成批次", "系统状态"}

# TASKS.md 任务必填字段
TASK_REQUIRED_FIELDS = {"角色", "状态", "安全级别", "并行", "依赖"}
TASK_CONDITIONAL_REQUIRED = {
    "状态": lambda v: v in VALID_TASK_STATES,
    "安全级别": lambda v: v in VALID_SECURITY_LEVELS,
    "并行": lambda v: v in ("true", "false"),
}


# ── Schema 动态加载 ─────────────────────────────────────────────────────

def load_schema(schema_dir: str) -> dict:
    """从 schema_dir 加载 YAML Schema，返回校验规则字典。

    如果 schema_dir 不存在或无法解析，返回 None（使用内置默认规则）。
    """
    if not schema_dir or not HAS_YAML:
        return None

    schema_path = Path(schema_dir)
    current_schema = schema_path / "CURRENT.schema.yaml"
    tasks_schema = schema_path / "TASKS.schema.yaml"

    result = {}

    if current_schema.exists():
        try:
            result["current"] = yaml.safe_load(current_schema.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[WARN] 无法解析 {current_schema}: {e}")

    if tasks_schema.exists():
        try:
            result["tasks"] = yaml.safe_load(tasks_schema.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[WARN] 无法解析 {tasks_schema}: {e}")

    return result if result.get("current") or result.get("tasks") else None


def get_valid_task_states_from_schema(schema: dict) -> set:
    """从 Schema 动态提取合法任务状态枚举。"""
    if not schema or "tasks" not in schema:
        return VALID_TASK_STATES

    tasks_def = schema["tasks"]
    if "task_fields" in tasks_def and "状态" in tasks_def["task_fields"]:
        state_field = tasks_def["task_fields"]["状态"]
        if "enum" in state_field:
            return set(state_field["enum"])

    return VALID_TASK_STATES


def get_forbidden_transitions_from_schema(schema: dict) -> set:
    """从 Schema 动态提取禁止的迁移对。"""
    if not schema or "current" not in schema:
        return FORBIDDEN_TRANSITIONS

    current_def = schema["current"]
    if "forbidden_transitions" in current_def:
        forbidden = set()
        for pair in current_def["forbidden_transitions"]:
            if isinstance(pair, list) and len(pair) == 2:
                forbidden.add((pair[0], pair[1]))
        return forbidden if forbidden else FORBIDDEN_TRANSITIONS

    return FORBIDDEN_TRANSITIONS


# ── YAML 解析 ─────────────────────────────────────────────────────────────

def parse_current_yaml(content: str) -> dict:
    """从 CURRENT.md 中提取 YAML frontmatter。"""
    match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
    if not match:
        return {}
    raw = match.group(1)
    if HAS_YAML:
        return yaml.safe_load(raw) or {}
    data = {}
    for line in raw.splitlines():
        if ":" in line and not line.strip().startswith("-"):
            k, v = line.split(":", 1)
            data[k.strip()] = v.strip().strip("[]").strip()
    return data


# ── CURRENT.md 校验 ──────────────────────────────────────────────────────

def validate_current(data: dict, file_path: str, schema: dict = None) -> list:
    """校验 CURRENT.md frontmatter。返回 [(级别, 消息)] 列表。"""
    issues = []

    if not data:
        issues.append(("ERROR", f"{file_path}: 无法解析 YAML frontmatter"))
        return issues

    # 必填字段检查
    for field in CURRENT_REQUIRED_FIELDS:
        if field not in data or data[field] is None or data[field] == "":
            issues.append(("ERROR", f"{file_path}: 缺少必填字段 '{field}'"))

    # 框架版本检查（新增）
    framework_version = data.get("框架版本", "")
    if not framework_version:
        issues.append(("WARN", f"{file_path}: 缺少 '框架版本' 字段（建议添加以支持兼容性检查）"))

    # 当前阶段格式
    stage = data.get("当前阶段", "")
    if stage and not re.match(r"^Stage-\d+$", str(stage)):
        issues.append(("ERROR", f"{file_path}: 当前阶段格式应为 Stage-N，实际为 '{stage}'"))

    # 系统状态枚举
    state = data.get("系统状态", "")
    if state and state not in VALID_SYSTEM_STATES:
        issues.append(("ERROR", f"{file_path}: 系统状态 '{state}' 不合法，应为 {sorted(VALID_SYSTEM_STATES)}"))

    # 已完成批次格式和唯一性
    batches = data.get("已完成批次", [])
    if isinstance(batches, str):
        batches = [b.strip() for b in batches.strip("[]").split(",") if b.strip()]
    if isinstance(batches, list):
        seen = set()
        for b in batches:
            b = str(b).strip()
            if b and not re.match(r"^batch-\d{3}$", b):
                issues.append(("ERROR", f"{file_path}: 批次格式应为 batch-NNN，实际为 '{b}'"))
            if b in seen:
                issues.append(("ERROR", f"{file_path}: 重复批次 '{b}'"))
            seen.add(b)

    # 运行中任务格式（支持多个并行任务）
    running = data.get("运行中任务", "")
    if running and running not in ("null", "None", None, []):
        if isinstance(running, list):
            for r in running:
                r = str(r).strip()
                if r and not re.match(r"^batch-\d{3}$", r):
                    issues.append(("WARN", f"{file_path}: 运行中任务格式应为 batch-NNN，实际为 '{r}'"))
        elif isinstance(running, str):
            for r in running.strip("[]").split(","):
                r = r.strip()
                if r and r not in ("null", "None") and not re.match(r"^batch-\d{3}$", r):
                    issues.append(("WARN", f"{file_path}: 运行中任务格式应为 batch-NNN，实际为 '{r}'"))

    # 风险等级
    risk = data.get("风险等级", "")
    if risk and risk not in VALID_RISK_LEVELS:
        issues.append(("ERROR", f"{file_path}: 风险等级 '{risk}' 不合法，应为 {VALID_RISK_LEVELS}"))

    # hooks 配置合法性检查（新增）
    hooks = data.get("hooks", {})
    if hooks and isinstance(hooks, dict):
        valid_hook_keys = {"on_batch_start", "on_batch_complete", "on_stage_complete", "on_error"}
        for hk in hooks:
            if hk not in valid_hook_keys:
                issues.append(("WARN", f"{file_path}: hooks 中未知钩子类型 '{hk}'，应为 {sorted(valid_hook_keys)}"))

    return issues


# ── TASKS.md 解析（增强语法健壮性）────────────────────────────────────────

def parse_tasks(content: str) -> list:
    """从 TASKS.md 中提取任务列表。

    兼容多种 Markdown 列表语法：
    - `- [ ]` / `- [x]` / `- [~]`（标准 checkbox）
    - `* [ ]` / `* [x]`（星号列表）
    - `1. [ ]` / `1. [x]`（有序列表）

    子字段支持宽松缩进（2+ 空格即可）。
    """
    tasks = []
    current_task = None

    for line in content.splitlines():
        # 匹配任务标题：支持 - [ ], * [ ], 1. [ ] 三种前缀
        m = re.match(r"^\s*([-*]|\d+\.\s*)\s*\[([ x~])\]\s*(.+)$", line)
        if m:
            if current_task:
                tasks.append(current_task)
            current_task = {
                "checked": m.group(2) == "x",
                "title": m.group(3).strip(),
                "batch_id": "",
                "fields": {},
            }
            bm = re.search(r"(batch-\d{3})", current_task["title"])
            if bm:
                current_task["batch_id"] = bm.group(1)
            continue

        # 匹配子字段：至少 2 个空格缩进 + key: value
        if current_task and re.match(r"^\s{2,}\S", line):
            fm = re.match(r"^\s{2,}(\S+):\s*(.+)$", line)
            if fm:
                key = fm.group(1)
                value = fm.group(2).strip()
                # 处理数组格式 [dep1, dep2]
                if key == "依赖" and value:
                    # 也支持多行列表格式
                    current_task["fields"][key] = value
                else:
                    current_task["fields"][key] = value

    if current_task:
        tasks.append(current_task)
    return tasks


# ── TASKS.md 校验 ─────────────────────────────────────────────────────────

def validate_tasks(tasks: list, file_path: str, schema: dict = None) -> list:
    """校验 TASKS.md 任务列表。"""
    issues = []

    if not tasks:
        issues.append(("WARN", f"{file_path}: 任务队列为空（新项目初始化后属正常状态）"))
        return issues

    # 从 Schema 动态获取合法状态（如果可用）
    task_states = get_valid_task_states_from_schema(schema) if schema else VALID_TASK_STATES

    # batch ID 唯一性和必填性检查
    batch_ids = []
    for task in tasks:
        tid = task["batch_id"] or task["title"]

        # batch ID 必填
        if not task["batch_id"]:
            issues.append(("ERROR", f"{file_path}: 任务 '{tid}' 缺少 batch ID（标题需包含 batch-NNN）"))
        else:
            batch_ids.append(task["batch_id"])

        fields = task["fields"]

        # 必填字段检查
        for req_field in TASK_REQUIRED_FIELDS:
            if req_field not in fields or not fields[req_field]:
                issues.append(("ERROR", f"{file_path}: 任务 '{tid}' 缺少必填字段 '{req_field}'"))

        # 状态枚举（使用 Schema 动态值）
        state = fields.get("状态", "")
        if state and state not in task_states:
            issues.append(("ERROR", f"{file_path}: 任务 '{tid}' 状态 '{state}' 不合法，应为 {sorted(task_states)}"))

        # 角色
        role = fields.get("角色", "")
        if role and role not in VALID_ROLES:
            issues.append(("WARN", f"{file_path}: 任务 '{tid}' 角色 '{role}' 非预置角色"))

        # 安全级别
        sec = fields.get("安全级别", "")
        if sec and sec not in VALID_SECURITY_LEVELS:
            issues.append(("ERROR", f"{file_path}: 任务 '{tid}' 安全级别 '{sec}' 不合法，应为 {VALID_SECURITY_LEVELS}"))

        # 并行字段
        parallel = fields.get("并行", "")
        if parallel and parallel not in ("true", "false"):
            issues.append(("ERROR", f"{file_path}: 任务 '{tid}' 并行字段应为 true/false，实际为 '{parallel}'"))

        # 依赖格式
        deps = fields.get("依赖", "")
        if deps:
            deps_clean = deps.strip("[]")
            if deps_clean:
                for dep in deps_clean.split(","):
                    dep = dep.strip()
                    if dep and not re.match(r"^batch-\d{3}$", dep):
                        issues.append(("WARN", f"{file_path}: 任务 '{tid}' 依赖 '{dep}' 格式应为 batch-NNN"))

        # 超时字段合法性（新增）
        timeout = fields.get("超时(分钟)", fields.get("timeout_minutes", ""))
        if timeout:
            try:
                t = int(timeout)
                if t <= 0:
                    issues.append(("WARN", f"{file_path}: 任务 '{tid}' 超时时间应为正整数，实际为 {t}"))
            except ValueError:
                issues.append(("WARN", f"{file_path}: 任务 '{tid}' 超时时间 '{timeout}' 不是有效数字"))

        # 失败模式合法性（新增）
        failure_mode = fields.get("失败模式", fields.get("failure_mode", ""))
        if failure_mode and failure_mode not in VALID_FAILURE_MODES:
            issues.append(("WARN", f"{file_path}: 任务 '{tid}' 失败模式 '{failure_mode}' 不合法，应为 {sorted(VALID_FAILURE_MODES)}"))

        # 幂等性字段校验（新增 — P2-2 report）
        done_marker = fields.get("done_marker", "")
        rerun_policy = fields.get("rerun_policy", "")
        if rerun_policy and rerun_policy not in VALID_RERUN_POLICIES:
            issues.append(("WARN", f"{file_path}: 任务 '{tid}' rerun_policy '{rerun_policy}' 不合法，应为 {sorted(VALID_RERUN_POLICIES)}"))

    # batch ID 唯一性
    seen_ids = set()
    for bid in batch_ids:
        if bid in seen_ids:
            issues.append(("ERROR", f"{file_path}: 重复批次 ID '{bid}'"))
        seen_ids.add(bid)

    # 依赖存在性检查
    all_ids = set(batch_ids)
    for task in tasks:
        tid = task["batch_id"] or task["title"]
        deps = task["fields"].get("依赖", "")
        if deps:
            deps_clean = deps.strip("[]")
            if deps_clean:
                for dep in deps_clean.split(","):
                    dep = dep.strip()
                    if dep and dep not in all_ids:
                        issues.append(("ERROR", f"{file_path}: 任务 '{tid}' 依赖 '{dep}' 不存在于任务队列中"))

    # 依赖环检测（拓扑排序）
    has_deps = False
    for t in tasks:
        deps_val = t["fields"].get("依赖", "")
        if isinstance(deps_val, str) and deps_val.strip("[]"):
            has_deps = True
            break
        elif isinstance(deps_val, list) and deps_val:
            has_deps = True
            break

    if has_deps:
        try:
            _detect_cycle(batch_ids, tasks, file_path, issues)
        except Exception as e:
            issues.append(("ERROR", f"{file_path}: 依赖分析异常: {e}"))

    # 禁止状态迁移检查（实现 — P1-7 report）
    if schema:
        forbidden = get_forbidden_transitions_from_schema(schema)
    else:
        forbidden = FORBIDDEN_TRANSITIONS

    # 由于 validate_state.py 只看到当前快照，无法追踪历史迁移。
    # 改为检查"终态任务不应出现在未完成任务列表中"
    for task in tasks:
        tid = task["batch_id"] or task["title"]
        state = task["fields"].get("状态", "")
        if state in ("COMPLETED", "CANCELLED", "SKIPPED"):
            # 终态任务如果还在未完成列表中（checked=false），标记警告
            if not task.get("checked", False):
                issues.append(("WARN", f"任务 '{tid}' 状态为终态 ({state}) 但未勾选完成框"))

    # 检查非法的当前状态组合（基于 FORBIDDEN_TRANSITIONS 语义）
    for task in tasks:
        tid = task["batch_id"] or task["title"]
        state = task["fields"].get("状态", "")
        # COMPLETED/CANCELLED 任务不能同时有 RUNNING 依赖（不可能执行完）
        if state in ("COMPLETED", "CANCELLED"):
            deps = task["fields"].get("依赖", "")
            if deps:
                deps_clean = deps.strip("[]")
                if deps_clean:
                    for dep in deps_clean.split(","):
                        dep = dep.strip()
                        if dep:
                            matching = [t for t in tasks if (t["batch_id"] or t["title"]) == dep]
                            if matching and matching[0]["fields"].get("状态") != "COMPLETED":
                                issues.append(("ERROR", f"任务 '{tid}' 已终态但依赖 '{dep}' 未完成"))

    return issues


def _detect_cycle(batch_ids: list, tasks: list, file_path: str, issues: list) -> None:
    """使用拓扑排序检测依赖环。"""
    id_to_task = {t["batch_id"]: t for t in tasks if t["batch_id"]}
    in_degree = {bid: 0 for bid in batch_ids}
    adj = {bid: [] for bid in batch_ids}

    for task in tasks:
        tid = task["batch_id"]
        if not tid:
            continue
        deps = task["fields"].get("依赖", "")
        if deps:
            deps_clean = deps.strip("[]")
            if deps_clean:
                for dep in deps_clean.split(","):
                    dep = dep.strip()
                    if dep and dep in batch_ids and dep != tid:
                        adj[dep].append(tid)
                        in_degree[tid] = in_degree.get(tid, 0) + 1

    # 自依赖检测
    for task in tasks:
        tid = task["batch_id"]
        if not tid:
            continue
        deps = task["fields"].get("依赖", "")
        if deps:
            deps_clean = deps.strip("[]")
            if deps_clean:
                for dep in deps_clean.split(","):
                    dep = dep.strip()
                    if dep == tid:
                        issues.append(("ERROR", f"{file_path}: 任务 '{tid}' 不能依赖自身"))

    # Kahn 算法
    from collections import deque
    queue = deque([bid for bid in batch_ids if in_degree.get(bid, 0) == 0])
    visited = 0
    while queue:
        node = queue.popleft()
        visited += 1
        for nxt in adj.get(node, []):
            in_degree[nxt] = in_degree.get(nxt, 0) - 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if visited != len(batch_ids):
        remaining = [bid for bid in batch_ids if in_degree.get(bid, 0) > 0]
        issues.append(("ERROR", f"{file_path}: 检测到依赖环，涉及任务: {remaining}"))


# ── 交叉校验 ──────────────────────────────────────────────────────────────

def cross_validate(current_data: dict, tasks: list, file_path: str) -> list:
    """CURRENT.md 与 TASKS.md 的一致性校验。"""
    issues = []

    sys_state = current_data.get("系统状态", "")
    running_tasks = [t for t in tasks if t["fields"].get("状态") == "RUNNING"]
    running_id = current_data.get("运行中任务", "")

    # 状态一致性
    if sys_state == "RUNNING" and not running_tasks and not running_id:
        issues.append(("ERROR", "系统状态为 RUNNING 但无运行中任务"))

    if running_tasks and sys_state == "IDLE":
        issues.append(("ERROR", f"有 {len(running_tasks)} 个 RUNNING 任务但系统状态为 IDLE"))

    # 已完成批次与任务状态一致性
    completed_batches = current_data.get("已完成批次", [])
    if isinstance(completed_batches, str):
        completed_batches = [b.strip() for b in completed_batches.strip("[]").split(",") if b.strip()]
    if isinstance(completed_batches, list):
        for bid in completed_batches:
            bid = str(bid).strip()
            if not bid:
                continue
            matching = [t for t in tasks if t["batch_id"] == bid]
            if matching:
                task_state = matching[0]["fields"].get("状态", "")
                if task_state != "COMPLETED":
                    issues.append(("ERROR", f"批次 '{bid}' 在 CURRENT.md 标记为已完成，但 TASKS.md 中状态为 '{task_state}'"))

    # 幂等性 done_marker 检查（新增 — P2-2 report）
    for task in tasks:
        tid = task["batch_id"] or task["title"]
        done_marker = task["fields"].get("done_marker", "")
        if done_marker and task["fields"].get("状态") == "COMPLETED":
            marker_path = Path(file_path).parent / done_marker
            if not marker_path.exists():
                issues.append(("WARN", f"任务 '{tid}' 标记为 COMPLETED 但 done_marker '{done_marker}' 不存在"))

    return issues


# ── 进度统计（新增 — P1-3）────────────────────────────────────────────────

def compute_progress(current_data: dict, tasks: list) -> dict:
    """计算项目进度统计信息。

    Returns:
        {"total": N, "completed": N, "skipped": N, "running": N,
         "blocked": N, "error": N, "pending": N, "percentage": X.X}
    """
    stats = {
        "total": len(tasks),
        "completed": 0,
        "skipped": 0,
        "running": 0,
        "blocked": 0,
        "error": 0,
        "pending": 0,
        "waiting_confirm": 0,
        "cancelled": 0,
    }

    for task in tasks:
        state = task["fields"].get("状态", "PENDING")
        key = state.lower().replace(" ", "_")
        if key in stats:
            stats[key] += 1

    stats["percentage"] = round(
        (stats["completed"] + stats["skipped"]) / stats["total"] * 100, 1
    ) if stats["total"] > 0 else 0.0

    return stats


def format_progress_bar(percentage: float, width: int = 20) -> str:
    """生成 ASCII 进度条。"""
    filled = int(width * percentage / 100)
    return "█" * filled + "░" * (width - filled)


# ── 主流程 ────────────────────────────────────────────────────────────────

def validate_project(project_root: str, schema_dir: str = None) -> int:
    """校验项目状态文件。

    Args:
        project_root: 项目根目录
        schema_dir: Schema 目录路径（用于动态加载校验规则）

    Returns:
        0 = 通过, 1 = 有错误, 2 = 仅警告
    """
    root = Path(project_root)

    if not root.exists():
        print(f"[ERROR] 项目目录不存在: {root}")
        return 1

    errors = 0
    warnings = 0

    # 加载 Schema（动态校验规则）
    schema = load_schema(schema_dir) if schema_dir else None

    # 校验 CURRENT.md
    current_file = root / "CURRENT.md"
    current_data = {}
    if current_file.exists():
        content = current_file.read_text(encoding="utf-8")
        current_data = parse_current_yaml(content)
        for level, msg in validate_current(current_data, str(current_file), schema):
            print(f"[{level}] {msg}")
            if level == "ERROR":
                errors += 1
            else:
                warnings += 1
    else:
        print(f"[ERROR] {current_file} 不存在")
        errors += 1

    # 校验 TASKS.md
    tasks_file = root / "TASKS.md"
    tasks = []
    if tasks_file.exists():
        content = tasks_file.read_text(encoding="utf-8")
        tasks = parse_tasks(content)
        for level, msg in validate_tasks(tasks, str(tasks_file), schema):
            print(f"[{level}] {msg}")
            if level == "ERROR":
                errors += 1
            else:
                warnings += 1
    else:
        print(f"[ERROR] {tasks_file} 不存在")
        errors += 1

    # 交叉校验
    if current_data and tasks:
        for level, msg in cross_validate(current_data, tasks, str(root)):
            print(f"[{level}] {msg}")
            if level == "ERROR":
                errors += 1
            else:
                warnings += 1

    # 进度统计（新增 — P1-3）
    if current_data and tasks:
        stats = compute_progress(current_data, tasks)
        bar = format_progress_bar(stats["percentage"])
        print(f"\n📊 进度: [{bar}] {stats['percentage']}% ({stats['completed']}/{stats['total']})")
        print(f"   完成={stats['completed']}  跳过={stats['skipped']}  运行中={stats['running']}  "
              f"阻塞={stats['blocked']}  失败={stats['error']}  待执行={stats['pending']}")

    # 汇总
    print(f"\n校验完成: {errors} 个错误, {warnings} 个警告")
    if errors > 0:
        return 1
    elif warnings > 0:
        return 2
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="校验 MAEF 项目状态文件",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""退出码: 0=通过, 1=有错误, 2=仅警告

示例:
  python validate_state.py ./my-project
  python validate_state.py ./my-project --schema-dir ./schemas
"""
    )
    parser.add_argument("project_root", help="项目根目录")
    parser.add_argument("--schema-dir", default=None,
                        help="Schema 目录路径（用于动态加载校验规则，可选）")
    args = parser.parse_args()

    result = validate_project(args.project_root, args.schema_dir)
    sys.exit(result)


if __name__ == "__main__":
    main()
