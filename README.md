# Mini Claude Code

这是一个教学版 coding-agent harness：目标不是复刻 Claude Code 的专有源码，而是把这类工具的核心骨架做小、做清楚、做得能运行。

它包含这些关键部件：

- CLI 入口：接收任务、工作区和运行参数。
- Agent loop：模型输出文本或工具调用，工具结果再回填给模型。
- Tool registry：把 `file_info`、`list_files`、`glob_search`、`read_file`、`search`、`edit_file`、`write_file`、`run_shell` 暴露给模型。
- Pluggable ToolRegistry：新工具只要定义 `Tool(schema, handler, needs_approval)` 并注册，不需要修改 Agent loop。
- Workspace boundary：所有文件操作都被限制在指定工作区内。
- Approval gate：会修改文件或执行 shell 的工具默认需要人工确认。
- Structured tool results：工具统一返回 `{ok, summary, data/error}`，再按工具策略压缩回填给模型。
- Skills support：发现 `SKILL.md` 工作流说明，先把 frontmatter 暴露给模型，按需再读取完整技能。
- Todo tool：复杂任务可以用 `todo_write` 维护本轮会话的任务列表。
- Route + trace：先做轻量任务路由，并可输出 JSONL 节点事件用于回放。
- Small-to-Big local search：`kb_search` 先匹配小块，再返回父块上下文，适合本地资料学习和总结。
- Mini-A2A capability card：`agent_card` 暴露能力、工具、安全边界和输入输出契约，`a2a_delegate` 生成任务委派信封。
- Recursive Harness delegation：`recursive_delegate` 将复杂任务拆成 coding / knowledge / analysis / reviewer 子任务信封，并标注依赖和可并行执行层。
- Approval card protocol：高风险工具不再只是 `y/N`，而是生成可被 CLI/TUI/Web 卡片复用的结构化风险审批卡。
- Provider adapter：内置 Anthropic Messages API 适配器，也有 mock provider 方便无 API key 学习流程。

## 快速运行

在这个目录下运行：

```powershell
cd mini-claude-code
python -m mini_code --provider mock --workspace .. "先看看这个工作区里有什么"
```

使用 Anthropic API 时：

```powershell
$env:ANTHROPIC_API_KEY="你的 key"
$env:ANTHROPIC_MODEL="你的 Claude model id"
python -m mini_code --provider anthropic --workspace .. "阅读这个项目并总结结构"
```

允许自动执行写文件和 shell 工具：

```powershell
python -m mini_code --provider anthropic --workspace .. --auto-approve "创建一个 hello.txt"
```

默认更适合学习：修改类工具会先询问你。

输出一次运行 trace：

```powershell
python -m mini_code --provider anthropic --workspace .. --trace-file traces\run.jsonl "总结项目架构"
```

额外加载技能目录：

```powershell
python -m mini_code --provider anthropic --workspace .. --skill-dir C:\path\to\skills "按某个工作流处理任务"
```

技能目录格式：

```text
skills/
  coding-plan/
    SKILL.md
```

`SKILL.md` 可以带简单 frontmatter：

```markdown
---
name: coding-plan
description: Use for multi-step coding changes.
---

具体工作流说明...
```

## Harness 的核心流程

```mermaid
flowchart TD
    A["User task"] --> B["Build system prompt + project instructions"]
    B --> C["Call LLM provider"]
    C --> D{"Tool calls?"}
    D -- "No" --> E["Print final answer"]
    D -- "Yes" --> F["Approval gate"]
    F --> G["Execute local tool"]
    G --> H["Append tool_result message"]
    H --> C
```

## 为什么这样设计

Claude Code 这类工具通常不是只有一个“提示词”。更重要的是 harness：

- 它决定模型能看见什么上下文。
- 它把模型的意图变成本地工具调用。
- 它负责权限、沙箱、日志和错误恢复。
- 它把工具结果整理回模型可继续推理的消息格式。

你读代码时建议从这些文件开始：

- `mini_code/cli.py`：命令行入口和参数。
- `mini_code/agent.py`：agent loop，整个 harness 的心脏。
- `mini_code/tools.py`：工具定义、审批和执行。
- `mini_code/workspace.py`：路径安全边界。
- `mini_code/llm.py`：Anthropic 和 mock provider 适配。
- `mini_code/tool_results.py`：工具结果结构化和压缩策略。
- `mini_code/skills.py`：技能发现和按需读取。
- `mini_code/todos.py`：会话级 todo 工具。
- `mini_code/router.py`：轻量任务路由。
- `mini_code/trace.py`：节点级 JSONL 事件追踪。
- `mini_code/knowledge.py`：Small-to-Big 本地知识检索。
- `mini_code/a2a.py`：Mini-A2A 能力卡和任务委派信封。
- `mini_code/approval.py`：高风险工具的审批卡协议和风险评分。
- `docs/helixent-study.md`：从 Helixent 学到的设计总结。
- `docs/ragent-v3-fusion.md`：从 RAGENT v3 资料吸收的融合设计。

## 测试

```powershell
python -m unittest discover
```
