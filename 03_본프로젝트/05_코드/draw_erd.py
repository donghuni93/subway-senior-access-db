"""MySQL information_schema에서 테이블·열·키·외래키를 읽어 ERD를 그린다 (matplotlib).

출력: 02_설계/ERD.png
사용: python 05_코드/draw_erd.py
12/7 기기 단위(테이블 20개)에 맞춰 배치를 다시 짰다. 윗줄은 부모(기준 정보), 아랫줄은 자식이고
외래키 선이 상자를 가로지르지 않도록 자식을 부모 바로 아래나 옆 칸에 둔다.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import myloginpath
import pymysql
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch

PROJECT_DIR = Path(__file__).resolve().parents[1]
OUT = PROJECT_DIR / "02_설계" / "ERD.png"
DB = "subway_access_db"

# 표시 위치 (열, 위쪽 y): y는 그림 단위로 아래로 갈수록 커진다
LAYOUT = {
    # 윗줄(y = 0): 공단 업체 ← 공단 제원 ← 승강기 → 역 → 노선·역사 ← 이용 프로필, 관계 없는 테이블
    "maint_company": (0, 0),
    "manufacturer": (0, 1.8),
    "elevator_spec": (1, 0),
    "elevator": (2, 0),
    "station": (3, 0),
    "line": (4, 0),
    "station_complex": (4, 1.8),
    "ridership_profile": (5, 1.8),  # 역사 옆(집계, 물리 설계에서 더함)
    "load_log": (6, 0),  # 관계 없는 관리용 테이블
    "population_senior": (6, 3.2),  # ver2, 관계 없는 독립 테이블
    # 아랫줄(y = 8): 승강기의 자식(비가동, 군집 결과)과 역의 자식(설치현황·환승·승하차·일별·폐쇄)
    "cluster_run": (0, 8),
    "cluster_result": (1, 8),
    "outage": (2, 8),
    "es_registry": (3, 8),
    "transfer": (4, 8),
    "ridership": (5, 8),
    "ridership_daily": (6, 8),
    "exit_closure": (7, 8),
    # 셋째 줄: 분석 회차의 자식
    "run_feature": (0, 11.2),
    "cluster_type": (1, 11.2),
}
COL_W, LINE_H, BOX_W = 4.5, 0.33, 4.0


def set_korean_font() -> None:
    for name in ("Malgun Gothic", "AppleGothic", "NanumGothic"):
        if any(f.name == name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = name
            break
    plt.rcParams["axes.unicode_minus"] = False


def read_schema():
    conn = pymysql.connect(**myloginpath.parse("endb"), database="information_schema", charset="utf8mb4")
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name, column_name, column_type, column_key, is_nullable FROM columns "
            "WHERE table_schema=%s ORDER BY table_name, ordinal_position",
            (DB,),
        )
        cols = cur.fetchall()
        cur.execute(
            "SELECT table_name, column_name, referenced_table_name FROM key_column_usage "
            "WHERE table_schema=%s AND referenced_table_name IS NOT NULL",
            (DB,),
        )
        fks = cur.fetchall()
    conn.close()
    tables: dict[str, list[tuple]] = {}
    for t, c, typ, key, nullable in cols:
        tables.setdefault(t, []).append((c, typ, key, nullable))
    return tables, fks


def anchor_points(child, parent):
    """자식·부모 상자 (x, 위쪽 y, 높이)에서 선의 시작·끝점. 위아래로 떨어져 있으면 위·아래 변 가운데, 아니면 옆 변."""
    cx, cy, ch = child
    px, py, ph = parent
    if cy < py - ph:  # 자식이 부모 아래
        return (cx + BOX_W / 2, cy), (px + BOX_W / 2, py - ph)
    if cy - ch > py:  # 자식이 부모 위
        return (cx + BOX_W / 2, cy - ch), (px + BOX_W / 2, py)
    if cx > px:  # 자식이 부모 오른쪽
        return (cx, cy - 0.5), (px + BOX_W, py - 0.5)
    return (cx + BOX_W, cy - 0.5), (px, py - 0.5)


def main() -> None:
    set_korean_font()
    tables, fks = read_schema()
    fk_cols = {(t, c) for t, c, _ in fks}
    unique_cols = {(t, c) for t, rows in tables.items() for c, _, key, _ in rows if key == "UNI"}

    fig, ax = plt.subplots(figsize=(32, 12.5))
    boxes = {}
    for t, (col, top) in LAYOUT.items():
        if t not in tables:
            continue
        rows = tables[t]
        h = (len(rows) + 1) * LINE_H + 0.2
        x, y_top = col * COL_W, -top
        ax.add_patch(FancyBboxPatch((x, y_top - h), BOX_W, h, boxstyle="round,pad=0.02", fc="white", ec="#334155", lw=1.4))
        ax.add_patch(FancyBboxPatch((x, y_top - LINE_H - 0.1), BOX_W, LINE_H + 0.1, boxstyle="round,pad=0.02",
                                    fc="#1e3a5f", ec="#1e3a5f"))
        ax.text(x + BOX_W / 2, y_top - LINE_H / 2 - 0.05, t.upper(), ha="center", va="center", color="white",
                fontsize=11, fontweight="bold")
        for i, (c, typ, key, nullable) in enumerate(rows):
            y = y_top - (i + 1.5) * LINE_H - 0.1
            tags = []
            if key == "PRI":
                tags.append("PK")
            if (t, c) in fk_cols:
                tags.append("FK")
            if key == "UNI":
                tags.append("UK")
            weight = "bold" if key == "PRI" else "normal"
            ax.text(x + 0.12, y, ("·".join(tags)).ljust(5), fontsize=8, color="#b45309", va="center", family="monospace")
            ax.text(x + 0.75, y, c, fontsize=9, va="center", fontweight=weight)
            ax.text(x + BOX_W - 0.1, y, typ.replace(" unsigned", "") + ("" if nullable == "NO" else " ?"),
                    fontsize=7.5, va="center", ha="right", color="#64748b")
        boxes[t] = (x, y_top, h)
    missing = {t for t in set(tables) - set(LAYOUT) if not t.startswith("v_")}  # 뷰는 그리지 않는다
    if missing:
        print("배치에 없는 테이블:", sorted(missing))

    # 외래키 선: 자식 상자 → 부모 상자. 부모 쪽 1, 자식 쪽은 외래키 열이 UNIQUE면 1(1:1), 아니면 N
    seen = set()
    for child, col, parent in fks:
        if (child, parent) in seen or child not in boxes or parent not in boxes:
            continue
        seen.add((child, parent))
        c_pt, p_pt = anchor_points(boxes[child], boxes[parent])
        ax.annotate("", xy=p_pt, xytext=c_pt, arrowprops={"arrowstyle": "-|>", "color": "#0f766e", "lw": 1.3,
                                                          "connectionstyle": "arc3,rad=0.08"})
        child_label = "1" if (child, col) in unique_cols else "N"
        # 표시는 선 끝에서 상대 쪽으로 조금 떨어진 상자 바깥에 둔다(상자 안 글자와 겹치지 않게)
        dx, dy = p_pt[0] - c_pt[0], p_pt[1] - c_pt[1]
        d = (dx * dx + dy * dy) ** 0.5 or 1.0
        ux, uy = dx / d * 0.35, dy / d * 0.35
        for (px_, py_), sgn, label in ((c_pt, 1, child_label), (p_pt, -1, "1")):
            ax.text(px_ + sgn * ux + 0.12, py_ + sgn * uy, label, fontsize=9, color="#0f766e", fontweight="bold",
                    ha="left", va="center")

    ax.set_xlim(-0.4, max(c for c, _ in LAYOUT.values()) * COL_W + BOX_W + 0.4)
    ax.set_ylim(min(y - h for _, y, h in boxes.values()) - 0.5, 0.6)
    ax.axis("off")
    ax.set_title(f"{DB} ERD, 테이블 {len(boxes)}개  (PK 기본키 · FK 외래키 · UK 유일키 · ? NULL 허용, "
                 "화살표는 자식→부모. 자식 쪽 1은 UNIQUE 외래키로 1:1, N은 1:N)", fontsize=13)
    fig.tight_layout()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=150, facecolor="white")
    print(OUT)


if __name__ == "__main__":
    main()
