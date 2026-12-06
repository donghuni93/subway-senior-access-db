import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "05_코드"))
import pandas as pd
import preprocess as pp
from preprocess import AVAILABLE, complex_key, line_from_code, norm_name, outage_intervals, station_key, to_seconds

DOWN = "보수중"


def t(h):
    return datetime(2026, 11, 17, h)


def test_outage_open_close_and_reopen():
    a = ("A",)
    obs = [(t(1), {a: AVAILABLE}), (t(2), {a: DOWN}), (t(3), {a: DOWN}), (t(4), {a: AVAILABLE}), (t(5), {a: DOWN})]
    recs = outage_intervals(obs)
    assert [(r["seq"], r["start_at"], r["end_at"]) for r in recs] == [(1, t(2), t(4)), (2, t(5), None)]


def test_outage_missing_observation_keeps_interval_open():
    a = ("A",)
    obs = [(t(1), {a: DOWN}), (t(2), {}), (t(3), {a: DOWN}), (t(4), {a: AVAILABLE})]
    recs = outage_intervals(obs)
    assert len(recs) == 1 and recs[0]["start_at"] == t(1) and recs[0]["end_at"] == t(4)


def test_outage_down_at_first_snapshot_starts_there():
    recs = outage_intervals([(t(1), {("A",): DOWN, ("B",): AVAILABLE})])
    assert len(recs) == 1 and recs[0]["key"] == ("A",) and recs[0]["end_at"] is None


def test_start_known_open_at_first_snapshot_is_unknown():
    a, b = ("A",), ("B",)
    obs = [(t(1), {a: DOWN, b: AVAILABLE}), (t(2), {a: DOWN, b: DOWN}), (t(3), {a: AVAILABLE, b: DOWN})]
    recs = {r["key"]: r for r in outage_intervals(obs)}
    assert recs[a]["start_known"] == 0 and recs[a]["end_at"] == t(3)  # 첫 관측에 이미 비가동 → 시작 모름
    assert recs[b]["start_known"] == 1 and recs[b]["start_at"] == t(2)  # 가동 관측 뒤 시작 → 시작 앎


def test_start_known_reopen_and_late_first_observation():
    a, c = ("A",), ("C",)
    obs = [(t(1), {a: DOWN}), (t(2), {a: AVAILABLE}), (t(3), {a: DOWN, c: DOWN})]
    recs = outage_intervals(obs)
    assert [(r["key"], r["seq"], r["start_known"]) for r in recs] == [(a, 1, 0), (a, 2, 1), (c, 1, 0)]


def test_start_known_after_collection_gap_is_unknown():
    a = ("A",)
    # 02시 → 11시 40분 공백(70분 초과) 직후 처음 보인 비가동은 실제 시작이 공백 안 어딘가이다
    obs = [(t(1), {a: AVAILABLE}), (t(2), {a: AVAILABLE}), (datetime(2026, 11, 17, 11, 40, 29), {a: DOWN})]
    recs = outage_intervals(obs)
    assert len(recs) == 1 and recs[0]["start_known"] == 0


def test_start_known_after_elevator_missing_is_unknown():
    a = ("A",)
    # 수집은 매시 이어졌지만 이 승강기가 응답에서 빠져 있다가 비가동으로 다시 나타남
    obs = [(t(0), {a: AVAILABLE}), (t(1), {}), (t(10), {}), (t(11), {a: DOWN})]
    recs = outage_intervals(obs)
    assert len(recs) == 1 and recs[0]["start_known"] == 0


def test_start_known_normal_hourly_open_is_known():
    a = ("A",)
    obs = [(t(1), {a: AVAILABLE}), (datetime(2026, 11, 17, 2, 0, 30), {a: DOWN})]  # 간격 60분 남짓
    recs = outage_intervals(obs)
    assert len(recs) == 1 and recs[0]["start_known"] == 1


def test_start_known_first_seen_down_still_unknown():
    recs = outage_intervals([(t(1), {("A",): DOWN})])
    assert recs[0]["start_known"] == 0


def test_norm_name():
    assert norm_name("서울역(1)") == "서울"
    assert norm_name("서울역") == "서울"
    assert norm_name("동대문역사문화공원(DDP)") == "동대문역사문화공원"
    assert norm_name("건대입구(") == "건대입구"
    assert norm_name("역삼") == "역삼"


def test_complex_key_groups_transfer_stations():
    assert complex_key(1, "서울역") == complex_key(4, "서울역")
    assert complex_key(3, "충무로") == complex_key(4, "충무로")
    assert complex_key(4, "총신대입구(이수)") == complex_key(7, "이수")  # 호선마다 이름이 다른 역사
    assert complex_key(8, "암사") != complex_key(8, "암사역사공원")  # 다른 역


