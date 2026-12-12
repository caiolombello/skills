# Rules file section examples

Load this when drafting or auditing the sections of a project rules file and you need a concrete example for each. Versions below are placeholders; read the real ones from the lockfile or manifest.

## 1. Verified stack and useful versions

Specific versions, not "latest": "React `<major>`" beats "React". Read them from the lockfile or manifest instead of copying an example.

```markdown
## Tech Stack
- Runtime: Node <version>, <package manager> <version>
- Language: TypeScript <version>, strict mode, no `any`
- Framework: Next.js <version> (App Router, RSC)
- Styling: Tailwind CSS <version>, `cn()` utility from `@/lib/cn`
- Data: PostgreSQL <version>, Prisma <version>
- Testing: Vitest <version>, Playwright <version>
```

## 2. Commands the task actually needs

The **exact** commands. Agents guess wrong often; telling them saves a bad `npm test` followed by "command failed".

```markdown
## Commands
- Install:        `pnpm install --frozen-lockfile`
- Dev server:     `pnpm dev`
- Build:          `pnpm build`
- Typecheck:      `pnpm typecheck`
- Lint:           `pnpm lint --fix`
- Unit tests:     `pnpm test`
- E2E:            `pnpm test:e2e`
- Single test:    `pnpm test -- path/to/test.spec.ts`
- Format:         `pnpm format`
```

If the project uses `make`, `task`, `just`, or `mise run`, surface those too and note which is the source of truth.

## 3. Code conventions (high leverage)

Short, declarative, scannable. No essays.

```markdown
## Conventions
- Functional components only. No classes.
- Named exports. No default exports.
- Colocate tests: `Button.tsx` → `Button.test.tsx`.
- Use `@/` path alias for imports under `src/`.
- Validation with `zod`. Never hand-roll type guards.
- HTTP errors: throw `AppError(code, message)`, not raw `Error`.
- Prefer `satisfies` over `as` for type narrowing.
```

## 4. Boundaries — what the agent must NOT do (highest leverage)

Rules framed as prohibitions prevent more bad output than rules framed as preferences.

```markdown
## Boundaries
- Never commit `.env*` or files matching `*secret*`, `*credential*`.
- Never modify database schema without explicit approval (ask first).
- Never add runtime dependencies without checking bundle-size impact.
- Never bypass validation on `/api/*` routes.
- Never run `git push --force` on `main`.
- Never edit files under `src/generated/` — they're regenerated from schema.
```

## 5. Patterns / prior art (medium leverage)

Point at one existing example for each recurring pattern. Concrete > abstract.

```markdown
## Patterns
- New API route: model after `src/app/api/users/route.ts`.
- New form: model after `src/components/forms/LoginForm.tsx` (uses `react-hook-form` + `zod`).
- DB query with pagination: `src/lib/db/queries/listUsers.ts`.
- Error boundary: wrap routes with `<AppErrorBoundary>` from `src/components/error-boundary.tsx`.
```

## 6. Architecture (for large repos)

A 5-10 line map so the agent knows where to look without grep-crawling the whole tree.

Prioritize verified invariants, a small domain glossary, and recurring failure paths. Where relevant, identify multiple clients/entry points/providers, shared contracts, remote/local modes, and reverse states such as close/reopen. Do not copy another product's architecture or every possible checklist into a small project.

```markdown
## Architecture
- `src/app/` — Next.js routes (App Router). One folder per route.
- `src/components/` — React components. `ui/` is primitives, `forms/` is form widgets.
- `src/lib/` — Cross-cutting utilities: `db/` (Prisma), `auth/`, `validation/`, `errors.ts`.
- `src/server/` — Server-only code (never imported from client components).
- `prisma/schema.prisma` — Single source of truth for DB schema.
- `scripts/` — One-off scripts. Run via `pnpm tsx scripts/<name>.ts`.
```

## 7. Commit / PR conventions (if enforced)

```markdown
## Commits & PRs
- Conventional Commits: `feat(scope): …`, `fix(scope): …`.
- Subject <= 72 chars, imperative mood.
- One logical change per PR. No drive-by refactors.
- Update `CHANGELOG.md` under `[Unreleased]` for user-visible changes.
```

## 8. Domain glossary (if the domain is non-obvious)

```markdown
## Glossary
- **Tenant** — a customer organization. Top-level isolation boundary.
- **Workspace** — a project within a tenant. Users belong to one tenant, N workspaces.
- **Seat** — a paid user slot. Distinct from "user" (unpaid guests can exist).
```
