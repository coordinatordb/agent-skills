# AGENTS.md

Guidelines for maintaining the `coordinatordb/agent-skills` repository.

## Structure

- Every skill lives in `skills/<skill-name>/` and must include a `SKILL.md` file conforming to the [Agent Skills specification](https://agentskills.io).
- Keep `SKILL.md` focused and scannable (roughly 80–200 lines): put core rules, hard guardrails, and a routing table at the top, and push detailed syntax, configuration schemas, and examples into `references/*.md`.
- Every new skill directory must also be documented in `README.md`.

## Frontmatter Rules

- `name`: lowercase ASCII letters, digits, and single hyphens only (`^[a-z0-9]+(-[a-z0-9]+)*$`), max 64 characters, exact match with parent folder name.
- `description`: non-empty, max 1024 characters. Front-load clear trigger terms (`CoordinatorDB`, `coordinator-db`, `MergeColumns`, `CHANGE TABLE`, etc.) and list distinct task branches so agents activate the right skill reliably.
- `license`: `Apache-2.0`.

## Content Standards

- Write all repository content in clear, direct English.
- Describe CoordinatorDB strictly using its own terminology (`CHANGE TABLE`, `MergeColumns`, `Memory`, `REALIZED`, `system.table_catalog`, `system.data_parts`, `Playground`, `data skipping index`). Never mention competing columnar database products.
- Prefer concrete `Wrong` vs `Right` SQL/XML/Rust snippets over abstract prose.
- Verify every SQL keyword, setting name, error code, XML tag, and Rust method against the CoordinatorDB source repository and `coordinatordb.com/docs`.
- Keep each fact in a single authoritative skill/reference file; cross-reference sibling skills instead of duplicating large tables.

## Validation

Before opening a pull request, validate manifests, frontmatter, and relative links:

```bash
python3 scripts/validate_skills.py
```