def test_station_key_renamed_and_abbreviated():
    assert station_key(4, "당고개") == (4, "불암산")
    assert station_key(6, "DMC") == (6, "디지털미디어시티")
    assert station_key(2, "을지3가") == (2, "을지로3가")


def test_line_from_code():
    assert [line_from_code(n) for n in (150, 244, 329, 409, 2511, 2611, 2711, 2811)] == [1, 2, 3, 4, 5, 6, 7, 8]


def test_to_seconds():
    assert to_seconds("2:13") == 133
    assert to_seconds("") is None


# ---------------------------------------------------------------- 12/7 이름 통합(R1), 수집 기록의 파일 없는 시각
def snap(h, rows):
    return {"collected_at": f"2026-11-17T{h:02d}:00:01+09:00", "rows": rows}


def status_row(name, use):
    return {"STN_CD": "0150", "STN_NM": "서울역", "ELVTR_NM": name, "USE_YN": use, "ELVTR_SE": "ES",
            "INSTL_PSTN": "", "OPR_SEC": ""}


def test_load_rename_follows_chain(tmp_path):
    p = tmp_path / "rename.csv"
    pd.DataFrame([{"station_no": 150, "old_nm": "A", "new_nm": "B", "serial_no": "1"},
                  {"station_no": 150, "old_nm": "B", "new_nm": "C", "serial_no": "1"}]).to_csv(p, index=False)
    assert pp.load_rename(p) == {(150, "A"): "C", (150, "B"): "C"}
    assert pp.load_rename(tmp_path / "없음.csv") == {}


def test_renamed_elevator_merges_and_outage_closes_under_new_name(monkeypatch):
    docs = [snap(1, [status_row("ES 2호기", AVAILABLE)]), snap(2, [status_row("ES 2호기", DOWN)]),
            snap(3, [status_row("ES 내부 2호기", DOWN)]), snap(4, [status_row("ES 내부 2호기", AVAILABLE)])]
    monkeypatch.setattr(pp, "load_snapshots", lambda source: docs if source == "elevator_status" else [])
    rename = {(150, "ES 2호기"): "ES 내부 2호기"}
    ev = pp.build_elevator({"0150": 150}, rename)
    assert list(ev.elevator_nm) == ["ES 내부 2호기"]  # 두 이름이 한 행으로
    out = pp.build_outage(ev, {"0150": 150}, rename)
    assert len(out) == 1 and out.start_at[0] == datetime(2026, 11, 17, 2, 0, 1)
    assert out.end_at[0] == datetime(2026, 11, 17, 4, 0, 1) and out.start_known[0] == 1
    # 통합하지 않으면 옛 이름의 고장이 닫히지 않는다
    raw = pp.build_outage(pp.build_elevator({"0150": 150}), {"0150": 150})
    assert raw.end_at.isna().sum() == 1


def test_snapshot_log_marks_ok_rows_without_file_as_skip(monkeypatch, tmp_path):
    pd.DataFrame([
        {"source": "elevator_status", "collected_at": "2026-11-17T01:00:01+09:00", "row_count": 3,
         "result": "ok", "message": "20261117_0100.json.gz"},
        {"source": "elevator_status", "collected_at": "2026-11-17T02:00:01+09:00", "row_count": 3,
         "result": "ok", "message": "20261117_0200.json.gz"},
        {"source": "elevator_status", "collected_at": "2026-11-17T03:00:01+09:00", "row_count": 0,
         "result": "error", "message": "timeout"},
    ]).to_csv(tmp_path / "collect_log.csv", index=False, encoding="utf-8-sig")
    monkeypatch.setattr(pp, "SNAP", tmp_path)
    log = pp.build_snapshot_log({"elevator_status": {"2026-11-17 01:00:01"}})
    assert list(log.result) == ["ok", "skip", "error"]
    assert log.message.iloc[1].startswith("파일 없음")


def test_snapshot_files_stop_at_collect_end(tmp_path, monkeypatch):
    """수집 기간 끝(data_paths.COLLECT_END, 12/7 00:00) 이후 파일과 임시 파일은 읽지 않는다."""
    import data_paths
    src = tmp_path / "elevator_status"
    src.mkdir()
    for name in ["20261206_2200.json.gz", "20261206_2300.json.gz", "20261207_0000.json.gz",
                 "20261207_0100.json.gz", "20261130_0100.json.tmp"]:
        (src / name).write_bytes(b"")
    monkeypatch.setattr(data_paths, "SNAP", tmp_path)
    assert [p.name for p in data_paths.snapshot_files("elevator_status")] == [
        "20261206_2200.json.gz", "20261206_2300.json.gz"]
