# RAGENT v3 Fusion Notes

Local source used: `output/interview/测开与AI项目面试题标准答案分点详解版.md`, section "RAGENT 项目源码拷打专题".

The actual `ragent_v3` source tree was not present in this workspace, but the notes describe enough architecture to extract reusable ideas.

## Useful Ideas

1. Node graph orchestration
   - RAGENT v3 uses a router node, then routes to RAG, SQL, analysis, chitchat, and answer nodes.
   - MiniCode now has a lightweight `route_task()` classifier that adds route hints to the prompt.

2. Small-to-Big retrieval
   - RAGENT v3 retrieves precise child chunks, then returns parent chunks for fuller context.
   - MiniCode now has `kb_search`, which scores child windows and returns parent context with source paths and line ranges.

3. Unified model gateway
   - RAGENT v3 centralizes model calls through a LiteLLM/OpenAI-compatible gateway.
   - MiniCode already keeps provider logic behind `LLMClient`; the next step is adding model profiles.

4. Safe execution
   - RAGENT v3 describes AST checks, Docker resource limits, eBPF audit, and API scopes.
   - MiniCode keeps shell/write tools behind approval today; a future `python_sandbox` should follow this layered model.

5. Observability
   - The RAGENT notes emphasize latency, route-specific metrics, model timing, RAG timing, and traceability.
   - MiniCode now has `TraceRecorder` and `--trace-file` for JSONL event replay.

## Fusion Design

The upgraded MiniCode loop is:

```text
user task
  -> route_task
  -> build prompt with route + skills + todos + trace summary
  -> model.call
  -> tool calls
  -> structured tool result compression
  -> trace JSONL
```

This keeps the project small but introduces three production-style properties:

- The agent has an explicit route hint instead of a totally free-form loop.
- Document study has a local retrieval path instead of raw file dumping.
- Runs can be replayed from structured trace events.
- Complex work can be decomposed into Mini-A2A child envelopes through `recursive_delegate`.

## Next Upgrade Ideas

- Add model profiles similar to a mini LiteLLM registry.
- Add a guarded `python_sandbox` with AST checks and strict timeout.
- Add route-specific metrics such as model duration, tool duration, and error counts.
- Add a `bench` command for mock load testing of the harness itself.
