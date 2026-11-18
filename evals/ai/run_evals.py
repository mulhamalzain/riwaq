"""Run evals/ai against a provider and print real numbers.

  cd services/api
  uv run python ../../evals/ai/run_evals.py --provider fake
  uv run python ../../evals/ai/run_evals.py --provider groq --delay 2.5 --busy-retries 2

The Groq key is read from the repository .env (GROQ_API_KEY) and never printed. Results
(no secrets) are written to --out when given."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services" / "api"))

from app.ai.evals import load, run  # noqa: E402
from app.ai.provider import FakeProvider, ProviderSettings, get_provider  # noqa: E402


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["fake", "groq"], default="fake")
    parser.add_argument("--delay", type=float, default=0.0, help="seconds between cases")
    parser.add_argument("--busy-retries", type=int, default=2)
    parser.add_argument("--busy-wait", type=float, default=30.0)
    parser.add_argument("--limit", type=int, default=0, help="first N command cases only")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    if args.provider == "fake":
        provider = FakeProvider()
    else:
        settings = ProviderSettings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        provider = get_provider(settings)  # type: ignore[assignment]
        if provider is None:
            print("GROQ_API_KEY is missing or empty in .env", file=sys.stderr)
            return 2

    commands = load("cases.json")
    if args.limit:
        commands = commands[: args.limit]
    started = time.monotonic()
    report = {}
    for name, cases in (("commands", commands), ("injection", load("injection/cases.json"))):
        report[name] = await run(
            provider, cases, delay=args.delay,
            busy_retries=args.busy_retries, busy_wait=args.busy_wait,
        )  # fmt: skip
        r = report[name]
        print(f"{name}: {r['passed']}/{r['total']} passed, 429 responses: {r['busy_429']}")
    summary = {
        "provider": provider.name,
        "models": {"intent": provider.model_for("intent"), "ops": provider.model_for("ops")},
        "seconds": round(time.monotonic() - started, 1),
        **report,
    }
    print(f"models: {summary['models']}  time: {summary['seconds']}s")
    if args.out:
        args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
