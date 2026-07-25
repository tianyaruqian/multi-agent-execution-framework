> **DEPRECATED since v1.4.0**
>
> MAEF 已收敛定位为"文件批量操作安全控制层"，6 个预置角色（Scanner/Builder/Migrator/Auditor/Fixer/Coordinator）已覆盖所有典型场景。
> 如需自定义角色，请参考保留的历史文档或自行扩展。此文件仅作为历史参考保留。

---

# 自定义角色扩展指南（历史参考）

预置的 6 个角色覆盖大多数场景，但你可以定义自己的 Agent 角色。

## 角色定义格式

在 `references/agent-roles/` 下创建 `.md` 文件：

```markdown
# DataPipeline-Agent（数据管道）

**职责**: 执行 ETL 流水线操作
**安全级别**: BACKUP
**继承自**: Migrator-Agent

## 典型操作
- 从 CSV/JSON 读取数据
- 转换数据格式
- 写入目标数据库或文件
- 验证数据完整性

## 禁止操作
- 删除源数据
- 修改原始输入文件
- 执行 SQL DROP/TRUNCATE
```

## 角色继承规则

新角色可以继承预置角色的安全级别和操作集：

| 继承自 | 自动获得 | 可自定义 |
|--------|---------|---------|
| Scanner-Agent | AUTO 安全级别、只读操作 | 职责描述、典型操作 |
| Builder-Agent | BACKUP 安全级别、创建操作 | 职责描述、特定工具链 |
| Migrator-Agent | BACKUP 安全级别、复制/移动 | 职责描述、路径规则 |
| Auditor-Agent | AUTO 安全级别、验证操作 | 职责描述、验证标准 |
| Fixer-Agent | BACKUP 安全级别、修复操作 | 职责描述、修复范围 |
| Coordinator-Agent | CONFIRM 安全级别、状态维护 | 职责描述、报告模板 |

## 注册自定义角色

在 TASKS.md 中直接使用自定义角色名：

```markdown
- [ ] batch-001
  - 角色: DataPipeline-Agent  ← 自定义角色名
  - 范围: data/input/*.csv → data/output/*.json
  - 安全级别: BACKUP  ← 必须与角色定义一致
  - 并行: true
```

## 验证自定义角色

创建角色后，运行以下检查：

1. **安全级别匹配** — 角色声明的安全级别是否与 TASKS.md 中的一致？
2. **禁止操作明确** — 是否列出了明确的禁止操作？
3. **职责不重叠** — 与现有角色是否有功能冲突？
4. **有验收标准** — 如何判断这个角色完成得好？
