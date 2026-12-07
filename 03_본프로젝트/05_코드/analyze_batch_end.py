"""승강기 '보수중' 일괄 종료 분석 (12/6). 문서: 01_문서/1206_고장데이터_일괄종료_분석.md

가동현황 API(OA-15994) 스냅샷을 시각 순서로 이어 '보수중' 대수와 시각별 새 고장·복구를 세고,
같은 수집 회차의 엘리베이터 API(OA-22740, oprtngSitu M/S)와 대조해 일괄 종료가 원천 기록 방식인지 확인한다.
원본만 읽고 DB는 쓰지 않는다.

입력: 1b_원본_수집/elevator_status/*.json.gz, 1b_원본_수집/elevator_ev/*.json.gz, 2_정제/station.csv,
      2_정제/outage_flagged.csv (preprocess_outage.py 결과)
출력: 04_결과/csv/고장분석/
  - 시각별_상태변화.csv      수집 시각마다 직전 보수중 대수, 새 고장, 복구, 복구 비율, 직전 수집과 간격
  - 일괄종료_목록.csv        복구 BATCH_MIN건 이상 시각: 종류·호선 구성, 풀린 기기와 남은 기기의 연속 보수중 관측 횟수
  - 두API_대조.csv           엘리베이터별 상태 변화(시작·종료)마다 두 API 시차(시간, 음수 = 엘리베이터 API가 먼저)
  - 시작시간대별_고장.csv    고장 시작 시간대별 건수, 대량 종료 비율, 보수 시간 중앙값

사용: uv run python 03_본프로젝트/05_코드/analyze_batch_end.py
"""

from __future__ import annotations

import gzip
import itertools
import json

import numpy as np
import pandas as pd
from data_paths import CLEAN, PROJECT_DIR, SNAP
from preprocess import AVAILABLE, GAP_MINUTES

OUT = PROJECT_DIR / "04_결과" / "csv" / "고장분석"
BATCH_MIN = 40  # preprocess_outage.BATCH_END_MIN과 같은 값(동시 복구 건수)


