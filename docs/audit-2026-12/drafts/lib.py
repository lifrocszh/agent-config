import sys, tempfile, json, shutil
from pathlib import Path
sys.dont_write_bytecode = True
EV = Path(__file__).resolve().parents[3] / "evals"; sys.path.insert(0, str(EV))
import fixtures, coverage_graders as G, coverage_scenarios as C
def run(build, oracles, grade, show):
    ok = True
    for name, (fn, pred) in oracles.items():
        t = Path(tempfile.mkdtemp(dir=Path(__file__).parent)); r = t / "repo"
        build(r); rep = fn(r) or ""; m = grade(r, rep); good = bool(pred(m)); ok &= good
        print("PASS" if good else "FAIL", name, json.dumps({k: m[k] for k in show})); shutil.rmtree(t)
    return ok
