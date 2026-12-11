"""Command-line interface. No network or execution of input files."""
import argparse
from importlib.resources import files
from pathlib import Path
import sys

from . import __version__, BENCHMARK, STRICT, TEMPORAL, Metric
from .model import canonical
from .collection import MetricCollection, MetricContract
from .lint import lint_document
from .diff import diff_evaluations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="metrictype")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "validate", "explain", "convert", "compare"):
        cmd = sub.add_parser(name)
        cmd.add_argument("metric", type=Path)
        if name == "convert":
            cmd.add_argument("--unit", required=True)
        if name == "compare":
            cmd.add_argument("other", type=Path)
            cmd.add_argument("--policy", choices=("strict", "temporal", "benchmark"), default="strict")
            cmd.add_argument("--json", action="store_true")
    compare_sets = sub.add_parser("compare-collections")
    compare_sets.add_argument("baseline", type=Path)
    compare_sets.add_argument("candidate", type=Path)
    compare_sets.add_argument("--policy", choices=("strict", "temporal", "benchmark"), default="strict")
    compare_sets.add_argument("--json", action="store_true")
    check = sub.add_parser("check")
    check.add_argument("metrics", type=Path)
    check.add_argument("--contract", type=Path, required=True)
    check.add_argument("--json", action="store_true")
    lint_cmd = sub.add_parser("lint", help="Lint numerical result artifacts")
    lint_cmd.add_argument("metrics", type=Path)
    lint_cmd.add_argument("--baseline", type=Path)
    lint_cmd.add_argument("--contract", type=Path)
    lint_cmd.add_argument("--policy", choices=("strict", "temporal", "benchmark"), default="strict")
    lint_cmd.add_argument("--format", choices=("text", "json", "github"), default="text")
    lint_cmd.add_argument("--fail-on", choices=("warning", "error"), default="warning")
    diff = sub.add_parser("diff", help="Group evaluation changes between typed result reports")
    diff.add_argument("baseline", type=Path)
    diff.add_argument("candidate", type=Path)
    diff.add_argument("--json", action="store_true")
    schema = sub.add_parser("schema")
    schema.add_argument("--kind", choices=("metric", "collection", "contract"), default="metric")
    args = parser.parse_args(argv)
    try:
        if args.command == "schema":
            print(files("metrictype").joinpath(f"{args.kind}.schema.json").read_text(encoding="utf-8"))
            return 0
        if args.command == "lint":
            lint_report = lint_document(
                args.metrics.read_text(encoding="utf-8"),
                baseline=None if args.baseline is None else args.baseline.read_text(encoding="utf-8"),
                contract=None if args.contract is None else MetricContract.from_json(args.contract.read_text(encoding="utf-8")),
                policy={"strict": STRICT, "temporal": TEMPORAL, "benchmark": BENCHMARK}[args.policy],
            )
            if args.format == "json":
                print(lint_report.to_json(args.fail_on))
            elif args.format == "github":
                print(lint_report.format_github())
            else:
                print(lint_report.format_text())
            return 1 if lint_report.failed(args.fail_on) else 0
        if args.command == "diff":
            evaluation_diff = diff_evaluations(
                MetricCollection.from_json(args.baseline.read_text(encoding="utf-8")),
                MetricCollection.from_json(args.candidate.read_text(encoding="utf-8")),
            )
            print(evaluation_diff.to_json() if args.json else evaluation_diff.explain())
            return 0 if evaluation_diff.passed else 1
        if args.command == "compare-collections":
            baseline = MetricCollection.from_json(args.baseline.read_text(encoding="utf-8"))
            candidate = MetricCollection.from_json(args.candidate.read_text(encoding="utf-8"))
            policy = {"strict": STRICT, "temporal": TEMPORAL, "benchmark": BENCHMARK}[args.policy]
            report = baseline.compare(candidate, policy)
            print(report.to_json() if args.json else report.explain())
            return 0 if report.compatible else 1
        if args.command == "check":
            metrics = MetricCollection.from_json(args.metrics.read_text(encoding="utf-8"))
            contract = MetricContract.from_json(args.contract.read_text(encoding="utf-8"))
            report = contract.check(metrics)
            print(report.to_json() if args.json else report.explain())
            return 0 if report.compatible else 1
        metric = Metric.from_json(args.metric.read_text(encoding="utf-8"))
        if args.command == "compare":
            other = Metric.from_json(args.other.read_text(encoding="utf-8"))
            policy = {"strict": STRICT, "temporal": TEMPORAL, "benchmark": BENCHMARK}[args.policy]
            result = metric.compare(other, policy)
            print(result.to_json() if args.json else result.explain())
            return 0 if result.compatible else 1
        if args.command == "validate":
            print("Valid observation structure and value domain (not evidence of measurement correctness).")
        elif args.command == "convert":
            print(metric.convert(args.unit).to_json())
        elif args.command == "explain":
            print(canonical({"definition": metric.type.to_dict(), "context": metric.context.to_dict(), "fingerprint": metric.fingerprint()}))
        else:
            print(metric.to_json())
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"metrictype: {exc}", file=sys.stderr)
        return 2
