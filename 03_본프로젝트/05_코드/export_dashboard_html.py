"""대시보드 정적 HTML 내보내기: MySQL 데이터를 한 번 읽어 서버 없이 열리는 HTML 한 파일로 만든다.

실행(저장소 루트에서): uv run python 03_본프로젝트/05_코드/export_dashboard_html.py
결과: 저장소 맨 위 `대시보드.html`. 더블클릭하면 브라우저에서 열린다(MySQL·Streamlit·인터넷 불필요).
화면 구성과 문구는 app.py(Streamlit)와 같다. 화면 코드는 dashboard_template.html에 있고, 이 스크립트는
db.py 질의 결과를 JSON으로 바꿔 템플릿의 자리표시자에 넣기만 한다. '지금'은 마지막 수집 시각 기준이다.
수집이 끝나거나 데이터를 다시 적재하면 이 스크립트를 다시 실행한다.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime
from pathlib import Path

import db
import pandas as pd

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "dashboard_template.html"
OUT = HERE.parents[1] / "대시보드.html"
PLACEHOLDER = "/*__DATA__*/null"


def _cell(v):
    """JSON으로 바꿀 수 있는 값으로: 시각은 'YYYY-MM-DD HH:MM', 결측은 null, numpy 수는 파이썬 수."""
    if v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NaT:
        return None
    if isinstance(v, pd.Timestamp | datetime):
        return pd.Timestamp(v).strftime("%Y-%m-%d %H:%M")
    if isinstance(v, date):
        return v.isoformat()
    if hasattr(v, "item"):  # numpy 스칼라
        v = v.item()
        if isinstance(v, float) and math.isnan(v):
            return None
    return v


def table(df: pd.DataFrame, cols: list[str] | None = None) -> dict:
    """DataFrame → {cols, rows}(행은 배열). 열 이름을 행마다 반복하지 않아 파일이 작다."""
    if cols is not None:
        df = df[cols]
    df = df.astype(object).where(df.notna(), None)
    return {"cols": list(df.columns), "rows": [[_cell(v) for v in r] for r in df.itertuples(index=False)]}


def record(d: dict | None) -> dict | None:
    return None if d is None else {k: _cell(v) for k, v in d.items()}


def collect() -> dict:
    run = db.cluster_run_latest()
    cr = db.cluster_latest()
    return {
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "period": record(db.collect_period()),
        "stations": table(db.stations(), ["station_nm", "line_no", "complex_id", "complex_nm"]),
        # 역별 화면은 역사마다 질의하던 것을 전체 행으로 한 번에 넣고 브라우저에서 complex_id로 거른다
        "profile": table(db.query(
            "SELECT complex_id, day_type, hour_slot, avg_all, avg_senior, "
            "ROUND(100 * avg_senior / NULLIF(avg_all, 0), 1) AS senior_pct "
            "FROM ridership_profile ORDER BY complex_id, day_type, hour_slot")),
        "elevators": table(db.query(
            "SELECT complex_id, station_nm, line_no, kind, elevator_nm, location, section, status_now, down_since, "
            "down_hours, down_start_known FROM v_elevator_now "
            "ORDER BY complex_id, status_now = '사용가능', kind DESC, line_no, elevator_nm")),
        "closures": table(db.query(
            "SELECT complex_id, station_nm, line_no, place, start_date, end_date, reason, detour "
            "FROM v_closure_now ORDER BY complex_id, start_date")),
        "history": table(db.query(
            "SELECT complex_id, line_no, kind, elevator_nm, location, status, start_at, end_at, hours, "
            "start_known, gap_overlap FROM v_outage ORDER BY complex_id, start_at DESC, elevator_nm")),
        "summary": db.outage_summary(),
        "exposure": table(db.complex_exposure(20)),
        "daily": table(db.outage_daily()),
        "complex_outage": table(db.complex_outage(20)),
        "ev_cut": table(db.ev_cut()),
        "unit_priority": table(db.unit_priority(), [
            "priority_rank", "grade", "grade_nm", "complex_id", "complex_nm", "kind", "elevator_nm", "maint_nm",
            "age_years", "inspect_issue", "n_outage", "n_outage_days", "n_long_term", "is_down_now", "n_alt",
            "impact_sum"]),
        "maint_by_age": table(db.maint_by_age()),
        "cluster": table(cr, ["cluster_no", "cluster_nm", "age_years", "inspect_issue", "n_outage", "n_outage_days"]),
        "cluster_run": record(run),
        "hourly_total": table(db.hourly_total()),
        "collect_gap": table(db.collect_gap()),
        "load_log": table(db.load_log(30)),
    }


def main() -> None:
    data = json.dumps(collect(), ensure_ascii=False, separators=(",", ":"))
    data = data.replace("</", "<\\/")  # 문자열 안의 '</script>'가 스크립트 태그를 닫지 않게
    tpl = TEMPLATE.read_text(encoding="utf-8")
    if tpl.count(PLACEHOLDER) != 1:
        raise SystemExit(f"템플릿에 자리표시자 {PLACEHOLDER!r}가 정확히 한 번 있어야 합니다.")
    OUT.write_text(tpl.replace(PLACEHOLDER, data), encoding="utf-8")
    print(f"저장: {OUT} ({OUT.stat().st_size / 1024:,.0f} KB)")


if __name__ == "__main__":
    main()
