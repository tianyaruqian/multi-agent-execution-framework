# 使用示例：知识库迁移

这个示例展示如何用通用框架执行知识库迁移任务。框架本身不限于此场景。

## 项目初始化

在 `D:\obsidian\知识系统总控中心\` 下创建项目状态文件：

```python
import shutil
from pathlib import Path

skill_dir = Path("multi-agent-execution-framework")
project_root = Path("D:/obsidian/知识系统总控中心")

# 1. 创建 CURRENT.md（从模板复制）
shutil.copy(skill_dir / "references/templates/CURRENT-template.md", project_root / "CURRENT.md")
# 编辑 CURRENT.md，填入实际项目名、阶段等信息

# 2. 创建 TASKS.md（从模板复制）
shutil.copy(skill_dir / "references/templates/TASKS-template.md", project_root / "TASKS.md")
# 编辑 TASKS.md，定义阶段和批次
```

也可使用 `scripts/new_project.py` 一键初始化：

```bash
python scripts/new_project.py "D:/obsidian/知识系统总控中心" --name "知识系统总控中心"
```

## 阶段定义

每个阶段一个文件，放在 `references/phases/` 下：

```
references/phases/
├── stage-1-readonly-audit.md      ← 只读盘点
├── stage-2-create-directories.md  ← 建目录
├── stage-3-register-table.md      ← 注册表
├── stage-4-batch-migration.md     ← 分批迁移
├── stage-5-cross-index.md         ← 跨库索引
├── stage-6-historical-governance.md ← 历史治理
└── stage-7-patrol-maintenance.md  ← 巡检维护
```

每个文件包含：目标、执行步骤、Python 示例、验收标准。

## Agent 分工

| 批次 | Agent 角色 | 并行 | 安全级别 |
|------|-----------|------|---------|
| Stage-1 Batch-1~N | Scanner-Agent | true | AUTO |
| Stage-2 Batch-1 | Builder-Agent | false | BACKUP |
| Stage-3 Batch-1 | Coordinator-Agent | false | BACKUP |
| Stage-4 Batch-1~N | Migrator-Agent | true | BACKUP |
| Stage-5 Batch-1 | Auditor-Agent | false | AUTO |
| Stage-6 Batch-1~N | Fixer-Agent | true | BACKUP |
| Stage-7 Batch-1 | Scanner-Agent | false | AUTO |

## 恢复流程

1. 新 session 启动 → 读 `CURRENT.md`（~50行）
2. 发现 `当前阶段: Stage-4`, `已完成批次: [batch-001, batch-002]`
3. 加载 `references/phases/stage-4.md`
4. 从 `batch-003` 继续执行
5. 完成后更新 `CURRENT.md` 和 `TASKS.md`
