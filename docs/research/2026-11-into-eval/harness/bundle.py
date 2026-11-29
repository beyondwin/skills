#!/usr/bin/env python3
"""Pack the reproducible bundle: report/into-eval-bundle.zip.

Includes harness, prompts (cases.json), gold keys, preregistration, analyses, sources,
candidates, case materials the agents saw (except the two arXiv texts, which are fetched by
dataset/fetch.sh because their licence is unknown), run outputs (output.md, metrics.json,
trace.json, written artifacts), every judge verdict, routing results, results/, human sheet,
report. Excludes raw transcripts (runs-raw/), dataset/materials/raw/, __pycache__.
"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {"runs-raw", "raw", "__pycache__"}
SKIP_FILES = {"2611.33943v1.txt", "2611.30932v1.txt", "into-eval-bundle.zip"}


def main():
    out = ROOT / "report/into-eval-bundle.zip"
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(ROOT.rglob("*")):
            rel = p.relative_to(ROOT)
            if not p.is_file() or SKIP_DIRS & set(rel.parts) or p.name in SKIP_FILES or p.suffix == ".log":
                continue
            z.write(p, Path("into-eval") / rel)
            n += 1
        z.writestr("into-eval/BUNDLE.md", "Not included: raw transcripts (runs-raw/), dataset/materials/raw/, the two arXiv paper texts "
                   "(re-fetch with dataset/fetch.sh; checksums in dataset/checksums.txt), *.log progress logs.\n")
    print(out, n, "files", round(out.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