def read_source(source: str, fields: tuple[str, ...]) -> pd.DataFrame:
    """스냅샷 파일 → (file, t, 필드…) 행. file은 수집 회차 키(파일 이름 앞부분)."""
    recs = []
    for p in sorted((SNAP / source).glob("*.json.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as f:
            d = json.load(f)
        t = pd.Timestamp(d["collected_at"]).tz_localize(None).floor("s")
        stem = p.name.removesuffix(".json.gz")
        recs.extend((stem, t, *(r.get(k) for k in fields)) for r in d["rows"])
    return pd.DataFrame(recs, columns=["file", "t", *fields])


def status_matrix() -> pd.DataFrame:
    """행 = (역코드, 승강기명, 종류), 열 = 수집 시각, 값 = 1(보수중)/0(사용가능)/NaN(그 회차에 없음)."""
    df = read_source("elevator_status", ("STN_CD", "ELVTR_NM", "ELVTR_SE", "USE_YN"))
    df = df[df.ELVTR_SE.isin(["EV", "ES"])].drop_duplicates(["t", "STN_CD", "ELVTR_NM"])
    df["down"] = (df.USE_YN != AVAILABLE).astype(int)
    return df.pivot_table(index=["STN_CD", "ELVTR_NM", "ELVTR_SE"], columns="t", values="down")


def transitions(down: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for a, b in itertools.pairwise(down.columns):
        x, y = down[a], down[b]
        both = x.notna() & y.notna()
        before = int(x[both].sum())
        rec = int(((x == 1) & (y == 0) & both).sum())
        rows.append({"t": b, "interval_min": round((b - a).total_seconds() / 60), "down_before": before,
                     "new_down": int(((x == 0) & (y == 1) & both).sum()), "recovered": rec,
                     "recover_rate_pct": round(rec / before * 100, 1) if before else None})
    tr = pd.DataFrame(rows)
    tr["after_gap"] = (tr.interval_min > GAP_MINUTES).astype(int)
    return tr


def run_lengths(m: np.ndarray, rows: np.ndarray, i: int) -> pd.Series:
    """열 i 직전까지 연속으로 보수중(1)으로 관측된 횟수."""
    out = []
    for r in rows:
        n = 0
        for v in m[r, :i][::-1]:
            if v != 1:
                break
            n += 1
        out.append(n)
    return pd.Series(out, dtype=float)


def batch_table(down: pd.DataFrame, tr: pd.DataFrame) -> pd.DataFrame:
    line_of = pd.read_csv(CLEAN / "station.csv", encoding="utf-8-sig").set_index("station_no").line_no
    idx = down.index.to_frame(index=False)
    idx["line"] = idx.STN_CD.astype(int).map(line_of)
    m, ts = down.to_numpy(), list(down.columns)
    res = []
    for _, b in tr[tr.recovered >= BATCH_MIN].iterrows():
        i = ts.index(b.t)
        rec = ((m[:, i - 1] == 1) & (m[:, i] == 0)).nonzero()[0]
        stay = ((m[:, i - 1] == 1) & (m[:, i] == 1)).nonzero()[0]
        r = idx.iloc[rec]
        res.append({"t": b.t, "after_gap": b.after_gap, "down_before": b.down_before, "recovered": len(rec),
                    "recover_rate_pct": b.recover_rate_pct, "ES": int((r.ELVTR_SE == "ES").sum()),
                    "EV": int((r.ELVTR_SE == "EV").sum()), "lines": r.line.nunique(),
                    "by_line": " ".join(f"{int(k)}호선:{v}" for k, v in r.line.value_counts().sort_index().items()),
                    "remaining": len(stay), "recovered_run_median": run_lengths(m, rec, i).median(),
                    "remaining_run_median": run_lengths(m, stay, i).median()})
    return pd.DataFrame(res)


def api_compare(down: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """같은 수집 회차(파일 이름)끼리 두 API의 엘리베이터 상태를 맞춰 상태 변화 시차를 잰다."""
    st = read_source("elevator_status", ("STN_CD", "ELVTR_NM", "ELVTR_SE", "USE_YN"))
    st = st[st.ELVTR_SE == "EV"].assign(down=lambda d: (d.USE_YN != AVAILABLE).astype(int))
    ev = read_source("elevator_ev", ("stnCd", "fcltNm", "oprtngSitu")).dropna(subset=["oprtngSitu"])
    ev = ev.assign(ev_down=(ev.oprtngSitu == "S").astype(int)).rename(columns={"stnCd": "STN_CD", "fcltNm": "ELVTR_NM"})
    mm = st.merge(ev[["file", "STN_CD", "ELVTR_NM", "ev_down"]], on=["file", "STN_CD", "ELVTR_NM"])
    mm = mm.drop_duplicates(["t", "STN_CD", "ELVTR_NM"]).sort_values(["STN_CD", "ELVTR_NM", "t"])
    agree = float((mm.down == mm.ev_down).mean())

    def changes(col: str) -> pd.DataFrame:
        prev = mm.groupby(["STN_CD", "ELVTR_NM"])[col].shift()
        ch = mm[prev.notna() & (prev != mm[col])]
        return ch.assign(kind=np.where(ch[col] == 1, "start", "end"))[["STN_CD", "ELVTR_NM", "t", "kind"]]

    a, b = changes("down"), changes("ev_down")
    rows = []
    for (s, n, k), g in a.groupby(["STN_CD", "ELVTR_NM", "kind"]):
        bt = b[(b.STN_CD == s) & (b.ELVTR_NM == n) & (b.kind == k)].t
        for t in g.t:
            if bt.empty:
                continue
            d = (bt - t).dt.total_seconds() / 3600
            lag = d.loc[d.abs().idxmin()]
            if abs(lag) <= 48:
                rows.append({"STN_CD": s, "ELVTR_NM": n, "kind": k, "t_status_api": t, "lag_h": round(lag, 2)})
    return pd.DataFrame(rows), agree


def start_hour_table() -> pd.DataFrame:
    o = pd.read_csv(CLEAN / "outage_flagged.csv", encoding="utf-8-sig", parse_dates=["start_at"])
    o = o[o.start_known == 1]
    band = pd.cut(o.start_at.dt.hour, [-1, 5, 8, 17, 21, 23], labels=["0-5시", "6-8시", "9-17시", "18-21시", "22-23시"])
    return o.groupby(band, observed=True).agg(n=("dur_h", "size"), batch_end_rate=("f_batch_end", "mean"),
                                              dur_h_median=("dur_h", "median")).round(2).reset_index(names="start_band")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    down = status_matrix()
    tr = transitions(down)
    bt = batch_table(down, tr)
    lag, agree = api_compare(down)
    sh = start_hour_table()
    for name, df in {"시각별_상태변화": tr, "일괄종료_목록": bt, "두API_대조": lag, "시작시간대별_고장": sh}.items():
        df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig")

    normal = tr[(tr.recovered < BATCH_MIN) & (tr.after_gap == 0)]
    true_batch = bt[bt.after_gap == 0]
    print(f"수집 {down.shape[1]}회 ({down.columns[0]} ~ {down.columns[-1]}) → {OUT}")
    print(f"평소 시간당 복구 비율 중앙값 {normal.recover_rate_pct.median():.1f}%, 90% {normal.recover_rate_pct.quantile(.9):.1f}%")
    print(f"일괄 종료 {len(true_batch)}회(공백 직후 {len(bt) - len(true_batch)}회 제외), "
          f"복구 비율 {true_batch.recover_rate_pct.min():.0f}~{true_batch.recover_rate_pct.max():.0f}%")
    print(bt[["t", "after_gap", "down_before", "recovered", "recover_rate_pct", "ES", "EV", "lines",
              "recovered_run_median", "remaining_run_median"]].to_string(index=False))
    print(f"\n두 API 상태 일치 {agree * 100:.1f}%")
    print(lag.groupby("kind").lag_h.agg(n="size", ev_api_first=lambda s: (s < 0).mean(), same=lambda s: (s == 0).mean(),
                                         median="median").round(2).to_string())
    print("\n" + sh.to_string(index=False))


if __name__ == "__main__":
    main()
