from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mini_code.a2a import a2a_delegate, agent_card, recursive_delegate
from mini_code.approval import assess_risk, build_approval_card, render_approval_card
from mini_code.knowledge import kb_search
from mini_code.router import route_task
from mini_code.skills import SkillCatalog
from mini_code.todos import TodoStore
from mini_code.tool_results import format_tool_result_for_model
from mini_code.tools import Tool, ToolRegistry, edit_file, list_files, read_file, search
from mini_code.trace import TraceRecorder
from mini_code.workspace import Workspace, WorkspaceError


class WorkspaceTests(unittest.TestCase):
    def test_resolve_rejects_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(tmp)
            with self.assertRaises(WorkspaceError):
                workspace.resolve("../outside.txt")

    def test_read_search_and_edit_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "hello.txt").write_text("alpha\nbeta\n", encoding="utf-8")
            workspace = Workspace(root)

            listed = list_files(workspace, {"path": ".", "recursive": False})
            self.assertTrue(listed["ok"])
            self.assertEqual(listed["data"]["entries"][0]["path"], "hello.txt")

            content = read_file(workspace, {"path": "hello.txt", "start_line": 2})
            self.assertEqual(content["data"]["lines"][0]["text"], "beta")

            matches = search(workspace, {"query": "alp", "glob": "*.txt"})
            self.assertEqual(matches["data"]["matches"][0]["line"], 1)

            edited = edit_file(
                workspace,
                {
                    "path": "hello.txt",
                    "old_text": "beta",
                    "new_text": "gamma",
                    "expected_replacements": 1,
                },
            )
            self.assertTrue(edited["ok"])
            self.assertEqual((root / "hello.txt").read_text(encoding="utf-8"), "alpha\ngamma\n")

    def test_skill_catalog_reads_discovered_skill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = root / ".agents" / "skills" / "demo"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "---\nname: demo\ndescription: Demo workflow.\n---\nUse the demo workflow.",
                encoding="utf-8",
            )
            catalog = SkillCatalog.discover(Workspace(root))

            self.assertIn('skill name="demo"', catalog.prompt_block())
            loaded = catalog.read({"name": "demo"})
            self.assertTrue(loaded["ok"])
            self.assertIn("Use the demo workflow", loaded["data"]["content"])

    def test_todos_and_tool_result_formatting(self) -> None:
        store = TodoStore()
        result = store.write(
            {
                "merge": False,
                "todos": [
                    {"id": "a", "content": "Inspect project", "status": "in_progress"},
                    {"id": "b", "content": "Write summary", "status": "pending"},
                ],
            }
        )

        self.assertTrue(result["ok"])
        self.assertIn("Inspect project", store.prompt_block())
        formatted = format_tool_result_for_model("todo_write", result)
        self.assertIn("Todo list updated", formatted)
        self.assertNotIn("Inspect project", formatted)

    def test_tool_registry_registers_custom_tool(self) -> None:
        custom_tool = Tool(
            name="hello_tool",
            description="Return a greeting.",
            input_schema={
                "type": "object",
                "properties": {"name": {"type": "string"}},
            },
            handler=lambda args: {
                "ok": True,
                "summary": f"Hello {args.get('name', 'world')}",
                "data": {},
            },
            needs_approval=False,
        )
        registry = ToolRegistry([])

        registry.register(custom_tool)

        self.assertIn("hello_tool", registry.names())
        self.assertIn("hello_tool", {schema["name"] for schema in registry.schemas()})
        self.assertEqual(
            registry.execute("hello_tool", {"name": "MiniCode"})["summary"],
            "Hello MiniCode",
        )
        with self.assertRaises(ValueError):
            registry.register(custom_tool)

    def test_router_kb_search_and_trace(self) -> None:
        route = route_task("总结 RAGENT 项目资料")
        self.assertEqual(route.route, "knowledge")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            (docs / "ragent.md").write_text(
                "\n".join(
                    [
                        "RAGENT uses router, rag, sql, analysis, and answer nodes.",
                        "Small-to-Big retrieval scores child chunks and returns parent chunks.",
                        "The sandbox audits Python code before execution.",
                    ]
                ),
                encoding="utf-8",
            )
            workspace = Workspace(root)
            result = kb_search(workspace, {"query": "Small-to-Big parent chunks", "path": "docs"})
            self.assertTrue(result["ok"])
            self.assertEqual(result["data"]["results"][0]["path"].replace("\\", "/"), "docs/ragent.md")

            trace = TraceRecorder()
            trace.emit("decision", "router", route=route.route)
            trace_path = root / "trace.jsonl"
            trace.save_jsonl(trace_path)
            self.assertIn('"node": "router"', trace_path.read_text(encoding="utf-8"))

    def test_a2a_agent_card_and_delegate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(tmp)

            card = agent_card(workspace, {})
            self.assertTrue(card["ok"])
            self.assertEqual(card["data"]["protocol"], "mini-a2a")
            self.assertIn("knowledge", {item["name"] for item in card["data"]["capabilities"]})
            self.assertIn("recursive_delegate", card["data"]["action_handlers"])

            envelope = a2a_delegate(
                workspace,
                {
                    "task": "总结本地 RAGENT 项目资料",
                    "target_agent": "knowledge",
                    "artifacts": ["output/interview/example.md"],
                },
            )
            self.assertTrue(envelope["ok"])
            self.assertEqual(envelope["data"]["target_agent"], "knowledge")
            self.assertTrue(envelope["data"]["handoff_policy"]["return_evidence"])

    def test_recursive_delegate_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(tmp)
            plan = recursive_delegate(
                workspace,
                {
                    "task": "学习本地 RAGENT 资料并修改代码实现 feature，最后审查风险",
                    "artifacts": ["output/interview/ragent.md"],
                },
            )

            self.assertTrue(plan["ok"])
            data = plan["data"]
            self.assertEqual(data["pattern"], "recursive_agent_harness")
            targets = [item["target_agent"] for item in data["subtasks"]]
            self.assertIn("knowledge", targets)
            self.assertIn("coding", targets)
            self.assertIn("reviewer", targets)

            reviewer = next(item for item in data["subtasks"] if item["target_agent"] == "reviewer")
            self.assertGreaterEqual(len(reviewer["depends_on"]), 1)
            self.assertGreaterEqual(len(data["execution_layers"]), 2)

    def test_approval_card_protocol(self) -> None:
        card = build_approval_card("run_shell", {"command": "git reset --hard"})
        self.assertEqual(card["type"], "approval_card")
        self.assertEqual(card["risk"]["label"], "critical")
        self.assertIn("Approve tool: run_shell", render_approval_card(card))

        write_risk = assess_risk("write_file", {"path": "hello.txt"})
        self.assertEqual(write_risk["label"], "medium")


if __name__ == "__main__":
    unittest.main()
