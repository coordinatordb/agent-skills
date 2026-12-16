# Contributing to CoordinatorDB Agent Skills

Contributions that keep these skills accurate, concise, and aligned with CoordinatorDB are welcome.

## Guidelines

1. **Follow the [Agent Skills specification](https://agentskills.io/).**
   - Each skill lives in `skills/<skill-name>/SKILL.md`.
   - `name` must match the folder name (`^[a-z0-9]+(-[a-z0-9]+)*$`, max 64 chars).
   - `description` must be non-empty (max 1024 chars), valid YAML (quote values containing `: ` or ` #`), and clearly state what the skill covers and when agents should trigger it.
2. **Use progressive disclosure.**
   - Keep `SKILL.md` short and scannable (core guardrails + routing table).
   - Place detailed syntax, tables, XML schemas, and examples in `references/*.md`.
3. **Verify every technical claim against CoordinatorDB.**
   - Check SQL keywords (`CHANGE TABLE`, `UNION ALL`/`DISTINCT`, `REALIZED`/`ALIAS`), table engines (`MergeColumns`, `Memory`), settings, error codes, `system.*` tables, and Rust APIs directly against the CoordinatorDB repository and [coordinatordb.com/docs](https://coordinatordb.com/docs).
   - Prefer short `Wrong` vs. `Right` snippets over long prose.
4. **Keep documentation in sync.**
   - Register any new skill in [README.md](README.md) and record notable changes in [CHANGELOG.md](CHANGELOG.md).
   - Follow the additional repository rules in [AGENTS.md](AGENTS.md).

## Local Validation

Before opening a pull request, run:

```bash
python3 scripts/validate_skills.py
```

## Pull Request Checklist

- [ ] `python3 scripts/validate_skills.py` passes with zero errors
- [ ] All SQL, XML, CLI, HTTP, and Rust examples are verified against CoordinatorDB
- [ ] Relative links in `SKILL.md`, `references/*.md`, and `README.md` resolve cleanly
- [ ] Notable changes are added under `[Unreleased]` in `CHANGELOG.md`
