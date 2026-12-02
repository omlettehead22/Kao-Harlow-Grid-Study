import pytest, yaml
from kao.register import Register, RegisterError

def _write(tmp_path, items):
    p = tmp_path / "a.yaml"; p.write_text(yaml.safe_dump({"items": items})); return p

def test_real_register_loads_and_validates():
    r = Register()
    assert r.get("it_klon03_mw") == 17.6 and r.get("it_klon03_mw", "high") == 22.0
    assert r.tag("gen_emergency_hours_cap") == "SOURCED"

def test_no_open_questions_and_ask_items_blocked(tmp_path):
    assert Register().open_questions() == []          # every gap now has a value or a range
    r = Register(_write(tmp_path, {"x": {"status": "ASK", "tag": "ASSUMED", "reason": "r"}}))
    assert r.open_questions() == ["x"]
    with pytest.raises(RegisterError):
        r.get("x")

def test_sourced_missing_values():
    r = Register()
    assert r.get("fx_usd_per_gbp") == 1.3238
    assert r.get("diesel_price_gbp_per_l", "high") == pytest.approx(1.913)
    assert r.get("diesel_price_gbp_per_l") == pytest.approx(1.913 / 1.2, abs=1e-3)

def test_hypothesis_arithmetic():
    # 43.5 MVA x 0.95 / PUE 1.2 = 34.4 MW IT  < Phase 2 = 35.2 MW IT
    r = Register()
    it_max = r.get("grid_cap_mva_dated") * r.get("power_factor") / r.get("pue_sla")
    phase2 = r.get("it_klon01_mw") + r.get("it_klon02_mw") + r.get("it_klon03_mw")
    assert it_max == pytest.approx(34.44, abs=0.01)
    assert phase2 == pytest.approx(35.2) and phase2 > it_max

def test_generator_fleet_arithmetic():
    g = Register().get("gen_installed_mwe")
    assert g["KLON01"] == pytest.approx(3*1.760 + 4*1.808)
    assert g["KLON03"] == pytest.approx(11*3.2)

@pytest.mark.parametrize("bad", [
    {"x": {"base": 1, "tag": "GUESS", "source": "s"}},                       # bad tag
    {"x": {"base": 1, "tag": "SOURCED"}},                                    # no source
    {"x": {"base": 1, "tag": "ASSUMED", "reason": "r"}},                     # hidden single number
    {"x": {"low": 3, "base": 1, "high": 5, "tag": "ASSUMED", "reason": "r"}},# low > base
])
def test_validation_rejects(tmp_path, bad):
    with pytest.raises(RegisterError):
        Register(_write(tmp_path, bad))

def test_unknown_key(tmp_path):
    with pytest.raises(KeyError):
        Register().get("made_up_number")
