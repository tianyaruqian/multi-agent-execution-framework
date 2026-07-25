# 恢复协议

让新 session 能续传，无需加载全部上下文。但不能只依赖 CURRENT.md 一个文件。

## 恢复最小读取集

**必读**（恢复前必须加载）：
- `CURRENT.md` — 定位当前阶段和最近批次
- `TASKS.md` — 确认任务队列和状态一致性
- `.execution-lock` — 确认锁状态
- 最新执行报告 — 确认上一批实际完成情况
- 最新问题报告（如有）— 确认是否有阻塞

**按需读取**（根据恢复路径决定）：
- 当前阶段定义（`references/phases/stage-N.md`）
- 备份目录清单
- `path-mapping.csv`
- Git status

## 恢复流程

### Step 1: 读取 CURRENT.md

```python
from pathlib import Path

content = Path("<project-root>/CURRENT.md").read_text(encoding="utf-8")
```

关注以下字段：

| 字段 | 恢复用信息 |
|------|-----------|
| `当前阶段` | 当前进行到第几阶段 |
| `已完成批次` | 已完成批次编号列表 |
| `运行中任务` | 正在执行的任务 ID（如果有） |
| `系统状态` | IDLE / RUNNING / WAITING_CONFIRM / BLOCKED / ERROR |
| `last_error` | 最后一次错误信息（如果有） |

### Step 2: 判断恢复路径

```
系统状态 == IDLE 且 已完成批次 非空
  → 从 completed_batches[-1] + 1 开始下一批
  → 加载对应阶段的 reference 文件

系统状态 == RUNNING 且有 running_task_id
  → 找到该 task_id，检查是否可恢复
  → 如果是 BATCH 级别中断，从该 batch 继续
  → 如果是 STAGE 级别中断，重新评估阶段是否真的需要重来

系统状态 == WAITING_CONFIRM
  → 输出上一阶段的验收报告摘要
  → 提示用户确认或给出拒绝理由

系统状态 == BLOCKED 或有 last_error
  → 读取问题报告，判断是否可自愈
  → 可自愈则重试，不可自愈则等待人工介入

系统状态 == ERROR
  → 读取错误日志，判断是临时故障还是永久故障
  → 临时故障（网络超时、文件锁定）→ 自动重试一次
  → 永久故障（权限不足、目标不存在）→ 等待人工介入
```

### Step 3: 加载阶段详情

```python
import re
from pathlib import Path

current = Path("<project-root>/CURRENT.md").read_text(encoding="utf-8")
m = re.search(r"当前阶段:\s*(Stage-\d+)", current)
if m:
    stage_num = m.group(1)
    stage_file = Path(f"<project-root>/references/phases/{stage_num}.md")
    if stage_file.exists():
        print(stage_file.read_text(encoding="utf-8"))
```

### Step 4: 恢复后更新状态

续传开始时，更新 CURRENT.md：

```yaml
更新时间: 2026-07-25T14:30:00
系统状态: RUNNING
恢复来源: CURRENT.md (last_batch_completed=batch-003, 从 batch-004 继续)
```

## 恢复粒度

- **批次级恢复**（默认）：CURRENT.md 记录到第几批完成，下次从下一批继续
- **阶段级恢复**：如果整个阶段都需要重做，清空已完成批次，重新开始该阶段
- **任务级恢复**：单个任务失败，只重做该任务，不影响同批次的其他任务

## 恢复检查清单

- [ ] CURRENT.md 可读且格式正确
- [ ] TASKS.md 中无重复的 RUNNING 任务
- [ ] 备份目录存在且完整
- [ ] Git 工作区状态已确认
- [ ] 没有文件被其他进程锁定

## 幂等性验证（新增）

恢复时，对于标记为 COMPLETED 的任务，检查 `done_marker` 文件是否存在：

```python
from pathlib import Path

done_marker_path = Path("<project-root>") / task.get("done_marker", "")
if done_marker_path.exists():
    # Marker 存在 → 自动标记为 COMPLETED（skip_if_verified 语义）
    print(f"[跳过] {task['batch_id']} — done_marker 已存在")
else:
    # Marker 不存在 → 重新执行或标记为 ERROR
    print(f"[重新执行] {task['batch_id']} — done_marker 缺失")
```

这确保了批次恢复时的幂等性，避免重复执行已成功完成的批次。
