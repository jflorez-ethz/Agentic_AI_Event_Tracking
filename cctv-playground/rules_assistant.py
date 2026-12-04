#!/usr/bin/env python3
"""Write site rules with an assistant, starting from what the cameras recorded.

    python rules_assistant.py --rules site_rules.real.yaml --run runs/triage/20261204-121359-r1 \\
        --index site_real/index.json --site-profile site_profile.real.yaml
        A conversation at the terminal (paid: Claude Haiku 5.5, about $0.01 per conversation; key in .env).
        It opens with the recorded shift and one question. An empty line or "quit" stops it.

    python rules_assistant.py ... --message "People are in the hall on Sunday afternoons when it is booked"
        Scripted turns, for tests and demos (paid). Nobody is asked: proposals are saved as drafts only.

    python rules_assistant.py ... --form
        One rule, field by field, with no model (free).

The assistant can only propose a rule. The code checks each proposal and tests it on the recorded run, the
program shows it in plain words with the test result, and you choose: save as a draft, activate, or drop.
Only your answer makes a rule active. A rule about who a person is, or one that would explain a fall, a fight
or an unattended object, is refused by the code whatever the assistant says.

If --rules names a file that does not exist yet, the conversation starts with no rules and the file is
created at the first save. The conversation is kept under runs/rules/, and its cost in runs/usage.jsonl.
Design: docs/design/2026-12-04-site-rules-design.md, section 7.
"""
from __future__ import annotations

import argparse
import os
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_key() -> str:
    """The Anthropic key from .env (or the shell), as evaluate.py reads it. It is never printed."""
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=True)
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rules", required=True, help="the site's rule file (site_rules.*.yaml); created if missing")
    ap.add_argument("--run", required=True, help="a kept agent run folder under runs/triage, or 'latest'")
    ap.add_argument("--index", required=True, help="the site index (index.json)")
    ap.add_argument("--site-profile", required=True, help="the site profile (site_profile.*.yaml): closed zones")
    ap.add_argument("--message", action="append", help="a scripted turn (may be given several times); "
                                                       "proposals are saved as drafts and nobody is asked")
    ap.add_argument("--form", action="store_true", help="ask for the fields of one rule, with no model (free)")
    ap.add_argument("--model", help="the assistant's model, with its provider prefix (default: Claude Haiku 5.5)")
    ap.add_argument("--out", help="where to keep the conversation (default: runs/rules/<date and time>)")
    args = ap.parse_args()

    if not args.form:
        key = load_key()
        if not key:
            raise SystemExit("Set ANTHROPIC_API_KEY in .env first. (--form needs no key.)")
        os.environ["ANTHROPIC_API_KEY"] = key  # stray whitespace in .env breaks the provider

    from agentlab.rules_assistant import ASSISTANT_MODEL, Session, form
    model = args.model or ASSISTANT_MODEL
    if ":" not in model:
        raise SystemExit(f"--model needs a provider prefix, for example {ASSISTANT_MODEL}.")
    out = Path(args.out) if args.out else ROOT / "runs" / "rules" / datetime.now().strftime("%Y%m%d-%H%M%S")
    session = Session(args.rules, args.run, args.index, args.site_profile, model=model,
                      out_dir=None if args.form else out)
    if args.form:
        form(session)
    elif args.message:
        session.scripted(args.message)
    else:
        session.talk()


if __name__ == "__main__":
    main()
