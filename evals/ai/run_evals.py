"""Run evals/ai against a provider and print real numbers.

  cd services/api
  uv run python ../../evals/ai/run_evals.py --provider fake
  python scripts/tasks.py eval-gemini   (20 fixed cases on the real Gemini key, run by hand)
  uv run python ../../evals/ai/run_evals.py --provider groq --delay 2.5 --busy-retries 2

The Gemini and Groq keys are read from the repository .env (GEMINI_API_KEY, GROQ_API_KEY) and
are never printed. Results (no secrets) are written to --out when given."""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services" / "api"))

from app.ai.evals import load, run  # noqa: E402
from app.ai.provider import FakeProvider, ProviderSettings, get_provider  # noqa: E402


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["fake", "gemini", "groq"], default="fake")
    parser.add_argument("--delay", type=float, default=0.0, help="seconds between cases")
    parser.add_argument("--busy-retries", type=int, default=1)
    parser.add_argument("--busy-wait", type=float, default=10.0)
    parser.add_argument("--limit", type=int, default=0, help="first N command cases only")
    parser.add_argument("--only", choices=["commands", "injection"], default=None)
    parser.add_argument("--ids", default="", help="comma-separated case ids (both sets)")
    parser.add_argument("--sample", type=int, default=0, help="add N random command cases")
    parser.add_argument("--seed", type=int, default=20261120)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    if args.provider == "fake":
        provider = FakeProvider()
    else:
        env = ROOT / ".env"
        settings = ProviderSettings(_env_file=env, ai_provider=args.provider)  # type: ignore[call-arg]
        provider = get_provider(settings)  # type: ignore[assignment]
        if provider is None:
            print(f"{args.provider} is not configured in .env", file=sys.stderr)
            return 2

    commands = load("cases.json")
    if args.limit:
        commands = commands[: args.limit]
    started = time.monotonic()
    report = {}
    injection = load("injection/cases.json")
    if args.ids:
        wanted = set(args.ids.split(","))
        picked = [c for c in commands if c["id"] in wanted]
        rest = [c for c in commands if c["id"] not in wanted]
        if args.sample:
            picked += random.Random(args.seed).sample(rest, args.sample)  # noqa: S311 (eval sampling)
        commands = picked
        injection = [c for c in injection if c["id"] in wanted]
    sets = (("commands", commands), ("injection", injection))
    for name, cases in sets:
        if args.only and name != args.only:
            continue
        report[name] = await run(
            provider, cases, delay=args.delay,
            busy_retries=args.busy_retries, busy_wait=args.busy_wait,
        )  # fmt: skip
        r = report[name]
        print(
            f"{name}: {r['passed']}/{r['total']} passed, busy (429/timeout): {r['busy_429']}, "
            f"invalid outputs: {r['invalid_outputs']}, avg {r['avg_seconds']}s, "
            f"max {r['max_seconds']}s, failures by kind: {r['kinds']}",
            flush=True,
        )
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
