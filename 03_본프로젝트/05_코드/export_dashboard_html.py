"""대시보드 정적 HTML 내보내기: MySQL 데이터를 한 번 읽어 서버 없이 열리는 HTML 한 파일로 만든다.

실행(저장소 루트에서): uv run python 03_본프로젝트/05_코드/export_dashboard_html.py
결과: 저장소 맨 위 `대시보드.html`. 더블클릭하면 브라우저에서 열린다(MySQL·Streamlit·인터넷 불필요).

12/7 최종판부터 화면 구성이 app.py(Streamlit)와 다르다. 이 파일은 'DB 구현'(무엇을 왜 어떻게 만들었나)과
'서비스'(교통약자·역 관리자) 두 메뉴로 된 제출용 화면이고, app.py는 수집 중 운영하던 서비스 화면 그대로다
(결정: 01_문서/1207_대시보드_최종판_개편_결정.md). 화면 코드는 dashboard_template.html, 고정 서술은
dashboard_story.py에 있고, 이 스크립트는 db.py 질의 결과와 서술을 JSON으로 바꿔 자리표시자에 넣기만 한다.
숫자는 모두 여기서 DB로 센다. '지금'은 마지막 수집 시각 기준이다.
"""

from __future__ import annotations

import base64
import io
import json
import math
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import dashboard_story as story
import db
import pandas as pd
from palette import LINE_COLORS, ROUTE_COLORS, SERIES, badge_ink

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "dashboard_template.html"
OUT = HERE.parents[1] / "대시보드.html"
FIG_DIR = HERE.parent / "04_결과" / "그림"
# 군집 대상(cluster_runs의 key)별로 visualize.py가 그린 그림. (파일, 설명)
CLUSTER_FIGS = {
    "all": [("q3_cluster_scatter.png", "전체 기기 군집(주성분 2축)"), ("q3_cluster_profile.png", "위험군별 입력 지표 평균")],
    "ev": [("q3_cluster_scatter_ev_es.png", "엘리베이터·에스컬레이터를 따로 군집한 결과")],
    "es": [("q3_cluster_scatter_ev_es.png", "엘리베이터·에스컬레이터를 따로 군집한 결과")],
    "broken": [("q3_cluster_scatter_broken.png", "고장 1회 이상 기기만 군집"),
               ("q3_cluster_scatter_ev_es_broken.png", "고장 1회 이상, 엘리베이터·에스컬레이터 따로")],
}
PLACEHOLDER = "/*__DATA__*/null"
FONT_PLACEHOLDER = "/*__FONT__*/"
# 본문 글꼴 Noto Sans KR(가변, SIL OFL 1.1). 화면에 쓰인 글자만 잘라 HTML 안에 넣는다. 없으면 시스템 글꼴로 대신한다.
FONT_CANDIDATES = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "NotoSansKR-VF.ttf",
                   Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts/NotoSansKR-VF.ttf"]


def _cell(v):
    """JSON으로 바꿀 수 있는 값으로: 시각은 'YYYY-MM-DD HH:MM', 결측은 null, numpy·Decimal 수는 파이썬 수."""
    if v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NaT:
        return None
    if isinstance(v, pd.Timestamp | datetime):
        return pd.Timestamp(v).strftime("%Y-%m-%d %H:%M")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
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


def one(sql: str) -> dict:
    return record(db.query(sql).iloc[0].to_dict())


# ───────────────────────── DB 구현 화면용
def db_objects() -> tuple[list[dict], list[dict]]:
    """기본 테이블(층별)과 뷰의 행 수. dashboard_story.LAYERS가 실제 테이블과 다르면 멈춘다."""
    objs = db.query("SELECT table_name AS nm, table_type AS tp FROM information_schema.tables "
                    "WHERE table_schema = DATABASE()")
    base = set(objs.loc[objs.tp == "BASE TABLE", "nm"])
    listed = [t for _, _, ts in story.LAYERS for t in ts]
    if sorted(listed) != sorted(base):
        raise SystemExit(f"dashboard_story.LAYERS와 DB 테이블이 다릅니다: 빠짐 {sorted(base - set(listed))}, "
                         f"없음 {sorted(set(listed) - base)}")
    tables = []
    for layer, _, ts in story.LAYERS:
        for t in ts:
            n = int(db.query(f"SELECT COUNT(*) AS n FROM `{t}`").n.iloc[0])
            tables.append({"layer": layer, "table": t, "rows": n, "role": story.TABLE_ROLE.get(t, "")})
    views = []
    for v in sorted(objs.loc[objs.tp == "VIEW", "nm"]):
        n = None if v in story.BIG_VIEWS else int(db.query(f"SELECT COUNT(*) AS n FROM `{v}`").n.iloc[0])
        views.append({"view": v, "rows": n, "role": story.VIEW_ROLE.get(v, "")})
    return tables, views


