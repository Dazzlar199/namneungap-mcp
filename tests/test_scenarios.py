"""기획서 테스트 시나리오 5개(scenarios/scenarios.json)를 도구 함수로 직접 실행해 기대값과 대조."""
import json

import pytest

from namneungap import server
from conftest import check_expect, load_scenarios

SCENARIOS = load_scenarios()


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario_expected_values(sc):
    fn = getattr(server, sc["tool"])
    result = fn(**sc["arguments"])
    assert check_expect(result, sc["expect"]) == []


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario_is_deterministic(sc):
    fn = getattr(server, sc["tool"])
    a = json.dumps(fn(**sc["arguments"]), ensure_ascii=False, sort_keys=True)
    b = json.dumps(fn(**sc["arguments"]), ensure_ascii=False, sort_keys=True)
    assert a == b


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario_results_carry_sources(sc):
    result = getattr(server, sc["tool"])(**sc["arguments"])
    assert result["table_version"] == "2026-11-27"
    for b in result["basis"]:
        assert b["discount_rule"]["source"]["url"].startswith("https://")
        for line in b["fee_lines"]:
            assert line["source"]["url"].startswith("https://")
            assert line["source"]["checked"] == "2026-11-27"
