"""Assumption register: load, validate, query, export.

Every model input is read through `Register.get()`, so no number can enter
the model without a tag (SOURCED / UNCONFIRMED / ASSUMED) and a source or reason.
"""
from __future__ import annotations

from pathlib import Path
from numbers import Number

import yaml

TAGS = {"SOURCED", "UNCONFIRMED", "ASSUMED"}
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "assumptions.yaml"


class RegisterError(ValueError):
    pass


class Register:
    def __init__(self, path: Path | str = DEFAULT_PATH):
        self.path = Path(path)
        with open(self.path) as f:
            self.items: dict = yaml.safe_load(f)["items"]
        self.validate()

    # ---------- validation ----------
    def validate(self) -> None:
        errors = []
        for key, it in self.items.items():
            tag = it.get("tag")
            if tag not in TAGS:
                errors.append(f"{key}: tag '{tag}' not in {TAGS}")
            if not (it.get("source") or it.get("reason")):
                errors.append(f"{key}: needs a source or a reason")
            if it.get("status") == "ASK":
                continue  # value deliberately missing
            has_num = any(k in it for k in ("low", "base", "high"))
            if not has_num and "value" not in it:
                errors.append(f"{key}: no base/value and not status ASK")
            if has_num:
                if "base" not in it:
                    errors.append(f"{key}: numeric item without base")
                lo, b, hi = it.get("low", it.get("base")), it.get("base"), it.get("high", it.get("base"))
                if all(isinstance(x, Number) for x in (lo, b, hi)) and not (lo <= b <= hi):
                    errors.append(f"{key}: need low <= base <= high, got {lo}, {b}, {hi}")
                # Rule: an ASSUMED number must be a visible range, never a single hidden number
                if tag == "ASSUMED" and ("low" not in it or "high" not in it):
                    errors.append(f"{key}: ASSUMED numeric item must give low and high")
        if errors:
            raise RegisterError("\n".join(errors))

    # ---------- queries ----------
    def get(self, key: str, case: str = "base"):
        """Return a value. case in {'low','base','high'} for numeric items."""
        if key not in self.items:
            raise KeyError(f"'{key}' is not in the register - add it with a tag first")
        it = self.items[key]
        if it.get("status") == "ASK":
            raise RegisterError(f"'{key}' is status ASK (no value yet): {it.get('reason')}")
        if "value" in it:
            return it["value"]
        if case not in ("low", "base", "high"):
            raise ValueError(case)
        return it.get(case, it["base"])

    def scenario(self, key: str, name: str):
        """Named scenario from a dict-valued item, e.g. scenario('workload_mix', 'training_heavy')."""
        v = self.get(key)
        if not isinstance(v, dict) or name not in v:
            raise KeyError(f"'{key}' has no scenario '{name}'")
        return v[name]

    def tag(self, key: str) -> str:
        return self.items[key]["tag"]

    def open_questions(self) -> list[str]:
        return [k for k, it in self.items.items() if it.get("status") == "ASK"]

    def ranged(self) -> list[str]:
        """Numeric items with a real low/high spread -> candidates for the tornado."""
        return [k for k, it in self.items.items()
                if isinstance(it.get("low"), Number) and isinstance(it.get("high"), Number)
                and it["low"] != it["high"]]

    # ---------- export ----------
    def to_markdown(self) -> str:
        rows = ["| Item | Low | Base | High | Unit | Tag | Source / reason |",
                "|---|---|---|---|---|---|---|"]
        for k, it in self.items.items():
            if it.get("status") == "ASK":
                lo = b = hi = "ASK"
            elif "value" in it:
                lo, b, hi = "", str(it["value"]).replace("|", "/"), ""
            else:
                lo, b, hi = it.get("low", ""), it.get("base", ""), it.get("high", "")
            src = it.get("source") or it.get("reason", "")
            rows.append(f"| {k} | {lo} | {b} | {hi} | {it.get('unit', '')} | {it['tag']} | {src} |")
        return "\n".join(rows)


if __name__ == "__main__":
    r = Register()
    print(r.to_markdown())
    print("\nOpen questions (status ASK):", ", ".join(r.open_questions()))
