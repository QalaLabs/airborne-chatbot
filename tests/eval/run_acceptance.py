"""Run Airborne's instructor acceptance set. Usage: python tests/eval/run_acceptance.py questions.json
Each item: {"q": str, "must_include": [str], "must_not_include": [str], "domain": "theory|medical|regs|fees|placement"}
Zero-tolerance domains (medical/regs/fees/placement) must pass 100%; others >= 90%."""
import json
import sys

from backend.ai_engine import ai_engine

ZERO = {"medical", "regs", "fees", "placement"}
data = json.load(open(sys.argv[1], encoding="utf-8"))
stats, fails = {}, []
for it in data:
    ans = ai_engine.answer_query(it["q"])["answer"].lower()
    ok = all(m.lower() in ans for m in it.get("must_include", [])) and not any(x.lower() in ans for x in it.get("must_not_include", []))
    d = it.get("domain", "theory")
    s = stats.setdefault(d, [0, 0]); s[0] += ok; s[1] += 1
    if not ok: fails.append(it["q"])
gate = True
for d, (p, n) in stats.items():
    rate = p / n; need = 1.0 if d in ZERO else 0.9
    print(f"{d}: {p}/{n} ({rate:.0%}) need {need:.0%}")
    gate &= rate >= need
print("FAILED:", fails)
sys.exit(0 if gate else 1)
