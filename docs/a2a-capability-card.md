# Mini-A2A Capability Card

This project deliberately keeps only one idea from the latest inspiration image: protocolized agent capability.

The image mentions A2A protocol work, Chat SDK action handling, UX component protocols, and agent ecosystems. For this MiniCode project, the most relevant and novel piece is not another UI widget or another tool. It is making a local coding agent describable and delegatable.

## Why This Matters

Most toy coding agents are closed loops:

```text
user -> agent -> tools -> answer
```

Mini-A2A turns MiniCode into a node that another agent, UI, workflow engine, or future SuperAgent can inspect:

```text
orchestrator -> agent_card -> choose capability -> a2a_delegate -> execute or hand off
```

## Added Tools

- `agent_card`: returns name, protocol, capabilities, suggested tools, action handlers, and safety boundaries.
- `a2a_delegate`: creates a structured task envelope for `coding`, `knowledge`, `analysis`, or `reviewer`.
- `recursive_delegate`: creates a parent envelope plus specialist child envelopes with dependency and execution-layer metadata.

## Example Envelope

```json
{
  "protocol": "mini-a2a",
  "source_agent": "MiniCode",
  "target_agent": "knowledge",
  "task": "Study local RAGENT notes and summarize innovations",
  "suggested_tools": ["kb_search", "read_file", "todo_write"],
  "handoff_policy": {
    "preserve_trace": true,
    "return_evidence": true,
    "ask_before_mutation": false
  }
}
```

This is intentionally small, but it gives the project a sharper direction: MiniCode is not only a CLI, it is a protocol-speaking local agent node.

## Recursive Harness Delegation

For complex tasks, `recursive_delegate` applies the Recursive Agent Harness idea without actually spawning processes yet. It produces a plan like:

```text
parent task
  layer 1: knowledge, analysis
  layer 2: coding
  layer 3: reviewer
```

Each child is a normal Mini-A2A envelope, so a future runner can execute the independent layers in parallel and merge through the reviewer.
