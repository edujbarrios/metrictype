"""Verify every documented standalone Python output in the README and examples guide."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def test_documented_python_outputs(tmp_path):
    for path, minimum in ((ROOT / "README.md", 1), (ROOT / "docs/examples.md", 8)):
        text = path.read_text(encoding="utf-8").split("## Command-line interface", 1)[0]
        examples = re.findall(r"~~~python\n(.*?)\n~~~\s*\n~~~text\n(.*?)\n~~~", text, re.S)
        assert len(examples) == minimum
        for code, expected in examples:
            run = subprocess.run([sys.executable, "-c", code], cwd=tmp_path,
                                 capture_output=True, text=True, check=True)
            assert run.stdout.strip() == expected.strip(), code


def test_documented_cli_output(tmp_path):
    section = (ROOT / "docs/examples.md").read_text(encoding="utf-8").split("## Command-line interface", 1)[1]
    code = re.search(r"~~~python\n(.*?)\n~~~", section, re.S)
    expected = re.search(r"~~~text\n(.*?)\n~~~", section, re.S)
    assert code is not None and expected is not None
    subprocess.run([sys.executable, "-c", code.group(1)], cwd=tmp_path, check=True)
    run = subprocess.run([sys.executable, "-m", "metrictype", "compare", "baseline.json", "candidate.json"],
                         cwd=tmp_path, capture_output=True, text=True, check=True)
    assert run.stdout.strip() == expected.group(1).strip()


def test_readme_lint_output():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    expected = re.search(r"~~~text\n(.*?)\n~~~", text, re.S)
    assert expected is not None
    run = subprocess.run(
        [sys.executable, "-m", "metrictype", "lint", "examples/lint/candidate.json",
         "--baseline", "examples/lint/baseline.json"], cwd=ROOT, capture_output=True, text=True,
    )
    assert run.returncode == 1
    assert run.stdout.strip() == expected.group(1).strip()
