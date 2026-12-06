"""고장 정제(preprocess_outage.flag_outages) 규칙 R1~R6 단위 테스트."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "05_코드"))
import preprocess_outage as po

T = pd.Timestamp


def snaps() -> pd.Series:
    """11/1 00~05시 매시 수집, 06~08시 공백(70분 초과), 09~12시 매시."""
    hours = [0, 1, 2, 3, 4, 5, 9, 10, 11, 12]
    return pd.Series([T(f"2026-11-01 {h:02d}:00:00") for h in hours])


def outage_row(nm, start, end, known=1, seq=1, station=100):
    return {"station_no": station, "elevator_nm": nm, "seq": seq, "status": "보수중",
            "start_at": f"2026-11-01 {start}:00:00", "end_at": None if end is None else f"2026-11-01 {end}:00:00",
            "start_known": known}


LINK = pd.DataFrame({
    "station_no": [100, 100, 100],
    "elevator_nm": ["옛이름 1호기", "새이름 1호기", "일련번호없음"],
    "serial_no": [1234567.0, 1234567.0, None],
})


def run(rows, **kw):
    return po.flag_outages(pd.DataFrame(rows), LINK, snaps(), **kw).set_index("elevator_nm", drop=False)


def test_r1_renamed_elevator_shares_unit_id():
    o = run([outage_row("옛이름 1호기", "01", "02"), outage_row("새이름 1호기", "03", "04"),
             outage_row("일련번호없음", "01", "02"), outage_row("목록에없음", "01", "02")])
    assert o.loc["옛이름 1호기", "unit_id"] == o.loc["새이름 1호기", "unit_id"] == "1234567"
    assert o.loc["일련번호없음", "unit_id"] == "100|일련번호없음"
    assert o.loc["목록에없음", "unit_id"] == "100|목록에없음"


def test_rows_are_never_dropped_and_columns_fixed():
    rows = [outage_row(f"E{i}", "01", "02") for i in range(5)]
    o = run(rows)
    assert len(o) == 5 and list(o.columns) == po.COLUMNS


def test_r5_pre_existing_excluded_from_count_only():
    o = run([outage_row("A", "00", "02", known=0)])
    r = o.loc["A"]
    assert r.f_pre_existing == 1 and r.f_start_gap == 0
    assert r.exclude_count == "수집 전 시작" and r.exclude_timing == "시작 모름"
    assert r.dur_bound == "하한"


def test_r5_start_after_gap_kept_in_count():
    o = run([outage_row("A", "09", "11", known=0)])
    r = o.loc["A"]
    assert r.f_start_gap == 1 and r.exclude_count == "" and r.exclude_timing == "시작 모름"


def test_r5_end_after_gap_is_upper_bound():
    o = run([outage_row("A", "04", "09")])
    r = o.loc["A"]
    assert r.f_end_gap == 1 and r.dur_bound == "상한" and r.exclude_duration == "공백 후 종료"


def test_r3_batch_end_threshold():
    rows = [outage_row(f"E{i}", "01", "03") for i in range(3)] + [outage_row("혼자", "01", "04")]
    o = run(rows, batch_end_min=3)
    assert o.loc["E0", "f_batch_end"] == 1 and o.loc["E0", "dur_bound"] == "상한"
    assert o.loc["E0", "exclude_count"] == ""                      # 횟수에는 넣는다
    assert o.loc["혼자", "f_batch_end"] == 0 and o.loc["혼자", "dur_bound"] == "정확"


def test_r4_long_term_and_ongoing():
    o = run([outage_row("장기", "01", "12"), outage_row("진행", "10", None)], long_term_hours=10)
    assert o.loc["장기", "f_long_term"] == 1 and o.loc["장기", "dur_h"] == 11.0
    r = o.loc["진행"]
    assert r.dur_h == 2.0 and r.exclude_duration == "진행 중" and r.dur_bound == "하한"  # 마지막 수집(12시)까지


def test_r6_single_observation():
    o = run([outage_row("한번", "02", "03"), outage_row("두번", "02", "04"), outage_row("공백걸침", "05", "09")])
    assert o.loc["한번", "f_single_obs"] == 1
    assert o.loc["두번", "f_single_obs"] == 0
    assert o.loc["공백걸침", "f_single_obs"] == 1  # 다음 수집이 공백 뒤 9시 → 노트북과 같게 1회로 본다


def test_unknown_start_and_batch_end_is_uncertain():
    rows = [outage_row(f"E{i}", "10", "12", known=0) for i in range(2)]
    o = run(rows, batch_end_min=2)
    assert o.loc["E0", "dur_bound"] == "불확실"
    assert o.loc["E0", "exclude_duration"] == "시작 모름;대량 종료"
