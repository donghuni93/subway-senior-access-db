"""개념적 E-R 다이어그램을 강의 표기(첸 표기)로 그린다 (matplotlib).

강의 표기(04장 p.17-21 속성, p.34 참여, p.35 약한 개체, p.42-43 E-R 다이어그램):
사각형 = 개체, 이중 사각형 = 약한 개체, 마름모 = 관계, 이중 마름모 = 약한 개체와의 관계,
타원 = 속성, 밑줄 = 키 속성, 이중 타원 = 다중 값 속성, 점선 타원 = 유도 속성, 이중선 = 필수 참여, 단선 = 선택 참여.
약한 개체의 부분키는 점선 밑줄로 그렸다(부분키 밑줄 표기는 [강의 범위 밖: 모델 일반 지식]).

개념적 설계의 결과이므로 물리 설계에서 더한 RIDERSHIP_PROFILE(집계)과 관계가 없는 LOAD_LOG(관리용)는 그리지 않는다.
DB에서 읽지 않고 02_설계/02_ER다이어그램.md 1·3절의 개체·관계표를 옮겨 적었다. 그 표를 바꾸면 여기도 고친다.

출력: 02_설계/ER_개념_첸표기.png
사용: python 05_코드/draw_er_chen.py
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Ellipse, Polygon, Rectangle

PROJECT_DIR = Path(__file__).resolve().parents[1]
OUT = PROJECT_DIR / "02_설계" / "ER_개념_첸표기.png"

INK = "#1f2937"
BOX_W, BOX_H = 2.6, 1.0
DIA_W, DIA_H = 1.5, 0.85  # 마름모 반폭·반높이
ELL_W, ELL_H = 2.2, 0.75

# 개체: 이름 → (x, y, 약한 개체 여부)
ENTITIES = {
    "노선": (15.0, 16.0, False),
    "역사": (7.5, 9.0, False),
    "역": (15.0, 9.0, False),
    "승강기": (24.5, 9.0, False),
    "비가동이력": (24.5, 2.6, True),
    "승하차": (15.0, 2.6, True),
    "환승": (8.5, 2.6, True),
    "출입구폐쇄": (24.5, 15.2, False),
    "분석회차": (2.2, 15.2, False),
    "군집유형": (2.2, 5.2, True),
    "일별이용": (20.2, 3.6, True),  # ver2(12/2): 2026 역별 일별 전체 승하차(시간대 없음)
}
# 관계: 이름 → (x, y, 식별 관계 여부, [(개체, 카디널리티, 필수 참여 여부), ...])
RELATIONS = {
    "소속": (15.0, 12.6, False, [("노선", "1", False), ("역", "N", True)]),
    "포함": (11.3, 9.0, False, [("역사", "1", True), ("역", "N", True)]),
    "설치": (19.8, 9.0, False, [("역", "1", False), ("승강기", "N", True)]),
    "발생": (24.5, 5.8, True, [("승강기", "1", False), ("비가동이력", "N", True)]),
    "기록": (15.0, 5.8, True, [("역", "1", False), ("승하차", "N", True)]),
    "환승관계": (11.6, 5.6, True, [("역", "1", False), ("환승", "N", True)]),
    "폐쇄": (20.0, 12.6, False, [("역", "1", False), ("출입구폐쇄", "N", True)]),
    "유형 정의": (2.2, 10.2, True, [("분석회차", "1", False), ("군집유형", "N", True)]),
    "분류": (5.2, 7.2, False, [("군집유형", "M", True), ("역사", "N", False)]),
    "기록(일별)": (19.6, 6.4, True, [("역", "1", False), ("일별이용", "N", True)]),
}
# 속성: (소유자, 이름, x, y, 종류) 종류: key, partial, plain, multi, derived
ATTRS = [
    ("노선", "노선번호", 12.6, 17.3, "key"), ("노선", "노선명", 17.4, 17.3, "plain"),
    ("역사", "역사번호", 5.6, 11.2, "key"), ("역사", "역사명", 9.4, 11.4, "plain"),
    ("역", "역번호", 12.4, 10.9, "key"), ("역", "역명", 18.2, 10.2, "plain"),
    ("역", "외부코드", 12.4, 7.3, "plain"), ("역", "정거장 깊이", 17.0, 6.9, "plain"),
    ("승강기", "승강기번호", 27.6, 10.3, "key"), ("승강기", "종류(EV·ES)", 27.6, 9.0, "plain"),
    ("승강기", "승강기명", 27.6, 7.7, "plain"), ("승강기", "설치 위치", 22.2, 11.0, "plain"),
    ("비가동이력", "순번", 27.6, 3.9, "partial"), ("비가동이력", "상태", 27.6, 2.6, "plain"),
    ("비가동이력", "시작 시각", 27.6, 1.3, "plain"), ("비가동이력", "종료 시각", 24.5, 0.6, "plain"),
    ("비가동이력", "지속 시간", 21.4, 0.9, "derived"),
    ("승하차", "일자", 12.3, 0.3, "partial"), ("승하차", "시간대", 14.6, -0.1, "partial"),
    ("승하차", "노인 승하차", 17.2, 0.1, "plain"), ("승하차", "전체 승하차", 18.2, 1.6, "plain"),
    ("환승", "환승 노선", 5.6, 1.6, "partial"), ("환승", "환승 거리", 7.4, 0.3, "plain"),
    ("환승", "환승 시간", 10.0, 0.6, "plain"),
    ("출입구폐쇄", "폐쇄번호", 27.6, 16.5, "key"), ("출입구폐쇄", "장소", 27.6, 15.2, "plain"),
    ("출입구폐쇄", "기간", 27.6, 13.9, "plain"), ("출입구폐쇄", "대체 경로", 21.8, 16.6, "plain"),
    ("분석회차", "회차번호", 2.2, 17.4, "key"), ("분석회차", "실행 시각", 5.4, 17.0, "plain"),
    ("분석회차", "군집 수", 5.6, 15.6, "plain"), ("분석회차", "입력 지표", 5.4, 13.9, "multi"),
    ("군집유형", "군집번호", 0.9, 3.2, "partial"), ("군집유형", "군집 이름", 3.6, 3.2, "plain"),
    ("분류", "가중합 점수·순위", 6.6, 5.6, "plain"),
    ("일별이용", "날짜", 22.0, 2.1, "partial"), ("일별이용", "승차·하차", 17.5, 4.3, "plain"),
]


def set_korean_font() -> None:
    for name in ("Malgun Gothic", "AppleGothic", "NanumGothic"):
        if any(f.name == name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = name
            break


def center(name: str) -> tuple[float, float]:
    if name in ENTITIES:
        return ENTITIES[name][:2]
    return RELATIONS[name][:2]


def link(ax, a: tuple[float, float], b: tuple[float, float], double: bool = False) -> None:
    """두 도형 중심을 잇는다. 필수 참여는 평행한 두 선(이중선)."""
    (x1, y1), (x2, y2) = a, b
    if not double:
        ax.plot([x1, x2], [y1, y2], color=INK, lw=1.1, zorder=1)
        return
    d = math.hypot(x2 - x1, y2 - y1) or 1.0
    ox, oy = -(y2 - y1) / d * 0.07, (x2 - x1) / d * 0.07
    for s in (1, -1):
        ax.plot([x1 + s * ox, x2 + s * ox], [y1 + s * oy, y2 + s * oy], color=INK, lw=1.1, zorder=1)


def entity(ax, name: str, x: float, y: float, weak: bool) -> None:
    ax.add_patch(Rectangle((x - BOX_W / 2, y - BOX_H / 2), BOX_W, BOX_H, fc="white", ec=INK, lw=1.6, zorder=3))
    if weak:
        ax.add_patch(Rectangle((x - BOX_W / 2 + 0.12, y - BOX_H / 2 + 0.12), BOX_W - 0.24, BOX_H - 0.24,
                               fc="none", ec=INK, lw=1.0, zorder=4))
    ax.text(x, y, name, ha="center", va="center", fontsize=12, fontweight="bold", zorder=5)


def relation(ax, name: str, x: float, y: float, identifying: bool) -> None:
    pts = [(x - DIA_W, y), (x, y + DIA_H), (x + DIA_W, y), (x, y - DIA_H)]
    ax.add_patch(Polygon(pts, closed=True, fc="#f3f4f6", ec=INK, lw=1.4, zorder=3))
    if identifying:
        k = 0.78
        inner = [(x - DIA_W * k, y), (x, y + DIA_H * k), (x + DIA_W * k, y), (x, y - DIA_H * k)]
        ax.add_patch(Polygon(inner, closed=True, fc="none", ec=INK, lw=1.0, zorder=4))
    ax.text(x, y, name, ha="center", va="center", fontsize=10.5, zorder=5)


def attribute(ax, owner: str, label: str, x: float, y: float, kind: str) -> None:
    link(ax, center(owner), (x, y))
    w = max(ELL_W, 0.42 * len(label) + 0.6)
    style = "--" if kind == "derived" else "-"
    ax.add_patch(Ellipse((x, y), w, ELL_H, fc="white", ec=INK, lw=1.1, ls=style, zorder=3))
    if kind == "multi":
        ax.add_patch(Ellipse((x, y), w - 0.22, ELL_H - 0.18, fc="none", ec=INK, lw=0.9, zorder=4))
    ax.text(x, y, label, ha="center", va="center", fontsize=9.5, zorder=5)
    if kind in ("key", "partial"):
        half = 0.105 * len(label) + 0.05
        ax.plot([x - half, x + half], [y - 0.2, y - 0.2], color=INK, lw=1.0,
                ls="-" if kind == "key" else (0, (2, 1.5)), zorder=5)


def cardinality(ax, ent: str, rel: str, label: str) -> None:
    """카디널리티 표시를 개체와 관계를 잇는 선 위, 개체 가까이에 둔다."""
    (ex, ey), (rx, ry) = center(ent), center(rel)
    t = 0.62
    x, y = ex + (rx - ex) * t, ey + (ry - ey) * t
    d = math.hypot(rx - ex, ry - ey) or 1.0
    ax.text(x - (ry - ey) / d * 0.32, y + (rx - ex) / d * 0.32, label, ha="center", va="center",
            fontsize=11, color="#b45309", fontweight="bold", zorder=6)


def legend(ax) -> None:
    lines = ["표기(강의 04장 첸 표기)",
             "□ 개체   ▣ 이중 사각형 = 약한 개체",
             "◇ 관계   ◈ 이중 마름모 = 약한 개체와의 관계(식별)",
             "○ 속성, 밑줄 = 키, 점선 밑줄 = 부분키",
             "◎ 이중 타원 = 다중 값 속성(→ RUN_FEATURE)",
             "점선 타원 = 유도 속성(지속 시간 = 종료 - 시작)",
             "= 이중선 = 필수 참여, - 단선 = 선택 참여",
             "1 / N / M = 관계의 카디널리티"]
    ax.text(30.6, 6.6, "\n".join(lines), ha="left", va="top", fontsize=9.5, linespacing=1.7,
            bbox={"boxstyle": "round,pad=0.6", "fc": "white", "ec": "#9ca3af"})


def main() -> None:
    set_korean_font()
    fig, ax = plt.subplots(figsize=(22, 12.5))
    for rel, (_, _, _, ends) in RELATIONS.items():
        for ent, card, total in ends:
            link(ax, center(ent), center(rel), double=total)
            cardinality(ax, ent, rel, card)
    for owner, label, x, y, kind in ATTRS:
        attribute(ax, owner, label, x, y, kind)
    for name, (x, y, weak) in ENTITIES.items():
        entity(ax, name, x, y, weak)
    for name, (x, y, ident, _) in RELATIONS.items():
        relation(ax, name, x, y, ident)
    legend(ax)
    ax.set_title("subway_access_db 개념적 E-R 다이어그램(첸 표기). 물리 설계에서 더한 이용 프로필·적재 기록과 관계가 없는 서울 인구는 제외",
                 fontsize=13, pad=12)
    ax.set_xlim(-0.6, 37.5)
    ax.set_ylim(-0.9, 18.2)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(OUT, dpi=150)
    print(OUT)


if __name__ == "__main__":
    main()
