"""ver2에서 더한 정제·검증·수집 함수 테스트 (원본 파일·DB·네트워크 없이 가짜 행으로 시험한다)."""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "05_코드"))
import fetch_ridership_2026
import preprocess
import validate_profile_2026

STATION = pd.DataFrame({
    "station_no": [150, 426, 2738, 432],
    "line_no": [1, 4, 7, 4],
    "station_nm": ["서울역", "서울역", "이수", "총신대입구(이수)"],
})


@pytest.fixture
def raw(monkeypatch):
    """preprocess.load_raw(name)가 돌려줄 행을 테스트마다 넣는다. note()로 쌓이는 매칭 실패 목록도 비운다."""
    store: dict[str, list[dict]] = {}
    monkeypatch.setattr(preprocess, "load_raw", lambda name: store[name])
    monkeypatch.setattr(preprocess, "unmatched", [])
    return store


def test_ridership_daily_matches_by_line_and_name(raw):
    raw["ridership_daily_2026"] = [
        {"USE_YMD": "20261120", "SBWY_ROUT_LN_NM": "1호선", "SBWY_STNS_NM": "서울역", "GTON_TNOPE": "100", "GTOFF_TNOPE": "90"},
        {"USE_YMD": "20261120", "SBWY_ROUT_LN_NM": "4호선", "SBWY_STNS_NM": "서울역", "GTON_TNOPE": "50", "GTOFF_TNOPE": "40"},
        # 옛 이름(7호선 총신대입구 → 이수)도 별칭표로 찾는다
        {"USE_YMD": "20261120", "SBWY_ROUT_LN_NM": "7호선", "SBWY_STNS_NM": "총신대입구(이수)", "GTON_TNOPE": "7", "GTOFF_TNOPE": "3"},
    ]
    df = preprocess.build_ridership_daily(STATION).set_index("station_no")
    assert df.loc[150, "board_all"] == 100 and df.loc[426, "alight_all"] == 40  # 같은 역명도 호선으로 구분
    assert df.loc[2738, "board_all"] == 7
    assert str(df.loc[150, "ride_date"]) == "2026-11-20"


def test_ridership_daily_sums_duplicates_and_skips_out_of_scope(raw):
    raw["ridership_daily_2026"] = [
        {"USE_YMD": "20261120", "SBWY_ROUT_LN_NM": "1호선", "SBWY_STNS_NM": "서울역", "GTON_TNOPE": "10", "GTOFF_TNOPE": "1"},
        {"USE_YMD": "20261120", "SBWY_ROUT_LN_NM": "1호선", "SBWY_STNS_NM": "서울역(1)", "GTON_TNOPE": "5", "GTOFF_TNOPE": "2"},
        {"USE_YMD": "20261120", "SBWY_ROUT_LN_NM": "9호선", "SBWY_STNS_NM": "노량진", "GTON_TNOPE": "99", "GTOFF_TNOPE": "99"},
        {"USE_YMD": "20261120", "SBWY_ROUT_LN_NM": "7호선", "SBWY_STNS_NM": "부천시청", "GTON_TNOPE": "99", "GTOFF_TNOPE": "99"},
    ]
    df = preprocess.build_ridership_daily(STATION)
    assert len(df) == 1 and df.iloc[0].board_all == 15 and df.iloc[0].alight_all == 3  # 표기만 다른 같은 역은 더한다
    assert [u["key"] for u in preprocess.unmatched] == ["7호선 부천시청"]  # 1~8호선인데 못 찾은 역만 기록, 9호선은 범위 밖


def test_population_senior_sums_bands_by_sex(raw):
    row = {"statsYm": "202611", "totNmprCnt": "1000"}
    for a in range(0, 101, 10):
        row[f"male{a}AgeNmprCnt"] = "10"
        row[f"feml{a}AgeNmprCnt"] = "20"
    raw["population_seoul"] = [row, dict(row)]  # 같은 달이 두 번 와도 한 행
    df = preprocess.build_population_senior()
    assert df.to_dict("records") == [{"base_ym": "202611", "pop_total": 1000, "pop_60s": 30, "pop_70plus": 120}]


def test_profile_compare_shape_and_scale():
    hcols = [f"h{h:02d}" for h in validate_profile_2026.HOURS]
    base = [1000.0 * (1 + (i % 6)) for i in range(24)]  # 월 합계 3만 회 이상
    rows = [
        {"ym": "202510", "station_no": 150, **dict(zip(hcols, base))},
        {"ym": "202610", "station_no": 150, **dict(zip(hcols, [v * 1.1 for v in base]))},  # 모양 같고 10% 증가
        {"ym": "202510", "station_no": 999, **dict(zip(hcols, [1.0] * 24))},  # 월 3만 회 미만은 제외
        {"ym": "202610", "station_no": 999, **dict(zip(hcols, [1.0] * 24))},
    ]
    res = validate_profile_2026.compare(pd.DataFrame(rows))
    assert res.station_no.tolist() == [150]
    assert res.iloc[0]["corr"] == pytest.approx(1.0) and res.iloc[0]["ratio_2026_2025"] == pytest.approx(1.1)


def test_fetch_period_pages_and_empty(monkeypatch):
    pages = {1: {"CardSubwayTime": {"list_total_count": 1500, "row": [{"i": n} for n in range(1000)]}},
             1001: {"CardSubwayTime": {"list_total_count": 1500, "row": [{"i": n} for n in range(500)]}}}

    def fake_get(url):
        start = int(url.split("/CardSubwayTime/")[1].split("/")[0])
        return pages[start]

    monkeypatch.setattr(fetch_ridership_2026, "http_get_json", fake_get)
    assert len(fetch_ridership_2026.fetch_period("KEY", "CardSubwayTime", "202610")) == 1500
    monkeypatch.setattr(fetch_ridership_2026, "http_get_json", lambda url: {"RESULT": {"CODE": "INFO-200"}})
    assert fetch_ridership_2026.fetch_period("KEY", "CardSubwayTime", "202612") == []  # 자료 없는 기간
