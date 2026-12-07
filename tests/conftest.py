import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load_scenarios():
    return json.loads((ROOT / "scenarios" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]


def dig(obj, dotted):
    for part in dotted.split("."):
        obj = obj[part]
    return obj


def check_expect(result: dict, expect: dict) -> list[str]:
    """결과(도구 반환 dict)를 기대값과 비교해 틀린 점 목록을 돌려준다."""
    errs = []
    by_ch = {r["channel"]: r for r in result["results"]}
    for ch, fields in expect.items():
        r = by_ch.get(ch)
        if r is None or "error" in r:
            errs.append(f"{ch}: 결과 없음/오류 {r}")
            continue
        for k, v in fields.items():
            got = dig(r, k)
            if got != v:
                errs.append(f"{ch}.{k}: 기대 {v!r}, 실제 {got!r}")
    return errs


@pytest.fixture(scope="session")
def scenarios():
    return load_scenarios()
