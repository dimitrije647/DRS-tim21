# Git Workflow — `main` only

The team works on **one branch: `main`**. There are no long-lived feature branches and no
required pull requests. Everyone pulls often, commits small tested changes and pushes
directly to `main`.

> Because changes are pushed directly, **GitHub Actions checks them only after they are
> already on `main`**. CI does not prevent a broken commit from landing; it tells you
> afterwards. That is why testing **before** pushing is mandatory, and why a red CI run on
> `main` is everyone's top priority.

## First-time setup (done once, manually, by one member)

```powershell
cd "$HOME\OneDrive\Documents\GitHub\DRStim21"
git init -b main
git add .
git status            # check: no .env, node_modules, __pycache__, dist
git commit -m "chore: initial project setup"
git remote add origin https://github.com/<organisation>/<repository>.git
git push -u origin main
```

The others clone the repository and follow the README to start the stack.

## Daily workflow

Before starting work:

```powershell
git status
git pull --rebase origin main
docker compose up --build -d                  # if dependencies or Dockerfiles changed
docker compose exec engine flask db upgrade   # if new migrations arrived
```

After completing and testing a small functional change:

```powershell
git status
git add <relevant-files>
git commit -m "feat: descriptive message"
git pull --rebase origin main
git push origin main
```

If `git pull --rebase` brought in new commits, re-run the tests that cover your change
before pushing.

## Rules

1. **Small and frequent commits.** One logical change per commit (an endpoint, a model +
   migration, a page). Push at least daily; do not sit on large unpushed work.
2. **Test before pushing.** At minimum the checks for the part you changed:

   ```powershell
   docker compose exec engine pytest
   cd client; npm run lint; npm run typecheck; npm run build; cd ..
   ```

3. **Stage only intended changes.** Use `git add <file>` (or `git add -p`), never a blind
   `git add .` after the first commit. Check `git status` and `git diff --staged`.
4. **Coordinate before editing shared files** (see [DEPENDENCIES.md](DEPENDENCIES.md#shared-files--coordinate-before-editing)):
   announce, keep it small, push it on its own.
5. **Database migrations one at a time** (see [DEPENDENCIES.md](DEPENDENCIES.md#database-migrations)).
6. **Never force-push to `main`** (`git push --force` / `-f` / `--force-with-lease`).
   Never rewrite commits that are already pushed.
7. **Never commit secrets.** `.env`, keys, passwords and tokens stay local. If a secret is
   committed, tell the team immediately and rotate it; removing the file in a later commit
   is not enough.
8. **If `main` is broken** (CI red, or the stack does not start): the author fixes it
   **immediately** or reverts their commit (`git revert <sha>`, then push). Tell the team
   in the chat as soon as you notice. Nobody pushes unrelated work on top of a broken `main`
   unless it is the fix.

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/):

```text
<type>(<scope>): <short summary in imperative mood>
```

| Type | Use for |
| --- | --- |
| `feat` | a new feature |
| `fix` | a bug fix |
| `refactor` | code change without behaviour change |
| `test` | adding or fixing tests |
| `docs` | documentation only |
| `chore` | tooling, dependencies, configuration |
| `ci` | GitHub Actions |
| `build` | Docker and build changes |

Scopes: `auth`, `users`, `admin`, `locations`, `interactions`, `catches`, `notifications`,
`reports`, `weather`, `engine`, `client`, `db`, `docker`, `ci`, `docs`.

```text
feat(auth): add login endpoint with JWT access token
feat(db): add catch_records table
fix(locations): invalidate popular-locations cache after rating
test(weather): cover circuit breaker open state
```

## Resolving conflicts

`git pull --rebase` replays your local commits on top of `main`. If a commit conflicts:

```powershell
git status                    # lists conflicted files
# edit each file: keep both sides' intent, remove the <<<<<<< ======= >>>>>>> markers
git add <resolved-file>
git rebase --continue         # repeat until the rebase finishes
# run the tests, then:
git push origin main
```

- Unsure? `git rebase --abort` restores the state before the pull; ask the file's owner.
- `client/package-lock.json`: do not edit it by hand. Resolve `package.json` first, then run
  `npm install` in `client/` to regenerate the lock file and `git add` both files.
- Migrations: never merge two migration files by hand; follow the migration rule.
- If `git push` is rejected because `main` moved: `git pull --rebase origin main`, re-test, push.

## What CI runs

On every push to `main` (and manually via *Run workflow*): frontend lint, type check and
build; backend tests against PostgreSQL and Redis; migration upgrade/downgrade/drift check;
seed command check; OpenAPI validation; Docker Compose configuration validation.
See `.github/workflows/ci.yml`.
