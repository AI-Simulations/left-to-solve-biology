#!/usr/bin/env python3
"""Tests of the trusted checkers (tools/biology_verify.py, tools/checkers/) and of the "cell" key of certified claims
(tools/biology_claim.py). Run: python3 -I tests/test_biology_verify.py      No network; nothing from a submission runs.
Every code, claim and problem here is a clearly marked EXAMPLE, not a contribution."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import biology_check  # noqa: E402
import biology_claim as pc  # noqa: E402
import biology_evidence_check as ec  # noqa: E402

FAIL = 0


def ok(cond, name):
    global FAIL
    print(("ok   " if cond else "FAIL ") + name)
    FAIL += not cond


def problem(pid):
    return json.load(open(os.path.join(ROOT, "problems", f"{pid}.json"), encoding="utf-8"))


DNA = problem("dna-codes-constant-gc-content")
# EXAMPLE problem: the real dna-codes problem with a small cell that a two-word code beats
SMALL = dict(DNA, target={"cells": {"GC(4,3,2)": {"beat": {"lower": "1"}}, "GCRC(4,3,2)": {"beat": {"lower": "1"}}}})


def verify(claim, obj, prob, raw=None):
    with tempfile.TemporaryDirectory() as d:
        json.dump(claim, open(os.path.join(d, "claim.json"), "w"))
        if obj is not None or raw is not None:
            open(os.path.join(d, "object.json"), "w").write(raw if raw is not None else json.dumps(obj))
        p = os.path.join(d, "problem.json")
        json.dump(prob, open(p, "w"))
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "biology_verify.py"), d, p],
                           capture_output=True, text=True)
        return r.returncode, r.stdout


CODE = {"table": "GC", "n": 4, "d": 3, "w": 2, "words": ["CCAA", "GGTT"]}   # EXAMPLE: distance 4, two C/G each
rc, out = verify({"interval": ["2", "2"], "cell": "GC(4,3,2)"}, CODE, SMALL)
ok(rc == 0 and "the object gives 2 for GC(4,3,2)" in out and "target established" in out, "EXAMPLE valid code beating its cell: verified")
rc, out = verify({"interval": ["2", "3"], "cell": "GC(4,3,2)"}, CODE, SMALL)
ok(rc == 0, "EXAMPLE the derived value inside a wider claim: verified on the derived value")
rc, out = verify({"interval": ["3", "3"], "cell": "GC(4,3,2)"}, CODE, SMALL)
ok(rc == 1 and "outside the claimed" in out, "EXAMPLE a claim the object does not give: refused")
rc, out = verify({"interval": ["2", "2"], "cell": "GC(4,2,2)"}, CODE, SMALL)
ok(rc == 1 and 'write "cell": "GC(4,3,2)"' in out, "EXAMPLE a claim naming another cell: refused with the right cell")
rc, out = verify({"interval": ["2", "2"]}, CODE, SMALL)
ok(rc == 1 and 'add this line to claim.json: "cell": "GC(4,3,2)"' in out, "EXAMPLE a claim without a cell: refused, told the exact line")
rc, out = verify({"interval": ["2", "2"], "cell": "GC(4,3,2)"}, dict(CODE, words=["CCAA", "CCAT"]), SMALL)
ok(rc == 1 and "Hamming distance 1 < 3" in out, "EXAMPLE two words too close: refused")
rc, out = verify({"interval": ["2", "2"], "cell": "GC(4,3,2)"}, dict(CODE, words=["CCAA", "GTTT"]), SMALL)
ok(rc == 1 and "exactly 2 letters C or G" in out, "EXAMPLE wrong GC content: refused")
rc, out = verify({"interval": ["2", "2"], "cell": "GC(4,3,2)"}, dict(CODE, words=["CCAA", "CCAA"]), SMALL)
ok(rc == 1, "EXAMPLE duplicate words: refused")
rc, out = verify({"interval": ["2", "2"], "cell": "GC(4,3,2)"}, dict(CODE, words=["CCAA", "GGTX"]), SMALL)
ok(rc == 1 and "over A, C, G, T" in out, "EXAMPLE a letter outside ACGT: refused")
# reverse complements: revcomp(CCAA) = TTGG, at distance 2 from GGTT? G G T T vs T T G G: all four differ (4)
rc, out = verify({"interval": ["2", "2"], "cell": "GCRC(4,3,2)"}, dict(CODE, table="GCRC"), SMALL)
ok(rc == 0, "EXAMPLE GCRC code whose reverse complements are far enough: verified")
rc, out = verify({"interval": ["1", "1"], "cell": "GCRC(4,3,2)"}, dict(CODE, table="GCRC", words=["ACGT"]), dict(SMALL, target={"cells": {"GCRC(4,3,2)": {"beat": {"lower": "0"}}}}))
ok(rc == 1 and "reverse complement" in out, "EXAMPLE ACGT is its own reverse complement: refused in the RC table")
rc, out = verify({"interval": ["2", "2"], "cell": "GC(4,3,2)"}, None, SMALL)
ok(rc == 1 and "object.json" in out and "missing" in out, "EXAMPLE no object.json: refused, says what to add")
rc, out = verify({"interval": ["2", "2"], "cell": "GC(4,3,2)"}, None, SMALL, raw='{"table": "GC", "n": NaN}')
ok(rc == 1, "EXAMPLE NaN in object.json: refused")
rc, out = verify({"interval": ["2", "2"], "cell": "GC(4,3,2)"}, dict(CODE, extra=1), SMALL)
ok(rc == 1 and "exactly the keys" in out, "EXAMPLE unknown key in object.json: refused")
# the real problem: a cell it does not list needs a maintainer; a record cell below the record is refused
rc, out = verify({"interval": ["2", "2"], "cell": "GC(4,3,2)"}, CODE, DNA)
ok(rc == 3 and "needs review" in out, "EXAMPLE dna-codes: a cell without a target needs a maintainer (exit 3)")
rc, out = verify({"interval": ["2", "2"]}, CODE, problem("bd-reducers-of-fixation-exist"))
ok(rc == 3 and "no trusted checker" in out, "a problem without a checker: exit 3, nothing re-derived")

# --- the cell key in biology_claim.py (what biology_run.sh checks for every certified problem)
ok(pc.against_target({"interval": ["153", "153"], "cell": "GC(10,6,5)"}, DNA)[0] == 0, "EXAMPLE dna-codes: 153 in GC(10,6,5) establishes the target")
ok(pc.against_target({"interval": ["152", "152"], "cell": "GC(10,6,5)"}, DNA)[0] == 1, "EXAMPLE dna-codes: 152 in GC(10,6,5) does not")
ok(pc.against_target({"interval": ["160", "160"], "cell": "GC(8,4,4)"}, DNA)[0] == 1, "EXAMPLE dna-codes: 160 is no record in GC(8,4,4)")
code, msg = pc.against_target({"interval": ["153", "153"]}, DNA)
ok(code == 1 and 'Add this line to claim.json: "cell"' in msg and "GC(10,6,5)" in msg, "EXAMPLE dna-codes: no cell: refused with the line to add")
ok(pc.compare({"interval": ["1", "2"], "cell": "GC(10,6,5)"}, '["1", "1"]')[0], "a claim with a cell: the run's output is compared as before")
ok(not pc.compare({"interval": ["1", "2"], "cell": "bad cell!"}, '["1", "1"]')[0], "a cell name with spaces or ! is refused")
ok(not pc.compare({"interval": ["1", "2"], "other": 1}, '["1", "1"]')[0], "any other key in a certified claim is refused")
ok(biology_check.check(DNA, "dna-codes-constant-gc-content.json") == [], "dna-codes: its per-cell target is valid")
for bad, why in (({"cells": {}}, "empty cells"), ({"cells": {"a b": {"beat": {"lower": "1"}}}}, "bad cell name"),
                 ({"cells": {"X": {"beat": {"lower": 1}}}}, "float in a cell's target"),
                 ({"cells": {"X": {"beat": {"lower": "1"}}}, "beat": {"lower": "1"}}, "cells mixed with a plain target")):
    try:
        pc.parse_target(bad)
        ok(False, f"target refused: {why}")
    except pc.Refused:
        ok(True, f"target refused: {why}")

# --- the format check accepts object.json and a cell
files = [("evidence/dna-codes-constant-gc-content/someone-1/" + n, 100) for n in ("run.py", "claim.json", "README.md", "object.json")]
texts = {files[0][0]: "print('[\"2\", \"2\"]')\n", files[1][0]: json.dumps({"interval": ["2", "2"], "cell": "GC(4,3,2)"}),
         files[2][0]: "EXAMPLE " * 40, files[3][0]: json.dumps(CODE)}
errs = ec.check(files, "someone", "dna-codes-constant-gc-content", read=texts.get, problem=DNA)
ok(errs == [], f"format check: object.json and a cell are accepted ({errs})")

# --- the workflows
wf = open(os.path.join(ROOT, ".github", "workflows", "check.yml"), encoding="utf-8").read()
ok('biology_verify.py "pr/$D" "base/problems/$ID.json"' in wf, "check.yml runs the trusted checker from the base branch")
ok('"checked": checked == "true"' in wf, "check.yml records checked in the verdict")
am = open(os.path.join(ROOT, ".github", "workflows", "automerge.yml"), encoding="utf-8").read()
ok('CERTIFIED_REVIEW:-}" = checked' in am and '["checked"] is True' in am, "automerge.yml: BIOLOGY_CERTIFIED_REVIEW=checked merges only checked verdicts")

print("all ok" if not FAIL else f"{FAIL} failures")
sys.exit(1 if FAIL else 0)