def constraints() -> dict:
    df = db.query("SELECT constraint_type AS tp, COUNT(*) AS n FROM information_schema.table_constraints "
                  "WHERE table_schema = DATABASE() GROUP BY constraint_type")
    return {r.tp: int(r.n) for r in df.itertuples()}


def foreign_keys() -> pd.DataFrame:
    return db.query(
        "SELECT k.table_name AS child, GROUP_CONCAT(k.column_name ORDER BY k.ordinal_position) AS cols, "
        "k.referenced_table_name AS parent, r.delete_rule AS on_delete, k.constraint_name AS fk "
        "FROM information_schema.key_column_usage k JOIN information_schema.referential_constraints r "
        "ON r.constraint_schema = k.constraint_schema AND r.constraint_name = k.constraint_name "
        "WHERE k.table_schema = DATABASE() AND k.referenced_table_name IS NOT NULL "
        "GROUP BY k.table_name, k.referenced_table_name, r.delete_rule, k.constraint_name ORDER BY child, parent")


def table_keys() -> pd.DataFrame:
    """테이블별 PK·UNIQUE 열과 CHECK 개수."""
    return db.query(
        "SELECT tc.table_name AS tbl, tc.constraint_type AS tp, tc.constraint_name AS nm, "
        "GROUP_CONCAT(k.column_name ORDER BY k.ordinal_position) AS cols "
        "FROM information_schema.table_constraints tc LEFT JOIN information_schema.key_column_usage k "
        "ON k.constraint_schema = tc.constraint_schema AND k.table_name = tc.table_name "
        "AND k.constraint_name = tc.constraint_name "
        "WHERE tc.table_schema = DATABASE() AND tc.constraint_type IN ('PRIMARY KEY', 'UNIQUE', 'CHECK') "
        "GROUP BY tc.table_name, tc.constraint_type, tc.constraint_name ORDER BY tbl, tp, nm")


def link_stats() -> dict:
    """서로 다른 출처를 잇는 키의 연결 결과(지금 DB 기준)."""
    d = one("SELECT (SELECT COUNT(*) FROM station) AS n_station, (SELECT COUNT(*) FROM station_complex) AS n_complex, "
            "(SELECT COUNT(*) FROM line) AS n_line, (SELECT COUNT(*) FROM transfer) AS n_transfer, "
            "(SELECT COUNT(*) FROM elevator) AS n_elev, (SELECT COUNT(*) FROM elevator WHERE kind = 'EV') AS n_ev, "
            "(SELECT COUNT(*) FROM elevator WHERE kind = 'ES') AS n_es, "
            "(SELECT COUNT(*) FROM elevator WHERE kesa_no IS NOT NULL) AS n_linked, "
            "(SELECT COUNT(*) FROM elevator WHERE kind = 'EV' AND kesa_no IS NOT NULL) AS n_ev_linked, "
            "(SELECT COUNT(*) FROM elevator WHERE kind = 'ES' AND kesa_no IS NOT NULL) AS n_es_linked, "
            "(SELECT COUNT(*) FROM elevator_spec) AS n_spec, "
            "(SELECT COUNT(*) FROM elevator_spec s WHERE NOT EXISTS "
            " (SELECT 1 FROM elevator e WHERE e.kesa_no = s.kesa_no)) AS n_spec_unmatched, "
            "(SELECT COUNT(*) FROM es_registry) AS n_es_reg, "
            "(SELECT COUNT(*) FROM es_registry r WHERE r.serial_no IN (SELECT kesa_no FROM elevator_spec)) AS n_es_reg_in_spec, "
            "(SELECT COUNT(*) FROM es_registry r WHERE r.serial_no IN "
            " (SELECT kesa_no FROM elevator WHERE kesa_no IS NOT NULL)) AS n_es_reg_linked, "
            "(SELECT COUNT(*) FROM maint_company) AS n_maint, (SELECT COUNT(*) FROM manufacturer) AS n_maker, "
            "(SELECT COUNT(DISTINCT maker_nm) FROM manufacturer) AS n_maker_nm, "
            "(SELECT COUNT(DISTINCT station_no) FROM ridership) AS n_station_ridership, "
            "(SELECT COUNT(DISTINCT station_no) FROM ridership_daily) AS n_station_daily, "
            "(SELECT COUNT(DISTINCT station_no) FROM elevator) AS n_station_elev")
    d["spec_kinds"] = table(db.query(
        "SELECT kind_nm, COUNT(*) AS n, SUM(EXISTS (SELECT 1 FROM elevator e WHERE e.kesa_no = s.kesa_no)) AS linked "
        "FROM elevator_spec s GROUP BY kind_nm ORDER BY n DESC"))
    d["maint_top"] = table(db.query(
        "SELECT m.maint_nm, COUNT(*) AS n FROM elevator_spec s JOIN maint_company m USING (maint_cd) "
        "GROUP BY m.maint_nm ORDER BY n DESC LIMIT 6"))
    d["maker_multi"] = table(db.query(
        "SELECT maker_nm, COUNT(*) AS n_code FROM manufacturer GROUP BY maker_nm HAVING COUNT(*) > 1 ORDER BY n_code DESC"))
    return d


