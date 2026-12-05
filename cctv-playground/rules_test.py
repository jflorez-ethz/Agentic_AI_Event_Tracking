#!/usr/bin/env python3
"""Test a site's rules on a recorded agent run, before a run uses them. Free: no model call, no video read.

    python rules_test.py --rules site_rules.real.yaml --run runs/triage/20261204-121359-r1 --index site_real/index.json
    python rules_test.py --rules site_rules.real.yaml --run latest --index site_real/index.json --rule R-001
    python rules_test.py ... --with-labels          # development sites only: compare with the labelled events
    python rules_test.py ... --json report.json     # also write the report to a file

It reads the alerts the recorded run triaged (first candidates and follow-ups, with what the run decided) and
the site's roster and badge log. For each active or draft rule it prints the alerts the rule matches and how
many agent calls it would save, then its warnings, then the numbers before and after. A draft is tested as if
it were active. With --rule, that one rule is tested alone.

It never says an alert was real or false: it says what was recorded. Labels appear only with --with-labels.
Design: docs/design/2026-12-04-site-rules-design.md, section 6.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

from agentlab.rules_tester import recorded, render, try_rules
from cctv_playground.clock import ReplayClock
from cctv_playground.context import SiteContext
from cctv_playground.site import load_site
from cctv_playground.site_rules import load_rules


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rules", required=True, help="the site's rule file (site_rules.*.yaml)")
    ap.add_argument("--run", required=True, help="a kept agent run folder under runs/triage, or 'latest'")
    ap.add_argument("--index", required=True, help="the site index (index.json)")
    ap.add_argument("--rule", help="test this one rule alone, for example R-001")
    ap.add_argument("--with-labels", action="store_true",
                    help="development sites only: show whether each matched alert overlaps a labelled real event "
                         "or a look-alike, and flag a rule that explains a real event")
    ap.add_argument("--json", help="also write the report to this file")
    args = ap.parse_args()

    site = load_site(args.index)
    labels = list(site.labels) if args.with_labels else None
    if args.with_labels and not labels:
        raise SystemExit(f"--with-labels: {args.index} holds no labels.")
    site = replace(site, labels=[])  # from here on the labels exist only in `labels`
    data = load_rules(args.rules, site)
    alerts = recorded(args.run)
    clock = ReplayClock(site.start, site.end)
    clock.jump(site.end)  # the whole badge log can be read; a rule still never looks past an alert's detection
    report = try_rules(data, site, alerts, SiteContext(site, clock), only=args.rule, labels=labels)
    print(render(report, title=f"Rule test: {args.rules} on {args.run}"))
    if args.json:
        Path(args.json).write_text(json.dumps({"rules_file": str(args.rules), "run": str(args.run), **report},
                                              indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
