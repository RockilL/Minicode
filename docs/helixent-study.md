# Helixent Study Notes

Source studied: https://github.com/MagicCube/helixent

Helixent is a Bun/TypeScript coding-agent project. Its useful lesson is not one magic prompt, but a clean harness shape:

1. Foundation layer
   - Model abstraction hides Anthropic/OpenAI-compatible provider details.
   - Message is the single transcript shape moving through the system.
   - Tool definitions pair names, schemas, and executable functions.

2. Agent loop layer
   - Runs a ReAct loop: think, act, observe.
   - Streams assistant progress and tool messages.
   - Executes tool calls concurrently when possible.
   - Supports middleware hooks around agent run, model calls, and tool calls.

3. Coding-agent layer
   - Wires domain tools such as file reads, grep/glob search, patching, shell commands, and path moves.
   - Adds approval middleware for risky tools.
   - Adds a todo tool for complex work.
   - Loads project guidance from `AGENTS.md`.

4. Skills and context management
   - Skills are discovered from several skill directories.
   - Only skill frontmatter is placed into the prompt first.
   - The full skill file is loaded only when the task matches it.

5. Tool result discipline
   - Tool outputs are normalized to structured success/error values.
   - Results are summarized or truncated before going back into model context.
   - Different tools get different result-size policies.

## What We Added To MiniCode

- Structured tool results via `mini_code/tool_results.py`.
- Runtime prompt context via `ToolRegistry.prompt_context()`.
- Skill discovery and `read_skill` via `mini_code/skills.py`.
- Session todo state and `todo_write` via `mini_code/todos.py`.
- Extra coding tools: `file_info` and `glob_search`.
- Prompt rules that encourage discovery before edits, search before assumptions, and todo tracking for complex tasks.

## What We Did Not Add Yet

- Full async streaming.
- Parallel tool execution.
- A formal middleware interface with every hook.
- Unified-diff `apply_patch`.
- Persistent config and model profiles.
- A TUI.

Those are natural next steps, but leaving them out keeps this educational Python version small enough to read in one sitting.

