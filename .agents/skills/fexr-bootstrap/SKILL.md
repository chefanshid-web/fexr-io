---
name: fexr-bootstrap
description: Use when the user asks to start the FLEXIR.AI backend stack, launch Docker services, run Alembic database migrations, or execute and verify the pytest suite.
---

# FLEXIR.AI Bootstrap Skill

## When to Use
- User asks to "start backend", "bootstrap FLEXIR.AI", "bootstrap Fexr", "run migrations", "verify tests", or "spin up the environment".

## Steps

1. Open terminal in the directory containing `docker-compose.yml`.
2. Run `docker compose up --build -d`
3. Verify containers are healthy:
   ```bash
   docker compose ps
   ```
4. Run database migrations:
   ```bash
   docker compose exec api alembic upgrade head
   ```
5. Run the test suite:
   ```bash
   docker compose exec api pytest -v
   ```
6. Report back to the user:
   - Interactive Docs URL: `http://localhost:8000/docs`
   - Test results: total tests passed, failed, and execution time.

## If a Step Fails
- **Stop immediately.**
- Report the exact CLI error output.
- Do **NOT** attempt to modify code or migrations automatically without user instruction.

