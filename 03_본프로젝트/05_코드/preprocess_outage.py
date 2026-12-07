"""고장 정제: outage.csv의 고장 구간에 신뢰도 표시 열을 붙인다 (12/6, 팀원 규칙 R1~R6 반영).

규칙과 열 설명은 팀원 문서 `01_문서/1206_고장정제_규칙.md`, 원래 구현은 팀원 노트북 `05_코드/outage_rules.ipynb`.
일괄 종료가 왜 생기는지는 `01_문서/1206_고장데이터_일괄종료_분석.md`(analyze_batch_end.py).
이 파일은 노트북의 계산을 그대로 옮긴 것이다(12/3 데이터로 팀원 결과와 같은 CSV가 나오는 것을 확인).
행은 하나도 지우지 않고 표시만 한다. 분석할 때 지표마다 골라 쓴다.
  - 고장 횟수:     exclude_count 가 빈칸
  - 시작 시간대:   exclude_timing 이 빈칸
  - 보수 시간:     dur_bound == '정확' (하한·상한·불확실은 참고)
운영 DB에는 아직 적재하지 않는다(load_db.py는 이 파일을 읽지 않음).

입력
- 2_정제/outage.csv          : preprocess.py 결과(승강기 이름 단위 고장 구간)
- 2_정제/elevator_link.csv   : preprocess_spec.py 결과(이름 → 일련번호, R1 기기 통합에 씀)
- 1b_원본_수집/elevator_status/*.json.gz 의 collected_at : 수집 시각
  (snapshot_log.csv는 같은 시각이 두 번 기록된 행이 섞여 있어 쓰지 않는다)

출력
- 2_정제/outage_flagged.csv  : outage.csv 열 + unit_id, f_* 6개, exclude_* 3개, dur_h, dur_bound

사용: uv run python 03_본프로젝트/05_코드/preprocess_outage.py
"""

from __future__ import annotations

import gzip
import itertools
import json

import pandas as pd
from data_paths import CLEAN, snapshot_files
from preprocess import GAP_MINUTES  # 수집 공백 기준(70분). preprocess.py·v_collect_gap과 같은 값

BATCH_END_MIN = 40        # 한 시각에 이 건수 이상이 동시에 끝나면 '대량 종료'(R2·R3)
LONG_TERM_HOURS = 24 * 7  # 이 시간 이상 멈추면 '장기 보수'(R4)

FLAGS = ["f_pre_existing", "f_start_gap", "f_end_gap", "f_batch_end", "f_long_term", "f_single_obs"]
COLUMNS = ["station_no", "elevator_nm", "seq", "status", "start_at", "end_at", "start_known", "unit_id",
           *FLAGS, "exclude_count", "exclude_duration", "exclude_timing", "dur_h", "dur_bound"]


def snapshot_times() -> pd.Series:
    """elevator_status 원본 파일의 수집 시각(초 단위 내림, 시간대 정보 제거)을 중복 없이 정렬해 돌려준다."""
    times = set()
    for p in snapshot_files("elevator_status"):
        with gzip.open(p, "rt", encoding="utf-8") as f:
            times.add(pd.Timestamp(json.load(f)["collected_at"]).tz_localize(None).floor("s"))
    return pd.Series(sorted(times))


def unit_ids(outage: pd.DataFrame, link: pd.DataFrame) -> list[str]:
    """R1: 이름이 바뀌어도 일련번호가 같으면 같은 기기. 일련번호가 없으면 '역번호|승강기명'."""
    serial = link.set_index(["station_no", "elevator_nm"]).serial_no
    return [
        str(int(serial[(s, n)])) if (s, n) in serial.index and pd.notna(serial[(s, n)]) else f"{s}|{n}"
        for s, n in zip(outage.station_no, outage.elevator_nm)
    ]


def duration_reason(r) -> str:
    """보수 시간을 정확값으로 못 쓰는 이유. 여러 개면 ';'로 잇는다."""
    why = []
    if pd.isna(r.end_at):
        why.append("진행 중")
    if r.start_known == 0:
        why.append("시작 모름")
    if r.f_batch_end:
        why.append("대량 종료")
    if r.f_end_gap:
        why.append("공백 후 종료")
    return ";".join(why)


