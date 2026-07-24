# 项目所有权与锁机制增强

防止多 session / 多 Agent 同时写入同一项目导致的数据竞争。

## 问题

当两个 session 同时读取同一个项目的 CURRENT.md 时，可能出现：
- Session A 正在写执行报告，Session B 也在写 → 文件损坏
- Session A 和 B 都修改了 TASKS.md → 状态不一致
- Session A 完成了 batch-001，Session B 也认为自己是 batch-001 的执行者

## 解决方案：项目所有权

### 锁文件格式

```
# Execution Lock
session_id: claude-session-abc123
owner_token: a1b2c3d4...（64 字符 hex，不可猜测）
acquired_at: 2026-07-25T14:30:00+08:00
heartbeat_at: 2026-07-25T14:35:00+08:00
project_root: D:\obsidian\my-project
agent_role: Coordinator-Agent
status: RUNNING
current_batch: batch-003
```

**owner_token 机制**：获取锁时生成随机 token，`heartbeat`、`release`、`force-clear` 均需验证 token。非 owner 无法操作锁。

**heartbeat 机制**：Coordinator-Agent 每 5 分钟更新一次 `heartbeat_at`。判断锁是否过期时看 `heartbeat_at`，不是 `acquired_at`。过期锁默认只报告，需 `--force` 才能接管。

### 获取锁的规则

```python
from scripts.maef_utils import acquire_lock, release_lock, heartbeat_lock, acquire_lock_force

# 获取锁（原子创建，返回 owner_token 或 None）
owner_token = acquire_lock(project_root, "Coordinator-Agent", "session-abc")
if owner_token:
    print("锁已获取")
else:
    print("锁被占用或已过期")

# 过期锁强制接管（仅当锁确实过期时生效）
owner_token = acquire_lock_force(project_root, "Coordinator-Agent", "session-abc")

# 长任务中每 5 分钟更新心跳（需要 owner_token）
heartbeat_lock(project_root, owner_token)

# 完成后释放锁（需要 owner_token）
release_lock(project_root, owner_token)
```

> 完整实现见 `scripts/maef_utils.py`。锁使用 `os.open(O_CREAT | O_EXCL)` 原子创建，
> 写入采用临时文件 + `os.replace()`，`heartbeat` 和 `release` 均需验证 `owner_token`。

### 释放锁的规则

锁在以下情况清除：
- 正常完成所有阶段 → 自动清除
- 用户说"停止"或"取消" → 立即清除
- 遇到 CONFIRM 级操作等待人工确认 → **保留锁**（其他 session 不能接管）
- 遇到 ERROR → **保留锁**（记录错误原因）
- 锁超过 30 分钟 → 视为异常中断，可强制清除

### 多 session 行为矩阵

| 场景 | 行为 |
|------|------|
| 无锁 | 获取锁，继续执行 |
| 有锁且 < 30 分钟 | 输出锁信息，等待用户决定（等待/跳过/强制清除） |
| 有锁且 > 30 分钟 | 警告并强制清除旧锁 |
| 用户说"强制清除锁" | 清除锁文件，继续执行 |
| 用户说"只读查看" | 不获取锁，只读读取 CURRENT.md 和项目文件 |

## 只读模式

用户可以说 **"只读查看"** 或 **"scan only"**，此时：
- 不获取执行锁
- 不修改任何项目文件
- 只读 CURRENT.md、TASKS.md、报告文件
- 输出当前状态摘要
