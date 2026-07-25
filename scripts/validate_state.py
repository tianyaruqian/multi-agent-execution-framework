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
import re
import sys
from pathlib import Path

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False


# ── 合法枚举值（与 schemas/ 保持一致） ────────────────────────────────────

VALID_SYSTEM_STATES = {"IDLE", "RUNNING", "WAITING_CONFIRM", "BLOCKED", "ERROR", "COMPLETED"}
VALID_TASK_STATES = {"PENDING", "RUNNING", "COMPLETED", "BLOCKED", "ERROR", "CANCELLED", "WAITING_CONFIRM"}
VALID_SECURITY_LEVELS = {"AUTO", "BACKUP", "CONFIRM"}
VALID_RISK_LEVELS = {"低", "中", "高"}
VALID_ROLES = {
    "Scanner-Agent", "Builder-Agent", "Migrator-Agent",
    "Auditor-Agent", "Fixer-Agent", "Coordinator-Agent",
}

# 禁止的状态迁移
FORBIDDEN_TRANSITIONS = {
    ("COMPLETED", "RUNNING"),
    ("CANCELLED", "RUNNING"),
    ("PENDING", "COMPLETED"),  # 不可跳过执行直接标记完成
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

def validate_current(data: dict, file_path: str) -> list:
    """校验 CURRENT.md frontmatter。返回 [(级别, 消息)] 列表。"""
    issues = []

    if not data:
        issues.append(("ERROR", f"{file_path}: 无法解析 YAML frontmatter"))
        return issues

    # 必填字段检查
    for field in CURRENT_REQUIRED_FIELDS:
        if field not in data or data[field] is None or data[field] == "":
            issues.append(("ERROR", f"{file_path}: 缺少必填字段 '{field}'"))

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

    return issues


# ── TASKS.md 解析 ─────────────────────────────────────────────────────────

def parse_tasks(content: str) -> list:
    """从 TASKS.md 中提取任务列表。返回任务字典列表。"""
    tasks = []
    current_task = None
    for line in content.splitlines():
        m = re.match(r"^\s*-\s*\[([ x~])\]\s*(.+)$", line)
        if m:
            if current_task:
                tasks.append(current_task)
            current_task = {
                "checked": m.group(1) == "x",
                "title": m.group(2).strip(),
                "batch_id": "",
                "fields": {},
            }
            bm = re.search(r"(batch-\d{3})", current_task["title"])
            if bm:
                current_task["batch_id"] = bm.group(1)
            continue
        if current_task and re.match(r"^\s+-\s+", line):
            fm = re.match(r"^\s+-\s+(\S+):\s*(.+)$", line)
            if fm:
                current_task["fields"][fm.group(1)] = fm.group(2).strip()

    if current_task:
        tasks.append(current_task)
    return tasks


# ── TASKS.md 校验 ─────────────────────────────────────────────────────────

def validate_tasks(tasks: list, file_path: str) -> list:
    """校验 TASKS.md 任务列表。"""
    issues = []

    if not tasks:
        issues.append(("WARN", f"{file_path}: 任务队列为空（新项目初始化后属正常状态）"))
        return issues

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

        # 状态枚举
        state = fields.get("状态", "")
        if state and state not in VALID_TASK_STATES:
            issues.append(("ERROR", f"{file_path}: 任务 '{tid}' 状态 '{state}' 不合法，应为 {sorted(VALID_TASK_STATES)}"))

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
    if batch_ids and not any(
        t["batch_id"] for t in tasks if t["fields"].get("依赖", "").strip("[]")
    ):
        pass  # 无依赖关系，跳过
    else:
        try:
            _detect_cycle(batch_ids, tasks, file_path, issues)
        except Exception as e:
            issues.append(("ERROR", f"{file_path}: 依赖分析异常: {e}"))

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
        issues.append(("ERROR", f"系统状态为 RUNNING 但无运行中任务"))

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

    return issues


# ── 主流程 ────────────────────────────────────────────────────────────────

def validate_project(project_root: str, schema_dir: str = None) -> int:
    """校验项目状态文件。

    Returns:
        0 = 通过, 1 = 有错误, 2 = 仅警告
    """
    root = Path(project_root)

    if not root.exists():
        print(f"[ERROR] 项目目录不存在: {root}")
        return 1

    errors = 0
    warnings = 0

    # 校验 CURRENT.md
    current_file = root / "CURRENT.md"
    current_data = {}
    if current_file.exists():
        content = current_file.read_text(encoding="utf-8")
        current_data = parse_current_yaml(content)
        for level, msg in validate_current(current_data, str(current_file)):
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
        for level, msg in validate_tasks(tasks, str(tasks_file)):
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
        epilog="退出码: 0=通过, 1=有错误, 2=仅警告"
    )
    parser.add_argument("project_root", help="项目根目录")
    parser.add_argument("--schema-dir", help="自定义 schema 目录（预留扩展）")
    args = parser.parse_args()

    result = validate_project(args.project_root, args.schema_dir)
    sys.exit(result)


if __name__ == "__main__":
    main()
