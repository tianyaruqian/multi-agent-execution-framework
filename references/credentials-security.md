# 凭证与密钥管理

Agent 在执行过程中可能接触到 API Key、Token、密码等敏感信息。本文件定义安全处理规则。

## 禁止行为

1. **不硬编码** — 不在任何 .md、.csv、报告文件中写入真实凭证
2. **不输出** — 不在执行报告、问题报告中打印完整密钥（可显示前 4 位和后 4 位）
3. **不共享** — 不通过聊天、日志、错误报告发送凭证内容
4. **不提交** — 不在 Git 中提交包含凭证的文件（.gitignore 已排除 .env）

## 允许的引用方式

```markdown
# ✅ 正确: 只引用占位符
FIRECRAWL_API_KEY: fc-**** (已配置)
PADDLEOCR_TOKEN: pa**** (已配置)

# ❌ 错误: 打印完整密钥
FIRECRAWL_API_KEY: fc-abc123def456ghi789
```

## 凭证存储位置

| 类型 | 推荐位置 | 说明 |
|------|---------|------|
| 环境变量 | `~/.bashrc` / `~/.zshrc` / `$env:` | 系统级或用户级环境变量 |
| .env 文件 | 项目根目录 `.env` | 不被 Git 跟踪 |
| 密钥管理器 | macOS Keychain / Windows Credential Manager | 最高安全级别 |

## Agent 操作规范

当 Agent 需要访问凭证时：

```markdown
1. 检查对应环境变量是否存在
   - bash: `[[ -n "$API_KEY" ]]`
   - PowerShell: `$null -ne $env:API_KEY`
2. 如果不存在 → 输出提示，要求用户配置
3. 如果存在 → 直接使用，不打印值
4. 如果配置错误 → 报告错误但不暴露密钥
```

## 网络操作安全边界

| 操作 | 安全级别 | 说明 |
|------|---------|------|
| GET 公开 API | AUTO | 无需认证的只读查询 |
| POST 带 Token 的 API | BACKUP | 需备份请求上下文 |
| 上传文件到外部服务 | CONFIRM | 必须人工确认 |
| 下载大文件 (>100MB) | BACKUP | 先备份再操作 |

## Git 中的凭证保护

`.gitignore` 已排除以下模式：

```
.env
.env.*
!.env.example
*.key
*.pem
```

> **注意**：不使用过宽的 `*secret*`、`*credential*` 模式，避免误忽略安全文档或无敏感值模板。

如果不小心提交了凭证：

```bash
# 立即移除
git rm --cached .env
git commit -m "chore: remove .env from tracking"
```
