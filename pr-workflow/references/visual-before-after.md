# Visual changes: before/after images in the PR body

Load this when a PR changes anything a user sees and you need to capture, lay out, upload, and verify before/after images.

The body must show **before and after images side by side**. Reviewers should not have to check out the branch to see the change. Skip it only when nothing rendered changes (pure logic, tests, infra), and say "No visual change" if a template asks.

## 1. Capture comparable pairs

- Work in a private scratch directory, not a shared one: `SCRATCH=$(mktemp -d)`. Screenshots may contain UI data.
- **Before** = the base branch; **after** = the PR head. Never stash or reset the user's work to get the base: render the base from a separate worktree (`git worktree add --detach "$SCRATCH/before" origin/<base>`, see [`using-git-worktrees`](../../using-git-worktrees/SKILL.md)) or reuse the before views captured earlier per [`frontend-development`](../../frontend-development/SKILL.md). Remove the temporary worktree afterwards.
- Same route, data/fixture, viewport width, theme, and interaction state in both images. One pair per affected screen/state; add a narrow (mobile) pair when the change is responsive.
- Use the project's own capture tooling when it exists; otherwise the sibling `frontend-design` runner, with identical flags for both runs:

  ```bash
  node <frontend-design-dir>/scripts/visual_qa.mjs --start "<dev command>" --url <dev url>/<route> \
    --widths 1440 --themes light --no-full-page --out "$SCRATCH/shots/before"   # run in the base worktree
  node <frontend-design-dir>/scripts/visual_qa.mjs --start "<dev command>" --url <dev url>/<route> \
    --widths 1440 --themes light --no-full-page --out "$SCRATCH/shots/after"    # run in the PR branch
  ```

  `<frontend-design-dir>` is the absolute path of the sibling `frontend-design` skill folder. Pick only the relevant images from the run output and copy them to a flat folder with descriptive names (`before-settings-1440.png`, `after-settings-1440.png`). Crop to the changed region when the full page hides it.
- Keep images **outside the repository** (e.g. `$SCRATCH/shots/`). Never commit screenshots to the branch to host them.
- Open and look at every image before using it. Discard blank, loading-spinner, error-page, or mismatched pairs and recapture.
- **Privacy gate:** uploaded attachments are reachable by URL. Use fixtures or test data; never upload images showing real customer data, PII, tokens, internal-only hosts, or secrets. If you cannot avoid it, stop and ask.

## 2. Lay out the body

Add a `## Screenshots` section after `## Summary` (or fill the template's equivalent), one row per screen/state, with alt text that says what is shown:

```markdown
## Screenshots

| Before | After |
|---|---|
| ![Before: settings dialog, 1440px](./before-settings-1440.png) | ![After: settings dialog, 1440px](./after-settings-1440.png) |
| ![Before: settings dialog, 390px](./before-settings-390.png) | ![After: settings dialog, 390px](./after-settings-390.png) |
```

For a new screen with no before state, use a single `After` column and say "New screen". For animations or interactions, attach a short video/GIF instead of a still.

## 3. Upload with the host CLI

**GitHub** — `gh` 2.99 or newer uploads images and videos with `--attach` and rewrites `./file.png` references in the body to the uploaded asset. It is available on github.com and GitHub Enterprise Cloud, not GitHub Enterprise Server. Alt text can follow the path after `#` (`--attach './login.png#The login error state'`). Paths in `--body-file` resolve relative to the body file's directory, so put `body.md` in the same folder as the images:

```bash
gh pr create --base <base> --title "..." --body-file $SCRATCH/shots/body.md --draft \
  --attach $SCRATCH/shots/before-settings-1440.png \
  --attach $SCRATCH/shots/after-settings-1440.png

# Existing PR: same flags on edit (or `gh pr comment --attach` for a follow-up comment)
gh pr edit <n> --body-file $SCRATCH/shots/body.md --attach $SCRATCH/shots/before-settings-1440.png --attach $SCRATCH/shots/after-settings-1440.png
```

If `gh pr create --help` has no `--attach`, the CLI is too old or the host does not support it: create the PR, then tell the user to drag the images into the description in the web UI. Do not host images in the repo or a third-party image host instead.

**GitLab** — `glab mr` has no attach flag. Upload each file through the project uploads API and paste the returned `markdown` into the description:

```bash
before=$(glab api --method POST "projects/:fullpath/uploads" --form "file=@$SCRATCH/shots/before-settings-1440.png" | jq -r .markdown)
after=$(glab api --method POST "projects/:fullpath/uploads" --form "file=@$SCRATCH/shots/after-settings-1440.png" | jq -r .markdown)
# Write the table into the description file using "$before" / "$after", then:
glab mr create ... --description-file $SCRATCH/shots/body.md
```

## 4. Verify

Re-read the published body (`gh pr view <n> --json body -q .body` / `glab mr view <n>`). No `./*.png` local references may remain; every image must point to an uploaded asset. If capture was impossible (app does not run, needs credentials, no fixture), say so explicitly in `## Testing` with the reason. Never present a mockup, an old screenshot, or a different state as the before/after.