def flag_summary() -> dict:
    d = one("SELECT COUNT(*) AS n_all, SUM(use_for_count) AS use_for_count, SUM(use_for_timing) AS use_for_timing, "
            "SUM(f_pre_existing) AS f_pre_existing, SUM(f_start_gap) AS f_start_gap, SUM(f_end_gap) AS f_end_gap, "
            "SUM(f_batch_end) AS f_batch_end, SUM(f_long_term) AS f_long_term, SUM(f_single_obs) AS f_single_obs, "
            "SUM(ongoing) AS ongoing, COUNT(DISTINCT IF(use_for_count = 1, elevator_no, NULL)) AS n_unit_counted, "
            "SUM(kind = 'EV' AND use_for_timing = 1) AS timing_ev, SUM(kind = 'ES' AND use_for_timing = 1) AS timing_es "
            "FROM v_outage_flagged")
    # 피해 추정에 실제로 들어간 건(시간대 이용 패턴이 있는 역사만). use_for_timing과 조금 다를 수 있다.
    d["impact_used"] = table(db.query("SELECT kind, SUM(n_timing) AS n_timing, SUM(n_fallback) AS n_fallback, "
                                      "COUNT(*) AS n_unit FROM v_unit_impact GROUP BY kind ORDER BY kind DESC"))
    d["dur_bound"] = table(db.query("SELECT dur_bound, COUNT(*) AS n FROM v_outage_flagged GROUP BY dur_bound "
                                    "ORDER BY FIELD(dur_bound, '정확', '하한', '상한', '불확실')"))
    d["batch_times"] = table(db.query(
        "SELECT end_at, COUNT(*) AS n FROM outage WHERE end_at IS NOT NULL GROUP BY end_at HAVING COUNT(*) >= 40 "
        "ORDER BY end_at"))
    return d


def cluster_figs() -> dict:
    """visualize.py의 군집 그림을 줄여(가로 1600px, WebP) data URI로. 같은 파일은 한 번만 넣고 이름으로 가리킨다."""
    from PIL import Image

    images, figs = {}, {}
    for key, items in CLUSTER_FIGS.items():
        for fn, caption in items:
            path = FIG_DIR / fn
            if not path.is_file():
                print(f"알림: 그림 {fn}이 없어 넣지 않습니다.")
                continue
            if fn not in images:
                im = Image.open(path).convert("RGB")
                im.thumbnail((1600, 1600))
                buf = io.BytesIO()
                im.save(buf, "WEBP", quality=82)
                images[fn] = "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
            figs.setdefault(key, []).append({"file": fn, "caption": caption})
    return {"images": images, "by_run": figs}


