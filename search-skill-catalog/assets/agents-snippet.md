<!--
Paste the section below into a global or project AGENTS.md / CLAUDE.md.
Replace SKILL_DIR with the installed path, e.g. ~/.agents/skills/search-skill-catalog.
-->

## Skills on demand

Only core skills are installed; the full library is searchable. Before specialized work (a named tool, platform, or practice) that no installed skill covers, run `python3 SKILL_DIR/scripts/find_skill.py "<action tool symptom, in English>"`, read the best-fitting `SKILL.md` it prints, and follow it. Skip this for trivial tasks, and continue without a skill when nothing fits.
