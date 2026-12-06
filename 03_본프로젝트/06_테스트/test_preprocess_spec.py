import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "05_코드"))
import preprocess_spec as ps


def test_kesa_no_strips_hyphen():
    assert ps.kesa_no("0155-440") == "0155440"
    assert ps.kesa_no("") is None
    assert ps.kesa_no(None) is None


@pytest.mark.parametrize(("name", "unit"), [
    ("승강기)에스컬레이터-서울(1)역 4번출구 4호기", 4),
    ("승강기)에스컬레이터-창동역 2번 출입구 E/S 1200형 7호기", 7),  # 형식 숫자(1200)가 아니라 호기
    ("승강기)에스컬레이터-청량리(1) 5번출구 상행6", 6),            # 'N호기' 없이 끝 숫자
    ("승강기)에스컬레이터-신풍 3번 출입구 외부 3호기[P2410043]", 3),
    ("승강기)에스컬레이터-어딘가 계단측", None),
])
def test_unit_of(name, unit):
    assert ps.unit_of(name) == unit


def kesa_row(no, maint=("M1", "업체1"), maker=("K1", "제조1")):
    return {"elevatorNo": no, "elvtrKindNm": "에스컬레이터", "buldNm": "역", "installationPlace": "",
            "frstInstallationDe": "2000-01-01", "installationDe": "2000-01-01", "elvtrModel": "확인불가",
            "ratedSpeed": ".5 M/MIN", "ratedCap": "", "elvtrStts": "운행중", "lastInspctDe": "2026-11-01",
            "lastInspctKind": "정기", "lastResultNm": "합격", "mntCpnyCd": maint[0], "mntCpnyNm": maint[1],
            "mnfcturCpnyCd": maker[0], "manufacturerName": maker[1]}


def test_build_kesa_splits_company_tables():
    company, maker, spec = ps.build_kesa([kesa_row("1"), kesa_row("2"), kesa_row("3", maint=("M2", "업체2"))])
    assert list(company.maint_cd) == ["M1", "M2"]
    assert len(maker) == 1
    assert len(spec) == 3 and "mntCpnyNm" not in spec.columns  # 기기 표에는 코드만 남는다
    assert spec.loc[spec.kesa_no == "1", "install_place"].isna().all()  # 빈 값은 NULL


def test_build_kesa_rejects_code_with_two_names():
    with pytest.raises(ValueError):
        ps.build_kesa([kesa_row("1"), kesa_row("2", maint=("M1", "다른 이름"))])


def test_build_link_ev_es_and_duplicate(monkeypatch):
    ev = [{"rows": [{"stnCd": "0150", "fcltNm": "EV-A", "elvtrSn": "0150-001"}]}]
    monkeypatch.setattr(ps, "load_snapshots", lambda source: ev)
    elevator = pd.DataFrame([
        {"station_no": 150, "kind": "EV", "elevator_nm": "EV-A"},
        {"station_no": 150, "kind": "ES", "elevator_nm": "ES 1호기"},
        {"station_no": 150, "kind": "ES", "elevator_nm": "ES 내부 2호기"},  # 이름이 바뀌어 같은 기기가 두 행
        {"station_no": 150, "kind": "ES", "elevator_nm": "ES 내부 2"},
        {"station_no": 150, "kind": "ES", "elevator_nm": "ES 9호기"},       # 설치현황에 없음
    ])
    es_reg = pd.DataFrame([{"station_no": 150, "unit_no": 1, "serial_no": "1800001"},
                           {"station_no": 150, "unit_no": 2, "serial_no": "1800002"}])
    link = ps.build_link(elevator, es_reg, {"0150001", "1800001", "1800002"})
    assert list(link.link_method) == ["ev_sn", "es_unit", "dup", "dup", "none"]
    assert list(link.kesa_no.fillna("")) == ["0150001", "1800001", "", "", ""]


def test_build_rename_picks_last_seen_name_and_keeps_old_rows():
    link = pd.DataFrame([
        {"station_no": 150, "elevator_nm": "ES 2호기", "serial_no": "1800002"},
        {"station_no": 150, "elevator_nm": "ES 내부 2호기", "serial_no": "1800002"},
        {"station_no": 150, "elevator_nm": "ES 3호기", "serial_no": "1800003"},     # 같은 시각에 둘 다 보임 → 묶지 않음
        {"station_no": 150, "elevator_nm": "ES 3호기 상행", "serial_no": "1800003"},
        {"station_no": 150, "elevator_nm": "ES 1호기", "serial_no": "1800001"},
    ])
    seen = {(150, "ES 2호기"): ("t1", "t2"), (150, "ES 내부 2호기"): ("t3", "t5"),
            (150, "ES 3호기"): ("t1", "t5"), (150, "ES 3호기 상행"): ("t2", "t5"), (150, "ES 1호기"): ("t1", "t5")}
    old = pd.DataFrame([{"station_no": 150, "old_nm": "옛 이름", "new_nm": "ES 1호기", "serial_no": "1800001"}])
    df = ps.build_rename(link, seen, old)
    assert df[["old_nm", "new_nm"]].values.tolist() == [["ES 2호기", "ES 내부 2호기"], ["옛 이름", "ES 1호기"]]
