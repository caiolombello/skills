# Organization vault: Bitwarden CLI (`bw`) with Bitwarden or Vaultwarden

Use this reference when the credential belongs to an organization, team, or
client and lives in a Bitwarden-compatible vault. Vaultwarden is a self-hosted
server that speaks the Bitwarden API, so the official `bw` client is the CLI for
both. The rules in [SKILL.md](../SKILL.md) still apply: no secret in stdout,
stderr, argv, history, or project files.

Confirm every flag with the installed `bw <command> --help`; a self-hosted
server can lag the client, so do not assume a feature exists because the client
lists it.

## Contents

1. Confirm the target before reading
2. Session handling
3. Find the item without printing secrets
4. Retrieve and consume
5. Create or rotate
6. Commands that need an explicit request
7. Sources

## 1. Confirm the target before reading

```bash
bw status
```

`status` prints `serverUrl`, `userEmail`, and `status` (`unauthenticated`,
`locked`, `unlocked`) and no secret.

- The `serverUrl` must be the organization server named by the user or the
  project rules file. If it is another server, stop. Do not run
  `bw config server`, `bw login`, or `bw logout` to make it match: those change
  which account every other tool on the machine talks to.
- `unauthenticated` or `locked`: stop and ask the user to log in or unlock.
  Do not fall back to another store or to asking for the secret in chat.
- Run `bw` non-interactively through an agent tool: pass `--nointeraction` or
  set `BW_NOINTERACTION=true`. A locked vault then exits non-zero with
  `Vault is locked.` on stderr and nothing on stdout, instead of prompting for
  the master password. Without it even `bw get template item` prompts.
- Start every block that pipes `bw` output with `set -o pipefail`, so a failed
  retrieval stops the pipeline instead of handing the consumer an empty value.
  The examples below assume both.

## 2. Session handling

`bw unlock` prints a session key, and that key is itself a secret: anyone
holding it can read the unlocked vault.

- Never run `bw unlock` or `bw login` through an agent tool, with or without
  `--raw`, and never pass the master password as an argument.
- Never use `--session <key>`; it puts the key in argv. Supply it through the
  `BW_SESSION` environment variable.
- The user unlocks in a private terminal. If the agent's shell does not already
  inherit `BW_SESSION`, receive it through the runtime's private secret channel
  or a protected file (`umask 077`, outside the project) and load it inside the
  command that needs it:

```bash
set +x
BW_SESSION="$(cat "$session_file")" bw --nointeraction sync
```

- `bw lock` invalidates the session and is safe to run when the work is done
  and the user wants it.

## 3. Find the item without printing secrets

`bw list items` and `bw get item` return whole items: passwords, TOTP seeds,
notes, and custom fields. Never run them unfiltered through an agent tool.
Project the output to metadata first:

```bash
set -o pipefail
bw --nointeraction list items --search '<term>' --organizationid '<organization-id>' |
  jq '[.[] | {id, name, organizationId, collectionIds,
              username: .login.username, uris: [.login.uris[]?.uri]}]'
```

- `bw list organizations` and `bw list collections` return names and ids only.
- The CLI reads a local cache. Run `bw sync` before concluding that an item
  does not exist.
- Use the item `id` for retrieval. A search term that matches several items
  fails, and a term that matches the wrong single item succeeds silently.

## 4. Retrieve and consume

Pipe straight into a consumer that documents stdin:

```bash
set -o pipefail
bw --nointeraction get password '<item-id>' |
  docker login '<registry>' --username '<user>' --password-stdin
```

`bw` has no equivalent of `pass-cli run`. Bitwarden Secrets Manager (`bws`) is
a separate product; do not assume a Vaultwarden server offers it. For a
consumer that only reads an environment variable, scope the value to that one
process with an assignment prefix:

```bash
set +x
PGPASSWORD="$(bw --nointeraction get password '<item-id>')" \
  psql -h '<db-host>' -U '<db-user>' -d '<database>' -c '\dt'
```

The value reaches the child's environment, not its arguments. Do not `export`
it in a long-lived shell. A failed substitution leaves the variable empty and
the consumer still runs, so check `bw status` first.

Custom fields come from the item JSON; keep the filter inside the pipeline:

```bash
set -o pipefail
bw --nointeraction get item '<item-id>' |
  jq -r '.fields[] | select(.name == "<field-name>") | .value' |
  '<consumer>' --token-stdin
```

`bw get totp '<item-id>'` prints a live code; treat it as a secret too.

## 5. Create or rotate

`bw create` and `bw edit` accept base64 JSON on stdin, so the secret never
needs to be an argument. Build the JSON in a private temporary file.

```bash
set +x
set -euo pipefail
export BW_NOINTERACTION=true
umask 077
tmpdir="$(mktemp -d)"
trap 'rm -rf -- "$tmpdir"' EXIT

bw generate -ulns --length 32 > "$tmpdir/password"

bw get template item |
  jq --rawfile pw "$tmpdir/password" \
     --arg org '<organization-id>' --arg col '<collection-id>' '
    .type = 1
    | .name = "<service> <purpose>"
    | .organizationId = $org
    | .collectionIds = [$col]
    | .login = {username: "<user>", password: ($pw | rtrimstr("\n")),
                uris: [{uri: "https://<host>"}]}' > "$tmpdir/item.json"

bw encode < "$tmpdir/item.json" | bw create item > "$tmpdir/result.json"
```

- `bw generate` and the `bw create`/`bw edit` responses print the secret.
  Redirect them to the private directory, never to the tool result.
- `jq --rawfile` reads the secret from a file. `jq --arg` would put it in argv;
  use `--arg` only for non-secret ids.
- An item without `organizationId` and `collectionIds` lands in the caller's
  individual vault, where teammates cannot read it and where it leaves with the
  person. Shared credentials go to the organization and the collection the
  team uses; ask which collection instead of guessing.
- To rotate, read the current item, replace only the secret field, and send it
  back with `bw edit item '<item-id>'`. Keep the old credential valid until the
  consumers use the new one, unless the credential is compromised.

## 6. Commands that need an explicit request

Do not run these as part of a lookup or as a troubleshooting step:

| Command | Why |
|---|---|
| `bw export`, `bw send`, `bw serve` | Writes the vault to disk, shares data outside it, or opens a local API over the unlocked vault |
| `bw import`, `bw delete`, `bw move`, `bw share` | Bulk or destructive changes, or a change of who can read an item |
| `bw config server`, `bw login`, `bw logout` | Changes the account and server for every later command |

## 7. Sources

- [Bitwarden CLI documentation](https://bitwarden.com/help/cli/)
- [Vaultwarden](https://github.com/dani-garcia/vaultwarden)