def cluster_runs() -> tuple[list, dict]:
    """대상(전체·엘리베이터·에스컬레이터·고장 1회 이상)별 가장 최근 군집 회차와 그 기기별 결과.

    cluster_run에는 대상 열이 없으므로 결과 기기의 종류와 고장 횟수로 대상을 정한다. 대상마다 최신 회차 하나만 쓴다.
    """
    runs = db.query(
        "SELECT r.run_id, r.run_at, r.k, r.silhouette, COUNT(*) AS n, COUNT(DISTINCT f.kind) AS n_kind, "
        "SUM(f.kind = 'EV') AS n_ev, MIN(f.n_outage) AS min_outage, "
        "(SELECT GROUP_CONCAT(x.feature_nm ORDER BY x.feature_nm SEPARATOR ', ') FROM run_feature x "
        " WHERE x.run_id = r.run_id) AS features "
        "FROM cluster_run r JOIN cluster_result c USING (run_id) JOIN v_elevator_features f USING (elevator_no) "
        "GROUP BY r.run_id, r.run_at, r.k, r.silhouette ORDER BY r.run_id DESC")
    picked: dict[str, dict] = {}
    for r in runs.to_dict("records"):
        if r["min_outage"] > 0:
            key, label = "broken", "고장 1회 이상"
        elif r["n_kind"] == 2:
            key, label = "all", "전체"
        else:
            key, label = ("ev", "엘리베이터") if r["n_ev"] else ("es", "에스컬레이터")
        if key not in picked:
            picked[key] = {**r, "key": key, "label": label}
    order = [k for k in ("all", "ev", "es", "broken") if k in picked]
    meta = [{k: _cell(v) for k, v in picked[k].items()} for k in order]
    ids = ",".join(str(int(picked[k]["run_id"])) for k in order) or "0"
    rows = db.query(
        "SELECT c.run_id, c.elevator_no, f.kind, c.cluster_no, t.cluster_nm, f.age_years_cont, f.inspect_issue, "
        "f.n_outage, f.n_outage_days, f.impact_sum "
        "FROM cluster_result c JOIN cluster_type t USING (run_id, cluster_no) "
        f"JOIN v_elevator_features f USING (elevator_no) WHERE c.run_id IN ({ids}) ORDER BY c.run_id, c.cluster_no")
    return meta, table(rows)


def workbench_images() -> dict[str, str]:
    """MySQL Workbench 시각화 PNG를 base64 data URI로 읽어 단일 HTML에 임베드한다."""
    design_dir = HERE.parent / "02_설계"
    files = {
        "erd_tables": design_dir / "ERD_workbench_5layer.png",
        "erd_views": design_dir / "ERD_workbench_views.png",
        "explain_ridership": FIG_DIR / "wb_explain_ridership.png",
        "explain_profile": FIG_DIR / "wb_explain_profile.png",
        "explain_priority": FIG_DIR / "wb_explain_unit_priority.png",
        "constraint_errors": FIG_DIR / "wb_constraint_errors.png",
        "schema_inspector": FIG_DIR / "wb_schema_inspector.png",
    }
    return {
        k: "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")
        for k, p in files.items()
        if p.exists()
    }