def flag_outages(outage: pd.DataFrame, link: pd.DataFrame, snap_times: pd.Series,
                 gap_minutes: int = GAP_MINUTES, batch_end_min: int = BATCH_END_MIN,
                 long_term_hours: float = LONG_TERM_HOURS) -> pd.DataFrame:
    """고장 구간마다 표시 열을 붙인다. 입력 행 수와 순서를 그대로 유지한다."""
    o = outage.copy()
    o["start_at"] = pd.to_datetime(o.start_at)
    o["end_at"] = pd.to_datetime(o.end_at)  # 빈칸 = 아직 보수중

    snap_times = pd.Series(sorted(snap_times)).reset_index(drop=True)
    first, last = snap_times.iloc[0], snap_times.iloc[-1]
    pairs = list(itertools.pairwise(snap_times))
    gap_after = {b for a, b in pairs if (b - a).total_seconds() / 60 > gap_minutes}  # 공백 바로 뒤 수집 시각
    next_snap = dict(pairs)
    end_counts = o.end_at.value_counts()
    batch_times = set(end_counts[end_counts >= batch_end_min].index)

    o["unit_id"] = unit_ids(o, link)
    o["dur_h"] = ((o.end_at.fillna(last) - o.start_at).dt.total_seconds() / 3600).round(2)

    o["f_pre_existing"] = (o.start_at == first).astype(int)                           # R5 수집 시작 때 이미 고장
    o["f_start_gap"] = ((o.start_known == 0) & (o.f_pre_existing == 0)).astype(int)  # R5 공백 뒤 처음 보임
    o["f_end_gap"] = o.end_at.isin(gap_after).astype(int)                             # R5 공백 뒤 끝남
    o["f_batch_end"] = o.end_at.isin(batch_times).astype(int)                         # R2·R3 대량 종료
    o["f_long_term"] = (o.dur_h >= long_term_hours).astype(int)                       # R4 장기 보수
    o["f_single_obs"] = [int(pd.notna(e) and next_snap.get(s) == e)                   # R6 1회만 보임
                         for s, e in zip(o.start_at, o.end_at)]

    o["exclude_count"] = o.f_pre_existing.map({1: "수집 전 시작", 0: ""})
    o["exclude_timing"] = o.start_known.map({0: "시작 모름", 1: ""})
    o["exclude_duration"] = o.apply(duration_reason, axis=1)

    longer = o.end_at.isna() | (o.start_known == 0)       # 실제는 관측보다 김
    shorter = (o.f_batch_end == 1) | (o.f_end_gap == 1)   # 실제는 관측보다 짧음
    o["dur_bound"] = "정확"
    o.loc[longer & ~shorter, "dur_bound"] = "하한"
    o.loc[shorter & ~longer, "dur_bound"] = "상한"
    o.loc[longer & shorter, "dur_bound"] = "불확실"
    return o[COLUMNS]


def main() -> None:
    outage = pd.read_csv(CLEAN / "outage.csv", encoding="utf-8-sig")
    link = pd.read_csv(CLEAN / "elevator_link.csv", encoding="utf-8-sig")
    times = snapshot_times()
    o = flag_outages(outage, link, times)
    o.to_csv(CLEAN / "outage_flagged.csv", index=False, encoding="utf-8-sig")

    use = o[o.exclude_count == ""]
    print(f"수집 {len(times)}회 ({times.iloc[0]} ~ {times.iloc[-1]}), 고장 구간 {len(o):,}건 → 2_정제/outage_flagged.csv")
    print("표시:", o[FLAGS].sum().to_dict())
    print(f"고장 횟수에 쓰는 건  {len(use):,}건 / {use.unit_id.nunique():,}대")
    print(f"시작 시간대에 쓰는 건 {(o.exclude_timing == '').sum():,}건")
    exact = o[o.dur_bound == "정확"]
    print(f"보수 시간(정확)       {len(exact):,}건, 중앙값 {exact.dur_h.median():.1f}시간")


if __name__ == "__main__":
    main()
