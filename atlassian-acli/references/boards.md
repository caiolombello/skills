# Jira projects, boards and sprints with acli

Load this when listing projects, finding a board ID, or traversing board to sprint to work items.

## Projects

```bash
# List all projects visible to the user
acli jira project list --paginate

# List recently viewed projects (up to 20)
acli jira project list --recent

# List projects with JSON output
acli jira project list --limit 50 --json
```

## Boards

Board commands manage Jira boards (Scrum / Kanban). Most board subcommands require a board ID (`--id`), so the first step is usually `search` to discover it.

### Discover boards

```bash
# List all boards (human-readable table)
acli jira board search

# JSON output for piping to jq (preferred in agent context)
acli jira board search --json

# Search boards by name (partial match, case-insensitive)
acli jira board search --name "Platform" --json

# Filter by project key
acli jira board search --project-key ABC --json

# Filter by board type
acli jira board search --type scrum --json
acli jira board search --type kanban --json
```

**Extracting the board ID from JSON:**
```bash
board_id=$(acli jira board search --name "Squad Platform" --json | jq -r '.values[0].id')
```

### Get board details

```bash
acli jira board get --id 123
acli jira board get --id 123 --json
```

Key fields in the JSON response:
- `id` — numeric board ID
- `name` — display name
- `type` — `"scrum"` or `"kanban"`
- `location` — project or filter context
- `self` — REST API URL

### List projects linked to a board

```bash
acli jira board list-projects --id 123 --json
```

**Pitfall:** This does **not** list all Jira projects globally. It returns only the project(s) associated with the given board ID. For a global project list, use `acli jira project list`.

### List sprints linked to a board

Only meaningful for **Scrum** boards. Kanban boards may return empty results.

```bash
# List sprints for a board
acli jira board list-sprints --id 123 --json

# Limit results
acli jira board list-sprints --id 123 --limit 10 --json

# Paginate through all sprints
acli jira board list-sprints --id 123 --paginate --json
```

### Board → Sprint → Workitem workflow

A common agent pattern is to traverse from a board to its active sprints and then to the workitems:

```bash
# 1. Find the board ID
board_id=$(acli jira board search --name "Squad Platform" --json | jq -r '.values[0].id')

# 2. List active / future sprints for that board
acli jira board list-sprints --id "$board_id" --json | jq -r '.values[] | select(.state != "closed") | {id, name, state}'

# 3. List workitems in a specific sprint (use the sprint ID from step 2)
acli jira workitem search --jql "sprint = 456" --json

# Alternative: list workitems directly for the board using JQL
acli jira workitem search --jql "project = ABC AND sprint in openSprints()" --json
```

### Board pitfalls

1. **Board IDs are numeric, not human-readable.** You almost always need `search` first.
2. **`list-sprints` only works for Scrum boards.** Kanban boards do not have sprints; the command may return an empty list or error.
3. **Board names are not unique.** Two projects can each have a board named "Backlog". Always verify the `projectKey` or `location` in the search result before picking an ID.
4. **`list-projects` scope is the board, not global.** If a board spans multiple projects (e.g., via a filter), all linked projects are returned; if the board is single-project, only that one is returned.
5. **Sprint state values:** `"future"`, `"active"`, `"closed"`. Use `select(.state == "active")` in jq to find the currently running sprint.
6. **Large boards with many sprints:** always use `--json` and pipe to `jq`. Human-readable tables truncate or wrap badly with long board names.
