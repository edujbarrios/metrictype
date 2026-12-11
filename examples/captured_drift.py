"""Same data and scores, different evaluation threshold."""
from pathlib import Path
import argparse

from metrictype import MetricContext, lint
from metrictype.sklearn import evaluate_binary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="Optional directory for JSON artifacts")
    args = parser.parse_args()
    context = MetricContext(dataset="demo", dataset_version="1", split="test", protocol="binary-v1")
    targets = [0, 0, 1, 1]
    scores = [0.1, 0.6, 0.7, 0.9]
    baseline = evaluate_binary(targets, scores, context=context)
    candidate = evaluate_binary(targets, scores, context=context, threshold=0.65)
    print(f"Accuracy: {float(baseline['accuracy'].value):.2f} -> {float(candidate['accuracy'].value):.2f}")
    print(baseline["accuracy"].compare(candidate["accuracy"]).explain())
    report = lint(candidate, baseline=baseline)
    print(f"Lint: {report.counts()['error']} errors across {report.metrics_checked} metrics")
    if args.output is not None:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "baseline.json").write_text(baseline.to_json(), encoding="utf-8")
        (args.output / "candidate.json").write_text(candidate.to_json(), encoding="utf-8")


if __name__ == "__main__":
    main()
