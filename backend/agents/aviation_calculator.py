"""Deterministic DGCA numerical solvers. Pure math; no LLM, no eval()."""
import math
import re
from typing import Any

_NUM = r"(?<![\d.])(-?\d+(?:\.\d+)?)"


def stall_speed_weight_change(vs_old: float, w_old: float, w_new: float) -> float:
    return vs_old * math.sqrt(w_new / w_old)


def stall_speed_pct_for_weight_pct(pct: float) -> float:
    """% change in stall speed for a % change in weight (Vs ~ sqrt(W))."""
    return (math.sqrt(1 + pct / 100.0) - 1) * 100.0


def turn_stall_factor(bank_deg: float) -> float:
    """Stall-speed multiplier in a level turn: sqrt(n), n = 1/cos(bank)."""
    return math.sqrt(1.0 / math.cos(math.radians(bank_deg)))


def isa_temp_c(flight_level: float) -> float:
    """ISA temperature using 15 C at MSL and 1.98 C/1000 ft (2 C/1000 ft approximation)."""
    return 15.0 - 1.98 * (flight_level * 100.0 / 1000.0)


def one_in_sixty_track_error(off_track: float, dist_flown: float) -> float:
    return off_track * 60.0 / dist_flown


def _fmt(x: float, nd: int = 1) -> str:
    return f"{x:.{nd}f}".rstrip("0").rstrip(".")


def try_solve(q: str) -> dict[str, Any] | None:
    t = q.lower()

    m = re.search(rf"stall.*weight.*{_NUM}\s*%|{_NUM}\s*%.*weight.*stall|weight.*{_NUM}\s*%.*stall|{_NUM}\s*%\s*(?:increase|decrease|rise|reduction|more|less).*weight.*stall", t)
    if m and ("stall" in t) and ("weight" in t) and re.search(r"%", t):
        pct = float(next(g for g in m.groups() if g is not None))
        if re.search(r"decreas|reduc|less|lower|drop", t) and pct > 0:
            pct = -pct
        res = stall_speed_pct_for_weight_pct(pct)
        return {
            "answer": (f"### Stall speed change for a {_fmt(pct)}% weight change\n\n"
                       f"Stall speed varies as the square root of weight: Vs2/Vs1 = sqrt(W2/W1).\n\n"
                       f"- W2/W1 = {_fmt(1 + pct / 100, 3)}\n- sqrt({_fmt(1 + pct / 100, 3)}) = {_fmt(math.sqrt(1 + pct / 100), 4)}\n\n"
                       f"**Stall speed changes by about {_fmt(res, 1)}%.**"),
            "formula": "Vs2 = Vs1 x sqrt(W2/W1)", "subject": "Principles of Flight",
            "steps": f"sqrt({_fmt(1 + pct / 100, 3)}) - 1 = {_fmt(res / 100, 4)}",
        }

    m = re.search(r"(?:fl|flight level)\s*(\d{2,3})", t)
    if m and "isa" in t and "temp" in t:
        fl = float(m.group(1))
        res = isa_temp_c(fl)
        return {
            "answer": (f"### ISA temperature at FL{int(fl)}\n\n"
                       f"ISA = 15 C - 1.98 C per 1000 ft (about 2 C per 1000 ft).\n\n"
                       f"- Height = {int(fl * 100)} ft\n- 15 - 1.98 x {_fmt(fl / 10, 1)} = {_fmt(res, 1)}\n\n"
                       f"**ISA temperature at FL{int(fl)} is about {_fmt(res, 0)} C.**"),
            "formula": "ISA: 15 C - 1.98 C/1000 ft", "subject": "Meteorology",
            "steps": f"15 - 1.98 x {_fmt(fl / 10, 1)} = {_fmt(res, 2)}",
        }

    if ("1 in 60" in t or "one in sixty" in t) and ("off track" in t or "off-track" in t):
        nums = [float(x) for x in re.findall(_NUM, t) if x not in ("1", "60")]
        if len(nums) >= 2:
            off, dist = nums[0], nums[1]
            res = one_in_sixty_track_error(off, dist)
            return {
                "answer": (f"### 1-in-60 rule: track error angle\n\n"
                           f"TEA = (off-track distance x 60) / distance flown\n\n"
                           f"- TEA = ({_fmt(off)} x 60) / {_fmt(dist)} = {_fmt(res, 2)}\n\n"
                           f"**Track error is about {_fmt(res, 1)} degrees.**"),
                "formula": "TEA = off-track x 60 / distance flown", "subject": "Air Navigation",
                "steps": f"({_fmt(off)} x 60) / {_fmt(dist)} = {_fmt(res, 2)}",
            }

    m = re.search(rf"bank(?:ed)?\s*(?:angle)?\s*(?:of)?\s*{_NUM}\s*(?:deg|degree|°)", t) or re.search(rf"{_NUM}\s*(?:deg\w*|°)\s*(?:angle of )?bank", t)
    if m and "stall" in t:
        b = float(m.group(1))
        if 0 <= b < 89:
            n = 1 / math.cos(math.radians(b))
            f = math.sqrt(n)
            return {
                "answer": (f"### Stall speed in a {_fmt(b)} degree level turn\n\n"
                           f"Load factor n = 1 / cos(bank) = {_fmt(n, 3)}; stall speed rises by sqrt(n).\n\n"
                           f"**Stall speed increases by a factor of {_fmt(f, 3)} (about {_fmt((f - 1) * 100, 1)}%).**"),
                "formula": "n = 1/cos(bank); Vs_turn = Vs x sqrt(n)", "subject": "Principles of Flight",
                "steps": f"n={_fmt(n, 4)}, sqrt(n)={_fmt(f, 4)}",
            }
    return None
