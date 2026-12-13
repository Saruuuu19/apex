## Summary

<!-- Briefly describe what this PR does and why. -->

## Changes

- 

## Verification

<!-- Describe how you verified the changes (tests run, manual checks, screenshots for UI). -->

- [ ] Backend: `uv run ruff check --select I .` & `uv run ruff check .`
- [ ] Backend: `uv run pytest` (if backend changed)
- [ ] Backend: `uv run alembic upgrade head` & `uv run alembic check` on fresh SQLite (if schema changed)
- [ ] Frontend: `pnpm lint` & `pnpm build` (if frontend changed)
- [ ] Docker: `docker compose config --quiet` & `docker compose build backend` (if Docker changed)