def collect() -> dict:
    runs, cluster = cluster_runs()
    tables, views = db_objects()
    up = db.unit_priority()
    return {
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "story": story.as_dict(),
        "colors": {"line": {str(k): [v, badge_ink(v)] for k, v in LINE_COLORS.items()}, "route": ROUTE_COLORS,
                   "series": SERIES},
        "period": record(db.collect_period()),
        # DB 구현
        "db_tables": tables, "db_views": views, "constraints": constraints(),
        "fks": table(foreign_keys()), "keys": table(table_keys()),
        "link": link_stats(), "flags": flag_summary(), "wb_imgs": workbench_images(),
        # 서비스·질의 결과
        "stations": table(db.stations(), ["station_nm", "line_no", "complex_id", "complex_nm"]),
        "profile": table(db.query(
            "SELECT complex_id, day_type, hour_slot, avg_all, avg_senior, "
            "ROUND(100 * avg_senior / NULLIF(avg_all, 0), 1) AS senior_pct "
            "FROM ridership_profile ORDER BY complex_id, day_type, hour_slot")),
        "elevators": table(db.query(
            "SELECT elevator_no, complex_id, station_nm, line_no, kind, elevator_nm, location, section, status_now, "
            "down_since, down_hours, down_start_known FROM v_elevator_now "
            "ORDER BY complex_id, status_now = '사용가능', kind DESC, line_no, elevator_nm")),
        "closures": table(db.query(
            "SELECT complex_id, station_nm, line_no, place, start_date, end_date, reason, detour "
            "FROM v_closure_now ORDER BY complex_id, start_date")),
        # 기기별 고장 이력 + 정제 표시(v_outage_flagged). 위치·상태·공백 겹침은 v_outage에서 붙인다.
        "history": table(db.query(
            "SELECT f.elevator_no, f.seq, f.complex_id, f.line_no, f.kind, f.elevator_nm, o.location, o.status, "
            "f.start_at, f.end_at, f.dur_h, f.start_known, o.gap_overlap, f.use_for_count, f.use_for_timing, "
            "f.dur_bound, f.f_pre_existing, f.f_start_gap, f.f_end_gap, f.f_batch_end, f.f_long_term, f.f_single_obs "
            "FROM v_outage_flagged f JOIN v_outage o USING (elevator_no, seq) "
            "ORDER BY f.complex_id, f.start_at DESC, f.elevator_nm")),
        "daily": table(db.outage_daily()),
        "complex_outage": table(db.complex_outage(20)),
        "ev_cut": table(db.ev_cut()),
        "unit_priority": table(up, [
            "priority_rank", "elevator_no", "kesa_no", "grade", "grade_nm", "complex_id", "complex_nm", "station_nm", "kind",
            "elevator_nm", "maint_nm", "maker_nm", "install_date", "age_years", "last_result", "inspect_issue",
            "n_outage", "n_outage_days", "n_outage_timing", "n_long_term", "is_down_now", "n_alt", "ev_cut",
            "target", "n_fallback", "impact_sum", "cluster_no", "cluster_nm"]),
        "maint_by_age": table(db.maint_by_age()),
        "cluster": cluster,
        "cluster_runs": runs,
        "cluster_figs": cluster_figs(),
        "hourly_total": table(db.hourly_total()),
        "collect_gap": table(db.collect_gap()),
        "load_log": table(db.load_log(30)),
        "load_summary": table(db.query(
            "SELECT source, result, COUNT(*) AS n, MIN(run_at) AS first_at, MAX(run_at) AS last_at "
            "FROM load_log GROUP BY source, result ORDER BY n DESC")),
    }


def font_face(text: str) -> str:
    """text에 쓰인 글자(+ 출력 가능한 ASCII)만 남긴 Noto Sans KR을 @font-face 한 줄로. 글꼴 파일이 없으면 빈 문자열."""
    src = next((p for p in FONT_CANDIDATES if p.is_file()), None)
    if src is None:
        print("알림: NotoSansKR-VF.ttf가 없어 글꼴을 넣지 않습니다(시스템 글꼴로 표시).")
        return ""
    from fontTools import subset
    from fontTools.ttLib import TTFont

    chars = {ord(c) for c in text if ord(c) >= 0x20} | set(range(0x20, 0x7F))
    opt = subset.Options()
    opt.flavor = "woff"  # woff2는 brotli가 필요해 zlib 압축 woff를 쓴다
    font = TTFont(src)
    sub = subset.Subsetter(opt)
    sub.populate(unicodes=chars)
    sub.subset(font)
    buf = io.BytesIO()
    font.save(buf)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return ("/* Noto Sans KR (c) Google, SIL Open Font License 1.1, 이 화면에 쓰인 글자만 남긴 부분집합 */"
            f'@font-face{{font-family:"NotoKR";src:url(data:font/woff;base64,{b64}) format("woff");'
            "font-weight:100 900;font-display:swap}")


def main() -> None:
    data = json.dumps(collect(), ensure_ascii=False, separators=(",", ":"))
    data = data.replace("</", "<\\/")  # 문자열 안의 '</script>'가 스크립트 태그를 닫지 않게
    tpl = TEMPLATE.read_text(encoding="utf-8")
    if tpl.count(PLACEHOLDER) != 1:
        raise SystemExit(f"템플릿에 자리표시자 {PLACEHOLDER!r}가 정확히 한 번 있어야 합니다.")
    if tpl.count(FONT_PLACEHOLDER) != 1:
        raise SystemExit(f"템플릿에 글꼴 자리표시자 {FONT_PLACEHOLDER!r}가 정확히 한 번 있어야 합니다.")
    html = tpl.replace(PLACEHOLDER, data)
    OUT.write_text(html.replace(FONT_PLACEHOLDER, font_face(html)), encoding="utf-8")
    print(f"저장: {OUT} ({OUT.stat().st_size / 1024:,.0f} KB)")


if __name__ == "__main__":
    main()
