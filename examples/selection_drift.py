"""Real sklearn predictions; only the evaluated cohort changes."""
from pathlib import Path
import argparse

from sklearn.datasets import load_breast_cancer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from metrictype import EvaluationRun, MetricContext, diff_evaluations


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    X, y = load_breast_cancer(return_X_y=True)
    train, test = train_test_split(
        list(range(len(y))), test_size=.3, random_state=42, stratify=y,
    )
    X_train, X_test, y_train, y_test = X[train], X[test], y[train], y[test]
    sample_ids = [str(i) for i in test]
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    model.fit(X_train, y_train)
    context = MetricContext(dataset="sklearn-breast-cancer", dataset_version="bundled",
                            split="test", protocol="holdout-v1")
    baseline = EvaluationRun.from_pipeline(model, X_test, y_test, context=context, sample_ids=sample_ids)
    # A hypothetical eligibility filter changes the evaluated cohort,
    # independent of predictions and correctness.
    selected = [i for i, row in enumerate(X_test) if row[0] >= 12]
    candidate = EvaluationRun.from_pipeline(model, X_test, y_test, context=context, indices=selected, sample_ids=sample_ids)
    for run in (baseline, candidate):
        run.record("accuracy", accuracy_score)
        run.record("f1", f1_score)
    before, after = baseline.report(), candidate.report()
    print(diff_evaluations(before, after).explain())
    if args.output is not None:
        args.output.mkdir(parents=True, exist_ok=True)
        for name, report in (("baseline", before), ("candidate", after)):
            (args.output / f"{name}.json").write_text(report.to_json(), encoding="utf-8")


if __name__ == "__main__":
    main()
