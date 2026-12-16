#!/usr/bin/env python3
"""Validate CoordinatorDB Agent Skills repository structure, manifests, and links.

Checks:
1. All plugin JSON manifests parse cleanly.
2. Every directory under skills/ has a SKILL.md with valid Agent Skills frontmatter
   (name matches directory, <= 64 chars, lowercase alphanumeric + hyphens; description
   non-empty and <= 1024 chars).
3. All relative Markdown links inside SKILL.md, references/*.md, README.md, and AGENTS.md resolve to existing files.
4. Every skill directory under skills/ is listed in README.md.

Returns exit code 0 when all checks pass, or 1 with a detailed list of failures.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")

MANIFEST_FILES = [
    ROOT / ".claude-plugin" / "marketplace.json",
    ROOT / ".claude-plugin" / "plugin.json",
    ROOT / ".cursor-plugin" / "plugin.json",
    ROOT / ".codex-plugin" / "plugin.json",
    ROOT / ".agents" / "plugins" / "marketplace.json",
]


def parse_frontmatter(path: Path) -> tuple[dict[str, str], str]:
    """Parse top-level scalar fields from a SKILL.md YAML frontmatter block."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError(f"{path}: missing opening '---' YAML frontmatter")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError(f"{path}: missing closing '---' YAML frontmatter")
    raw = text[4:end]
    body = text[end + 5 :]

    fields: dict[str, str] = {}
    current_key: str | None = None
    block_lines: list[str] = []

    def flush() -> None:
        nonlocal current_key, block_lines
        if current_key is not None and block_lines:
            fields[current_key] = " ".join(line.strip() for line in block_lines).strip()
        current_key = None
        block_lines = []

    for line in raw.splitlines():
        if not line.strip():
            continue
        if line.startswith((" ", "\t")):
            if current_key is not None:
                block_lines.append(line)
            continue
        flush()
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if val in (">", ">-", "|", "|-"):
            current_key = key
            block_lines = []
        else:
            is_quoted = len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'")
            if is_quoted:
                val = val[1:-1]
            elif ": " in val or " #" in val:
                raise ValueError(
                    f"{path}: unquoted YAML scalar for '{key}' contains ': ' or ' #' — wrap it in quotes"
                )
            fields[key] = val
    flush()
    return fields, body


def check_links(md_path: Path, errors: list[str]) -> None:
    """Ensure every relative file link inside a Markdown file exists on disk."""
    text = md_path.read_text(encoding="utf-8")
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        cleaned = INLINE_CODE_RE.sub("", line)
        for match in LINK_RE.finditer(cleaned):
            target = match.group(1).strip()
            if not target or target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target_path = target.split("#", 1)[0]
            if not target_path:
                continue
            resolved = (md_path.parent / target_path).resolve()
            if not resolved.exists():
                errors.append(f"{md_path.relative_to(ROOT)}:{lineno}: broken link '{target}'")


def main() -> int:
    errors: list[str] = []

    if not SKILLS_DIR.is_dir():
        errors.append("Missing skills/ directory")
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    # 1. Validate JSON manifests.
    for manifest in MANIFEST_FILES:
        if not manifest.is_file():
            errors.append(f"Missing manifest: {manifest.relative_to(ROOT)}")
            continue
        try:
            json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{manifest.relative_to(ROOT)}: invalid JSON ({exc})")
            continue

    # 2. Validate each skill directory under skills/.
    discovered_skills: list[str] = []
    for entry in sorted(SKILLS_DIR.iterdir()):
        if not entry.is_dir():
            continue
        discovered_skills.append(entry.name)
        skill_md = entry / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f"skills/{entry.name}: missing SKILL.md")
            continue
        try:
            fields, body = parse_frontmatter(skill_md)
        except ValueError as exc:
            errors.append(str(exc))
            continue

        name = fields.get("name", "")
        desc = fields.get("description", "")

        if name != entry.name:
            errors.append(f"skills/{entry.name}/SKILL.md: name '{name}' does not match folder '{entry.name}'")
        if not NAME_RE.match(name) or len(name) > 64:
            errors.append(f"skills/{entry.name}/SKILL.md: invalid name '{name}'")
        if not desc:
            errors.append(f"skills/{entry.name}/SKILL.md: missing description")
        elif len(desc) > 1024:
            errors.append(f"skills/{entry.name}/SKILL.md: description exceeds 1024 chars ({len(desc)})")
        if not body.strip():
            errors.append(f"skills/{entry.name}/SKILL.md: empty body")

        check_links(skill_md, errors)
        refs_dir = entry / "references"
        if refs_dir.is_dir():
            for ref in sorted(refs_dir.glob("*.md")):
                check_links(ref, errors)

    # 3. Cross-check skill registration in README.md.
    readme = ROOT / "README.md"
    if not readme.is_file():
        errors.append("Missing README.md")
    else:
        readme_text = readme.read_text(encoding="utf-8")
        for name in discovered_skills:
            if name not in readme_text:
                errors.append(f"README.md: does not list skill '{name}'")
        check_links(readme, errors)

    agents_md = ROOT / "AGENTS.md"
    if agents_md.is_file():
        check_links(agents_md, errors)

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    print(f"OK: validated {len(discovered_skills)} skills and {len(MANIFEST_FILES)} manifests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
