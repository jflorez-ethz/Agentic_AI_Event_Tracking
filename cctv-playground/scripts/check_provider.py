"""Free check of the agent's model provider: is the key accepted, and is every chosen model available to it?

Run from cctv-playground/ (keys from the shell or from .env, never printed):

    .venv/bin/python scripts/check_provider.py --provider gemini
    .venv/bin/python scripts/check_provider.py                    # auto: checks Claude, then Gemini
    .venv/bin/python scripts/check_provider.py --provider claude --second-look-model claude-opus-5-5

It reads the same settings as evaluate.py (command line, CCTV_* variables, --model-config / models.yaml),
then, for each provider checked, lists the models the key can use and looks for the three chosen models
(triage, video check, second look). Listing models is free: no prompt is sent, nothing is billed, nothing
is written to runs/usage.jsonl. Its client is closed at the end and nothing else uses it.

Exit code 0 when the provider that a run would use is ready (for auto: Claude if it is ready, else Gemini),
1 otherwise. It prints the same choice line as evaluate.py at start-up.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentlab import providers  # noqa: E402

ROLE_NAMES = {"triage": "triage", "video": "video check", "second_look": "second look"}


def list_models(provider: str) -> tuple[set[str] | None, str]:
    """(the models this key can use, "") or (None, why the key cannot be used). Free calls only."""
    key = providers.anthropic_key() if provider == "claude" else providers.gemini_key()
    if not key:
        return None, ("ANTHROPIC_API_KEY is not set" if provider == "claude"
                      else "GEMINI_API_KEY (or GOOGLE_API_KEY) is not set")
    client = None
    try:
        if provider == "claude":
            import anthropic

            client = anthropic.Anthropic(api_key=key, max_retries=0, timeout=15.0)
            return providers.anthropic_models(client), ""
        from google import genai

        client = genai.Client(api_key=key)
        return providers.gemini_models(client), ""
    except Exception as err:  # noqa: BLE001 - any failure means the key cannot be used
        return None, providers._short(err)
    finally:
        if client is not None:
            providers._close(client)


def check(provider: str, wanted: dict[str, str], out=print) -> bool:
    """Print the key and model check for one provider; True when everything is ready."""
    out(f"\n{provider.capitalize()}:")
    available, why = list_models(provider)
    if available is None:
        out(f"  [FAIL] key: {why}")
        return False
    out(f"  [ ok ] key accepted ({len(available)} models listed)")
    ready = True
    for role, model in wanted.items():
        problem = providers.missing_models({role: model}, available)
        if problem is None:
            out(f"  [ ok ] {ROLE_NAMES[role]:<12} {model}")
        else:
            ready = False
            out(f"  [FAIL] {ROLE_NAMES[role]:<12} {model}: {problem.split(': ', 1)[1]}")
    return ready


def main(argv: list[str] | None = None, out=print) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    providers.add_arguments(ap, budget=False)
    args = ap.parse_args(argv)
    try:
        req = providers.resolve(providers.cli_of(args))
    except providers.ProviderError as err:
        out(f"[FAIL] settings: {err}")
        return 1
    providers.load_keys()
    out("Free check: models are listed, no prompt is sent, nothing is billed.")
    order = providers.PROVIDERS if req.provider == "auto" else (req.provider,)
    ready = {p: check(p, req.models[p], out) for p in order}
    used = next((p for p in order if ready[p]), None)
    out("")
    if used is None:
        out(f"NOT READY: provider {req.provider} cannot be used; a run would stop before any alert.")
        return 1
    m = req.models[used]
    out(f"READY. Models: provider {used} | triage {m['triage']} | video check {m['video']} | "
        f"second look {m['second_look']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
