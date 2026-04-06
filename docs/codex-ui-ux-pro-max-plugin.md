# Repo-Scoped Codex Plugin: ui-ux-pro-max

This repository now includes a repo-local Codex plugin wrapper for the upstream `nextlevelbuilder/ui-ux-pro-max-skill` project.

## Locations

- Plugin root: `plugins/ui-ux-pro-max`
- Plugin manifest: `plugins/ui-ux-pro-max/.codex-plugin/plugin.json`
- Skill file: `plugins/ui-ux-pro-max/skills/ui-ux-pro-max/SKILL.md`
- Marketplace registration: `.agents/plugins/marketplace.json`

## Notes

- This installation is repo-scoped only. It does not install anything globally.
- Codex may need a restart or reload to discover the local marketplace entry.
- Once discovered, reference the skill as `ui-ux-pro-max` for future frontend and web UI/UX tasks.
- The wrapped plugin is isolated from FinanceAgentMVP runtime code and does not change application behavior.
