#!/usr/bin/env python3
"""Re-derive a certified result from its object with a trusted checker (tools/checkers/<id>.py, from the base branch).

    python3 -I tools/biology_verify.py evidence/<id>/<login>-<n> problems/<id>.json

biology_run.sh only shows that run.py prints what claim.json says. For a problem with a checker on main, this reads the
submitted object (object.json in the evidence folder: plain JSON, at most 500 KB, never code), recomputes the number and
its cell from that object alone, and requires: the derived value lies inside the claimed interval, the claim's cell (if
any) is the derived cell, and the derived value establishes the problem's target (tools/biology_claim.py). run.py is
not used here.

Exit status 0 when verified (check.yml then records "checked": true), 1 when the object or the claim fails, 3 when the
problem has no checker (nothing to verify: the verdict is as before).
"""
import importlib.util
import json
import os
import re
import sys
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import biology_claim  # noqa: E402

MAX_OBJECT = 500_000
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{4,70}$")


class Refused(Exception):
    pass


def checker_for(pid):
    p = os.path.join(HERE, "checkers", pid.replace("-", "_") + ".py")
    if not ID_RE.fullmatch(pid) or not os.path.isfile(p):
        return None
    spec = importlib.util.spec_from_file_location("checker_" + pid.replace("-", "_"), p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_json(path, what):
    if os.path.islink(path) or not os.path.isfile(path):
        raise Refused(f"{what} is missing (or a link)")
    if os.path.getsize(path) > MAX_OBJECT:
        raise Refused(f"{what} is larger than {MAX_OBJECT // 1000} KB")
    try:
        return json.load(open(path, encoding="utf-8"), parse_constant=biology_claim.no_constant)
    except biology_claim.Refused as e:
        raise Refused(f"{what}: {e}")
    except Exception as e:
        raise Refused(f"{what} is not valid JSON ({e})")


def verify(folder, problem):
    """(code, message)."""
    pid = problem.get("id", "") if isinstance(problem, dict) else ""
    mod = checker_for(pid)
    if mod is None:
        return 3, f"no trusted checker for {pid or '?'} (tools/checkers/): nothing re-derived"
    try:
        claim = read_json(os.path.join(folder, "claim.json"), "claim.json")
        if not isinstance(claim, dict) or "interval" not in claim:
            raise Refused('claim.json is not a certified claim {"interval": [...]}')
        obj = read_json(os.path.join(folder, "object.json"), f"object.json (the object that {pid}'s checker reads: {mod.OBJECT})")
        try:
            cell, value = mod.derive(obj)
        except mod.Refused as e:
            raise Refused(f"object.json: {e}")
        value = Fraction(value)
        clo, chi = biology_claim.interval(claim["interval"], "claimed")
        ccell = biology_claim.cell_of(claim)
        if not (clo <= value <= chi):
            raise Refused(f"the object gives {value}{' for ' + cell if cell else ''}, outside the claimed [{clo}, {chi}]")
        if cell is not None and ccell is None and "cells" in (problem.get("target") or {}):
            raise Refused(f'this problem has one record per cell: add this line to claim.json: "cell": "{cell}"')
        if cell is not None and ccell is not None and ccell != cell:
            raise Refused(f'the object is for cell {cell}, the claim says "{ccell}": write "cell": "{cell}"')
        derived = {"interval": [str(value), str(value)]}
        if cell is not None:
            derived["cell"] = cell
        code, msg = biology_claim.against_target(derived, one_side(problem, mod.SIDE))
        return code, f"checker ({pid}): the object gives {value}{' for ' + cell if cell else ''}; {msg}"
    except (Refused, biology_claim.Refused) as e:
        return 1, f"refused: {e}"


def one_side(problem, side):
    """A copy of the problem whose target keeps only the beat on the side the object can bound: an object that shows
    the quantity is >= v (SIDE "lower": a code, a fold, a set of ESSs) says nothing about an upper bound, and the
    reverse for SIDE "upper" (a counterexample of size n bounds a minimum from above). "inside" is dropped too. A
    target (or cell) left with no beat is removed, so the result goes to a maintainer."""
    if side == "exact":             # the object's value is the quantity itself (e.g. a scheme's exact density)
        return problem
    if side not in ("lower", "upper"):
        raise Refused(f"the checker declares SIDE {side!r}, not lower, upper or exact")
    def cut(t):
        b = {k: v for k, v in (t.get("beat") or {}).items() if k == side}
        if not b:
            return None
        return {k: v for k, v in dict(t, beat=b).items() if k != "inside"}
    t = problem.get("target")
    if not isinstance(t, dict):
        return problem
    if "cells" in t:
        cells = {c: cut(v) for c, v in t["cells"].items() if isinstance(v, dict)}
        cells = {c: v for c, v in cells.items() if v is not None}
        new = dict(t, cells=cells) if cells else None
    else:
        new = cut(t)
    out = dict(problem)
    if new is None:
        out.pop("target", None)
    else:
        out["target"] = new
    return out


def main(argv):
    if len(argv) != 2:
        print("usage: python3 -I tools/biology_verify.py evidence/<id>/<login>-<n> problems/<id>.json")
        return 2
    try:
        problem = json.load(open(argv[1], encoding="utf-8"))
    except Exception as e:
        print(f"refused: the problem file is not valid JSON ({e})")
        return 1
    code, msg = verify(argv[0], problem)
    print(msg)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
