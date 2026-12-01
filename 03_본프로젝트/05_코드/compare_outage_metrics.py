"""12/3 회의 안건 2·3 자료: 같은 비가동 이력을 여러 기준으로 세면 역사 순위가 어떻게 달라지는가 (조회만, DB 변경 없음).

엘리베이터(EV) 비가동만 본다(계단 없는 경로를 끊는 승강기). 기간 안에 시작 시각을 아는 구간(start_known = 1)만 쓴다.
기준
- hours      : 관측 비가동 시간 합(지금 v_priority가 쓰는 기준). 저녁 일괄 종료로 길게 잡힐 수 있다
- n_outage   : 비가동 횟수
- n_days     : 비가동이 시작된 날 수
- n_peak     : 고령 피크(10~16시)에 시작된 비가동 횟수
- senior_hit : 비가동이 시작된 그 시각의 고령 이용 추정 합(2026 일별 실측이 있는 날은 v_senior_est_hour, 없는 날은
               2025 같은 요일구분·시간대 평균 ridership_profile). "고장 1건의 무게"를 시작 시각 기준으로 센 값
출력: 04_결과/csv/회의자료/고장지표_비교.csv (역사별 다섯 값과 순위), 콘솔에 기준별 상위 10과 상위 20 겹침 수
사용: python 05_코드/compare_outage_metrics.py [시작일 종료일]   # 기본: 수집 전체 기간
"""

from __future__ import annotations

import sys
import warnings

import pandas as pd
from load_db import PROJECT_DIR, connect

warnings.filterwarnings("ignore", category=UserWarning)  # pandas가 pymysql 연결에 내는 경고
OUT = PROJECT_DIR / "04_결과" / "csv" / "회의자료" / "고장지표_비교.csv"
PEAK = range(10, 17)  # 10~16시 시작(시간대 10~16)

SQL = """
SELECT o.complex_id, c.complex_nm, o.elevator_no, o.start_at, o.hours,
       COALESCE(h.est_senior, p.avg_senior) AS senior_at_start,
       n.n_ev
FROM v_outage o
JOIN station_complex c USING (complex_id)
JOIN (SELECT s.complex_id, COUNT(*) AS n_ev FROM elevator e JOIN station s USING (station_no)
      WHERE e.kind = 'EV' GROUP BY s.complex_id) n USING (complex_id)
LEFT JOIN v_senior_est_hour h
       ON h.complex_id = o.complex_id AND h.ride_date = DATE(o.start_at)
      AND h.hour_slot = IF(HOUR(o.start_at) < 6, IF(HOUR(o.start_at) = 0, 24, 5), HOUR(o.start_at))
LEFT JOIN ridership_profile p
       ON p.complex_id = o.complex_id
      AND p.day_type = IF(DAYOFWEEK(o.start_at) IN (1, 7), '주말', '평일')
      AND p.hour_slot = IF(HOUR(o.start_at) < 6, IF(HOUR(o.start_at) = 0, 24, 5), HOUR(o.start_at))
WHERE o.kind = 'EV' AND o.start_known = 1 AND o.start_at >= %s AND o.start_at < %s
"""

METRICS = ["hours", "n_outage", "n_days", "n_peak", "senior_hit"]


def main(argv: list[str]) -> None:
    start, end = (argv + ["2000-01-01", "2100-01-01"])[:2] if len(argv) >= 2 else ("2000-01-01", "2100-01-01")
    conn = connect()
    try:
        df = pd.read_sql(SQL, conn, params=(start, end))
    finally:
        conn.close()
    df["start_at"] = pd.to_datetime(df.start_at)
    g = df.groupby(["complex_id", "complex_nm", "n_ev"])
    out = pd.DataFrame({
        "hours": g.hours.sum().round(1),
        "n_outage": g.size(),
        "n_days": g.start_at.apply(lambda s: s.dt.date.nunique()),
        "n_peak": g.start_at.apply(lambda s: int(s.dt.hour.isin(PEAK).sum())),
        "senior_hit": g.senior_at_start.sum().round(0),
    }).reset_index()
    for m in METRICS:  # 동점은 같은 순위(min)
        out[f"rank_{m}"] = out[m].rank(ascending=False, method="min").astype(int)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.sort_values("rank_senior_hit").to_csv(OUT, index=False, encoding="utf-8-sig")

    print(f"기간 {start} ~ {end}, EV 비가동(시작 앎) {len(df)}건, 역사 {len(out)}곳, "
          f"10~16시 시작 {int(df.start_at.dt.hour.isin(PEAK).sum())}건")
    for m in METRICS:
        top = out.nsmallest(10, f"rank_{m}")
        print(f"\n[{m}] " + ", ".join(f"{r.complex_nm}({getattr(r, m):g})" for r in top.itertuples()))
    top20 = {m: set(out.nsmallest(20, f"rank_{m}").complex_id) for m in METRICS}
    print("\n상위 20 겹침 수(행 기준 × 열 기준):")
    print(pd.DataFrame([[len(top20[a] & top20[b]) for b in METRICS] for a in METRICS], index=METRICS, columns=METRICS))


if __name__ == "__main__":
    main(sys.argv[1:])
