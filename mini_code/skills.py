from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .tool_results import error, ok
from .workspace import Workspace


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    path: Path


class SkillCatalog:
    def __init__(self, skills: list[Skill]) -> None:
        self.skills = skills

    @classmethod
    def discover(
        cls,
        workspace: Workspace,
        extra_dirs: list[str | Path] | None = None,
    ) -> "SkillCatalog":
        dirs = default_skill_dirs(workspace)
        if extra_dirs:
            dirs.extend(Path(path).expanduser() for path in extra_dirs)

        skills: list[Skill] = []
        seen: set[Path] = set()
        for directory in dirs:
            resolved_dir = directory.expanduser()
            if not resolved_dir.is_dir():
                continue
            for child in resolved_dir.iterdir():
                skill_file = child / "SKILL.md"
                if not child.is_dir() or not skill_file.is_file():
                    continue
                resolved_file = skill_file.resolve()
                if resolved_file in seen:
                    continue
                seen.add(resolved_file)
                skills.append(read_skill_frontmatter(resolved_file))
        return cls(skills)

    def prompt_block(self) -> str:
        if not self.skills:
            return ""
        lines = [
            "<skill_system>",
            "Skills are optional workflow packs. If a user request clearly matches a skill, call read_skill before acting.",
            "Load only the skill you need; do not read every skill by default.",
            "<skills>",
        ]
        for skill in self.skills:
            lines.append(
                f'<skill name="{_xml_escape(skill.name)}" path="{_xml_escape(str(skill.path))}">'
            )
            lines.append(_xml_escape(skill.description))
            lines.append("</skill>")
        lines.extend(["</skills>", "</skill_system>"])
        return "\n".join(lines)

    def read(self, args: dict) -> dict:
        name = str(args.get("name") or "").strip()
        path_value = str(args.get("path") or "").strip()
        matches: list[Skill]

        if path_value:
            requested = Path(path_value).expanduser().resolve()
            matches = [skill for skill in self.skills if skill.path.resolve() == requested]
        elif name:
            matches = [
                skill for skill in self.skills if skill.name.lower() == name.lower()
            ]
        else:
            return error("Provide either a skill name or an exact discovered skill path.", "INVALID_SKILL_REQUEST")

        if not matches:
            return error("No discovered skill matched the request.", "SKILL_NOT_FOUND")
        if len(matches) > 1:
            return error(
                "Multiple skills matched this name; retry with an exact path.",
                "AMBIGUOUS_SKILL",
                {"paths": [str(skill.path) for skill in matches]},
            )

        skill = matches[0]
        try:
            content = skill.path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return error(f"Could not read skill: {exc}", "SKILL_READ_FAILED")
        return ok(
            f"Loaded skill {skill.name}.",
            {
                "name": skill.name,
                "path": str(skill.path),
                "content": content,
            },
        )


def default_skill_dirs(workspace: Workspace) -> list[Path]:
    home = Path.home()
    return [
        workspace.root / ".agents" / "skills",
        workspace.root / ".helixent" / "skills",
        workspace.root / ".minicode" / "skills",
        home / ".agents" / "skills",
        home / ".helixent" / "skills",
        home / ".minicode" / "skills",
    ]


def read_skill_frontmatter(path: Path) -> Skill:
    text = path.read_text(encoding="utf-8", errors="replace")
    metadata = parse_frontmatter(text)
    name = metadata.get("name") or path.parent.name
    description = metadata.get("description") or first_paragraph(text)
    return Skill(name=name, description=description, path=path)


def parse_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    lines = text.splitlines()
    metadata: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip().strip("\"'")
    return metadata


def first_paragraph(text: str) -> str:
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("---") or line.startswith("#"):
            if lines:
                break
            continue
        lines.append(line)
    return " ".join(lines)[:500] or "No description provided."


def _xml_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )

