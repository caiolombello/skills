# On-demand setup

Install a small core, then let a hook suggest the rest of the library.

## 1. Install the core

Use [`codex-keep.txt`](../../install-manifests/codex-keep.txt), which includes this skill. List extra
skills this machine uses every week in `codex-keep.local.txt`.

Add the hook before removing links to other skills. Without it, a removed skill
is hard for the agent to find.

## 2. Add the hook

Both clients send the prompt as JSON on stdin and add plain stdout to the
context. Merge the entry into the existing `hooks` object; other hooks stay.

| Client | File |
| --- | --- |
| Claude Code | `~/.claude/settings.json` |
| Codex | `~/.codex/hooks.json`, then review and trust it with `/hooks` |

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 -B \"$HOME/.agents/skills/search-skill-catalog/scripts/find_skill.py\" --hook",
            "timeout": 5
          }
        ]
      }
    ]
  }
}
```

Point the command at the skills folder **that client** reads. The hook leaves out
skills installed beside the script, because the client already lists those.

Check it without a client:

```sh
echo '{"prompt":"pods stuck in CrashLoopBackOff"}' |
  python3 ~/.agents/skills/search-skill-catalog/scripts/find_skill.py --hook
```

No output means that no uninstalled skill matched, or that the library was not
found. Run the script with `--list` to tell the two apart.

To undo, remove that one entry.

## Languages

Skills are written in English. [`assets/aliases.json`](../assets/aliases.json) maps common words from other
languages to English search terms. It ships with Portuguese and a few English synonyms. To add a language,
add a key with lowercase, accent-free words.

## Privacy

The hook runs locally and reads only `SKILL.md` files and the alias table. It does
not store the prompt, write files, or use the network.

## What was measured

Claude Code 2.1.357, Sonnet at medium effort, short advice requests in Portuguese,
December 2026. Each run used an isolated project directory. A run counts when the
agent loaded the expected skill, and every expected skill was outside the core.

| Setup | Loaded the right skill |
| --- | --- |
| Whole library installed | 17 of 30 |
| Core and hook | 16 of 24 |
| Whole library and a rules-file line | 13 of 18 |
| Core and a rules-file line | 2 of 12 |
| Core and this skill, no hook or rule | 0 of 6 |
| Whole library, names only for the tail | 1 of 6 |
| Names only for the tail and a rules-file line | 6 of 18 |

On the six tasks written after the design was fixed, the hook setup scored 6 of 12
and the whole library 4 of 12. Across all 12 tasks, the hook cost about 20 to 25% less per run than the
whole library. No setup loaded a skill for the trivial control questions.

Read this as a direction, not a benchmark: the samples are small, one model was
tested, and 12 of the 24 hook runs used an earlier prototype with the same search.
The length scaling was added after these runs. It does not change prompts of
twelve or fewer distinct terms, and longer prompts were checked offline only.
Codex shares the documented hook contract, but no Codex run was made.

On 80 real prompts from one machine, the hook printed a hint for 13. Whether each
hint was useful was not reviewed.
