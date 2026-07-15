# Approval Card Protocol

This is the one UI-inspired idea borrowed from the latest project image: define an approval component protocol instead of hard-coding a CLI-only prompt.

The image mentions `ux_components` style protocols, Widget platforms, and secondary confirmation for risky operations. MiniCode applies that idea to tool approval.

## Before

```text
Run this tool? [y/N]
```

This is simple, but it cannot be reused by a TUI, browser extension, ChatKit-style UI, or Feishu card.

## Now

Mutating tools create an `approval_card`:

```json
{
  "type": "approval_card",
  "version": "1.0",
  "title": "Approve tool: run_shell",
  "tool": "run_shell",
  "risk": {
    "level": 3,
    "label": "high",
    "reasons": ["Shell commands can read or mutate local state."]
  },
  "actions": [
    {"id": "approve_once", "label": "Approve once"},
    {"id": "deny", "label": "Deny"}
  ]
}
```

The CLI renders this as text today. A future TUI or web client can render the same card as a proper approval widget.

