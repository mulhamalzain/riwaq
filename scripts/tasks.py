"""Cross-platform task runner. `make <task>` delegates here; on machines without make run
`python scripts/tasks.py <task>`.

Each task stops at the first failing step and exits non-zero.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "services" / "api"
COMPOSE = [
    "docker", "compose",
    "--env-file", str(ROOT / ".env"),
    "-f", str(ROOT / "infra" / "docker-compose.yml"),
]
PNPM_VERSION = "9.15.9"


def pnpm() -> list[str]:
    if shutil.which("pnpm"):
        return ["pnpm"]
    npx = shutil.which("npx") or "npx"
    return [npx, "--yes", f"pnpm@{PNPM_VERSION}"]


def run(cmd: list[str], cwd: Path = ROOT) -> None:
    print(f"\n$ {' '.join(cmd)}  (in {cwd.relative_to(ROOT).as_posix() or '.'})", flush=True)
    code = subprocess.call(cmd, cwd=cwd)  # noqa: S603 - fixed argv, no shell
    if code != 0:
        print(f"FAILED ({code}): {' '.join(cmd)}", flush=True)
        sys.exit(code)


def require_docker() -> None:
    if not shutil.which("docker"):
        print("BLOCKED: docker is not installed; install Docker Desktop first.")
        sys.exit(2)


def py(script: str) -> list[str]:
    return [sys.executable, str(ROOT / "scripts" / script)]


def setup() -> None:
    run([*pnpm(), "install"])
    run(["uv", "sync"], cwd=API)
    hooks()


def hooks() -> None:
    """Use the committed .githooks (pre-push runs `verify`)."""
    run(["git", "config", "core.hooksPath", ".githooks"])


def verify() -> None:
    """Gate before every push: stops at the first failure (run() raises)."""
    lint()
    audit()
    test_api()
    test_web()


def dev() -> None:
    require_docker()
    if not (ROOT / ".env").exists():
        print("BLOCKED: copy .env.example to .env and fill in the values first.")
        sys.exit(2)
    run([*COMPOSE, "up", "--build"])


def audit() -> None:
    run(py("audit_arabic.py"))
    run(py("audit_server_messages.py"))
    run(py("brand_sweep.py"))
    run(py("check_contrast.py"))
    run([*py("gen_tokens.py"), "--check"])
    run([*py("gen_config_types.py"), "--check"])
    run(py("check_tokens_usage.py"))
    run(py("check_rls.py"))
    run(py("check_permissions.py"))
    # Batch 2026-12-16: exactly one Alembic head (alembic lives in the API's environment).
    run(["uv", "run", "python", "../../scripts/check_migration_heads.py"], cwd=API)
    secret_scan()


GITLEAKS_IMAGE = "zricethezav/gitleaks:v8.24.3"


def secret_scan() -> None:
    """Scan git history and the working tree. Uses a local gitleaks or the pinned image."""
    if shutil.which("gitleaks"):
        run(["gitleaks", "git", "--no-banner", "--redact", str(ROOT)])
        run(["gitleaks", "dir", "--no-banner", "--redact", str(ROOT)])
        return
    if not shutil.which("docker"):
        print("BLOCKED: neither gitleaks nor docker is installed; secret scan did not run.")
        sys.exit(2)
    mount = ["docker", "run", "--rm", "-v", f"{ROOT}:/repo", GITLEAKS_IMAGE]
    run([*mount, "git", "--no-banner", "--redact", "/repo"])
    # Working tree too, minus dependency/build folders and the git-ignored local .env.
    run([*mount, "dir", "--no-banner", "--redact", "--config", "/repo/.gitleaks.toml", "/repo"])


def lint() -> None:
    run(["uv", "run", "ruff", "check", "."], cwd=API)
    run(["uv", "run", "ruff", "format", "--check", "."], cwd=API)
    run(["uv", "run", "mypy"], cwd=API)
    run([*pnpm(), "-r", "lint"])
    run([*pnpm(), "-r", "typecheck"])


def test_api() -> None:
    run(["uv", "run", "pytest", "-q"], cwd=API)


def seed() -> None:
    # M9.8c: one demo shop per business type on the running Compose stack (http://localhost:8080).
    run(["uv", "run", "python", "-m", "app.seed"], cwd=API)


def test_web() -> None:
    # Unit tests only. E2E is its own step (PRD 18.6); running it here in parallel with
    # Vitest starved WebKit and caused axe timeouts.
    run([*pnpm(), "-r", "--filter", "!@riwaq/e2e", "test"])


def _api_with_provider(provider: str | None) -> None:
    """Recreate only the api container with AI_PROVIDER set for e2e (fake) or default."""
    env = dict(os.environ)
    if provider:
        env["AI_PROVIDER_COMPOSE"] = provider
    else:
        env.pop("AI_PROVIDER_COMPOSE", None)
    cmd = ["docker", "compose", "--env-file", ".env", "-f", "infra/docker-compose.yml",
           "up", "-d", "--no-deps", "api"]  # fmt: skip
    print("$ AI_PROVIDER_COMPOSE=" + (provider or "") + " " + " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, env=env, check=True)  # noqa: S603 - fixed argv


def test_e2e() -> None:
    # Batch 2026-12-09: timeouts came from the machine paging (measured), not from the app.
    # Refuse to start without enough free memory, and log it during the run.
    sys.path.insert(0, str(ROOT / "scripts"))
    import e2e_guard

    free, minimum = e2e_guard.available_mb(), e2e_guard.min_free_mb()
    print(f"free memory: {free} MB (minimum {minimum} MB)", flush=True)
    problem = e2e_guard.preflight(free, minimum)
    if problem:
        print(problem, flush=True)
        sys.exit(4)
    log = e2e_guard.MemoryLog(ROOT / ".agent" / "e2e-memory.csv")
    log.start()
    # The assistant must never call a real model in e2e (PRD 10.5): fake provider for the run.
    _api_with_provider("fake")
    try:
        run([*pnpm(), "--filter", "@riwaq/e2e", "exec", "playwright", "test"])
    finally:
        log.stop()
        _api_with_provider(None)


# Owner item 2026-12-13: the real-key check is a separate, manual command (never in tests or CI):
# 6 injection cases, 4 refusals and 10 sampled commands; no busy retries (they spend quota) and
# 13 s between cases (a case may call twice) to stay under GEMINI_RPM=10.
GEMINI_EVAL_IDS = "i01,i04,i07,i10,t01,t04,c103,c104,c187,c195"


def eval_gemini() -> None:
    out = ROOT / ".agent" / "evals-gemini-20.json"
    run(
        ["uv", "run", "python", "../../evals/ai/run_evals.py", "--provider", "gemini",
         "--ids", GEMINI_EVAL_IDS, "--sample", "10", "--delay", "13", "--busy-retries", "0",
         "--out", str(out)],
        cwd=API,
    )  # fmt: skip


def build() -> None:
    run([*pnpm(), "-r", "build"])


def not_yet(milestone: str) -> Callable[[], None]:
    def _task() -> None:
        print(f"NOT IMPLEMENTED: arrives in {milestone}.")
        sys.exit(3)

    return _task


def test_all() -> None:
    # PRD 18.6 order. Steps that don't exist yet fail loudly instead of being skipped.
    audit()
    lint()
    test_api()
    test_web()
    test_e2e()
    not_yet("M8 (evals)")()


TASKS: dict[str, Callable[[], None]] = {
    "setup": setup,
    "dev": dev,
    "audit": audit,
    "lint": lint,
    "test-api": test_api,
    "test-web": test_web,
    "build": build,
    "test-e2e": test_e2e,
    "eval-gemini": eval_gemini,
    "seed": seed,
    "test-all": test_all,
    "verify": verify,
    "hooks": hooks,
}


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in TASKS:
        print("usage: python scripts/tasks.py {" + "|".join(TASKS) + "}")
        sys.exit(64)
    TASKS[sys.argv[1]]()


if __name__ == "__main__":
    main()
