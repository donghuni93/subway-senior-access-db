"""2025년 시간대 이용 패턴을 2026년에 빌려 써도 되는지 검증한다(DB 불필요).

근거 자료: OA-12252 역 × 월 × 시간대 승하차(07_데이터/raw/api/ridership_monthly_hour.json.gz, fetch_ridership_2026.py).
2025년과 2026년의 같은 달끼리, 1~8호선 역마다 24개 시간대(04시~익일 03시) 승차+하차 벡터를 비교한다.
- 모양: 피어슨 상관계수(1에 가까우면 몇 시에 붐비는가가 같다)
- 규모: 2026 합계 ÷ 2025 합계

출력: 04_결과/csv/검증/시간대모양_역별.csv (월 × 역), 시간대모양_월별요약.csv
사용: python 05_코드/validate_profile_2026.py
"""

from __future__ import annotations

import gzip
import json

import pandas as pd
from collect import PROJECT_DIR
from preprocess import station_key

RAW = PROJECT_DIR / "07_데이터" / "raw" / "api" / "ridership_monthly_hour.json.gz"
STATION_CSV = PROJECT_DIR / "07_데이터" / "clean" / "station.csv"
OUT_DIR = PROJECT_DIR / "04_결과" / "csv" / "검증"
HOURS = list(range(4, 24)) + [0, 1, 2, 3]  # API 열 HR_4 … HR_23, HR_0 … HR_3
LINES = {f"{i}호선": i for i in range(1, 9)}


def load_profiles() -> pd.DataFrame:
    """행: (월, station_no), 열: 시간대 24개 승차+하차. 역명은 preprocess.station_key로 STATION에 연결한다."""
    with gzip.open(RAW, "rt", encoding="utf-8") as f:
        raw_rows = json.load(f)["rows"]
    # 원천 오류: 2026-03·2026-07은 모든 역이 내용까지 똑같은 행으로 두 번 들어 있다(12/2 확인). 완전히 같은 행은 하나만 쓴다.
    seen: set[str] = set()
    rows = []
    for r in raw_rows:
        sig = json.dumps(r, sort_keys=True, ensure_ascii=False)
        if sig not in seen:
            seen.add(sig)
            rows.append(r)
    if len(rows) < len(raw_rows):
        print(f"원본의 완전 중복 행 {len(raw_rows) - len(rows)}개를 뺐다")
    st = pd.read_csv(STATION_CSV, encoding="utf-8-sig")
    by_key = {station_key(int(r.line_no), r.station_nm): int(r.station_no) for r in st.itertuples()}
    recs = []
    for r in rows:
        line = LINES.get(r["SBWY_ROUT_LN_NM"])
        if line is None:
            continue
        no = by_key.get(station_key(line, r["STTN"]))
        if no is None:
            continue
        vec = [float(r.get(f"HR_{h}_GET_ON_NOPE") or 0) + float(r.get(f"HR_{h}_GET_OFF_NOPE") or 0) for h in HOURS]
        recs.append({"ym": r["USE_MM"], "station_no": no, **{f"h{h:02d}": v for h, v in zip(HOURS, vec)}})
    # 환승역 표기 차이로 같은 역이 두 번 나오면 더한다
    return pd.DataFrame(recs).groupby(["ym", "station_no"], as_index=False).sum()


def compare(df: pd.DataFrame) -> pd.DataFrame:
    hcols = [c for c in df.columns if c.startswith("h")]
    out = []
    for m in range(1, 13):
        a = df[df.ym == f"2025{m:02d}"].set_index("station_no")[hcols]
        b = df[df.ym == f"2026{m:02d}"].set_index("station_no")[hcols]
        common = a.index.intersection(b.index)
        for no in common:
            x, y = a.loc[no], b.loc[no]
            if x.sum() < 30000 or y.sum() == 0:  # 월 3만 회 미만 역은 비율이 흔들려 뺀다
                continue
            out.append({"month": m, "station_no": no, "corr": round(float(x.corr(y)), 4),
                        "ratio_2026_2025": round(float(y.sum() / x.sum()), 4)})
    return pd.DataFrame(out)


def main() -> None:
    res = compare(load_profiles())
    summary = res.groupby("month").agg(
        n_station=("station_no", "count"),
        corr_median=("corr", "median"),
        corr_p10=("corr", lambda s: s.quantile(0.10)),
        corr_min=("corr", "min"),
        n_corr_below_095=("corr", lambda s: int((s < 0.95).sum())),
        ratio_median=("ratio_2026_2025", "median"),
        ratio_p10=("ratio_2026_2025", lambda s: s.quantile(0.10)),
        ratio_p90=("ratio_2026_2025", lambda s: s.quantile(0.90)),
    ).round(4).reset_index()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    res.to_csv(OUT_DIR / "시간대모양_역별.csv", index=False, encoding="utf-8-sig")
    summary.to_csv(OUT_DIR / "시간대모양_월별요약.csv", index=False, encoding="utf-8-sig")
    print(summary.to_string(index=False))
    print(f"전체 {len(res)}건: 상관 중앙값 {res['corr'].median():.4f}, 0.95 미만 {int((res['corr'] < 0.95).sum())}건")


if __name__ == "__main__":
    main()
