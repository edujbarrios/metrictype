"""Keep documented examples and their displayed output in sync with the API."""
from pathlib import Path
import re
import subprocess
import sys

README = Path(__file__).resolve().parents[1] / "README.md"


def test_documented_python_outputs(tmp_path):
    text = README.read_text(encoding="utf-8").split("## Command-line interface", 1)[0]
    examples = re.findall(r"~~~python\n(.*?)\n~~~\s*\n~~~text\n(.*?)\n~~~", text, re.S)
    assert len(examples) == 8
    for code, expected in examples:
        run = subprocess.run(
            [sys.executable, "-c", code], cwd=tmp_path,
            capture_output=True, text=True, check=True,
        )
        assert run.stdout.strip() == expected.strip(), code


def test_documented_cli_output(tmp_path):
    text = README.read_text(encoding="utf-8")
    section = text.split("## Command-line interface", 1)[1]
    code = re.search(r"~~~python\n(.*?)\n~~~", section, re.S)
    expected = re.search(r"~~~text\n(.*?)\n~~~", section, re.S)
    assert code is not None and expected is not None
    subprocess.run([sys.executable, "-c", code.group(1)], cwd=tmp_path, check=True)
    run = subprocess.run(
        [sys.executable, "-m", "metrictype", "compare", "baseline.json", "candidate.json"],
        cwd=tmp_path, capture_output=True, text=True, check=True,
    )
    assert run.stdout.strip() == expected.group(1).strip()
