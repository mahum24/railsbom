"""railsbom: certificates, bills of materials and the wait for a fix."""
from __future__ import annotations

import argparse
import json
import sys

from . import evaluate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="railsbom", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("certificates", help="read real certificate lifetimes")
    sub.add_parser("fleet", help="renewal on an intermittently connected fleet")
    sub.add_parser("bills", help="real bills of materials against real advisories")
    sub.add_parser("patches", help="how long a known fault stays in service")
    run = sub.add_parser("run", help="everything, in order")
    run.add_argument("--refresh", action="store_true", help="ignore the cached downloads")

    args = parser.parse_args(argv)
    if args.command == "certificates":
        print(json.dumps(evaluate.certificates(), indent=2)[:4000])
    elif args.command == "fleet":
        report = evaluate.certificates()
        print(json.dumps(evaluate.fleets(report["median_issued_days"]), indent=2)[:4000])
    elif args.command == "bills":
        print(json.dumps(evaluate.bills(), indent=2)[:4000])
    elif args.command == "patches":
        print(json.dumps(evaluate.patches(), indent=2)[:4000])
    elif args.command == "run":
        report = evaluate.run(refresh=args.refresh)
        print(json.dumps(report["totals"], indent=2))
    else:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
