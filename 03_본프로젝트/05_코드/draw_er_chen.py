"""개념적 E-R 다이어그램을 강의 표기(첸 표기)로 그린다 (matplotlib).

강의 표기(04장 p.17-21 속성, p.34 참여, p.35 약한 개체, p.42-43 E-R 다이어그램):
사각형 = 개체, 이중 사각형 = 약한 개체, 마름모 = 관계, 이중 마름모 = 약한 개체와의 관계,
타원 = 속성, 밑줄 = 키 속성, 이중 타원 = 다중 값 속성, 점선 타원 = 유도 속성, 이중선 = 필수 참여, 단선 = 선택 참여.
약한 개체의 부분키는 점선 밑줄로 그렸다(부분키 밑줄 표기는 [강의 범위 밖: 모델 일반 지식]).

개념적 설계의 결과이므로 물리 설계에서 더한 RIDERSHIP_PROFILE(집계)과 관계가 없는 LOAD_LOG(관리용)는 그리지 않는다.
12/7 기기 단위: 승강기제원(승강기와 1:1, 양쪽 선택 참여), 유지관리업체·제조사(제원과 1:N), ES설치현황(역과 1:N)을 더하고
분류 관계의 상대를 역사에서 승강기로 바꿨다(가중합 점수·순위 속성 삭제).
12/7 검토 반영: ES설치현황 – 승강기제원 '같은 기기'(1:1, 양쪽 선택 참여, 외래키 없이 뷰에서 조인하므로 점선),
독립 개체 서울인구, 승하차의 복합 속성(노인·전체 승하차 → 승차·하차)을 더했다. 속성은 주요 속성만 그린다.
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
    "출입구폐쇄": (7.0, 14.6, False),  # 12/7: ES설치현황과 자리를 바꿈(ES설치현황이 승강기제원과도 이어져서)
    "일별이용": (20.2, 3.6, True),  # ver2(12/2): 2026 역별 일별 전체 승하차(시간대 없음)
    # 12/7 기기 단위: 분류 상대가 승강기가 되어 분석회차·군집유형을 승강기 오른쪽 아래로 옮겼다
    "분석회차": (38.8, 2.4, False),
    "군집유형": (31.4, 2.4, True),
    # 12/7 공단 기기 정보: 승강기제원(승강기와 1:1), 유지관리업체·제조사(3NF 분리), ES설치현황(역에 등록)
    "승강기제원": (35.6, 9.0, False),
    "유지관리업체": (35.6, 16.0, False),
    "제조사": (44.6, 9.0, False),
    "ES설치현황": (24.5, 15.2, False),
    # 다른 개체와 관계가 없는 독립 개체(서울 전체 월별 인구, 질문 1의 고령화 보정 입력)
    "서울인구": (2.4, 6.2, False),
}
# 관계: 이름 → (x, y, 식별 관계 여부, [(개체, 카디널리티, 필수 참여 여부), ...])
RELATIONS = {
    "소속": (15.0, 12.6, False, [("노선", "1", False), ("역", "N", True)]),
    "포함": (11.3, 9.0, False, [("역사", "1", True), ("역", "N", True)]),
    "설치": (19.8, 9.0, False, [("역", "1", False), ("승강기", "N", True)]),
    "발생": (24.5, 5.8, True, [("승강기", "1", False), ("비가동이력", "N", True)]),
    "기록": (15.0, 5.8, True, [("역", "1", False), ("승하차", "N", True)]),
    "환승관계": (11.6, 5.6, True, [("역", "1", False), ("환승", "N", True)]),
    "폐쇄": (11.0, 12.0, False, [("역", "1", False), ("출입구폐쇄", "N", True)]),
    "유형 정의": (35.0, 2.4, True, [("분석회차", "1", False), ("군집유형", "N", True)]),
    "분류": (28.8, 5.6, False, [("군집유형", "M", True), ("승강기", "N", False)]),
    "기록(일별)": (19.6, 6.4, True, [("역", "1", False), ("일별이용", "N", True)]),
    # 1:1, 양쪽 선택 참여(공단 목록에는 휠체어리프트 등 수집 대상이 아닌 기기가 있고, 승강기 일부는 공단 번호를 못 찾음)
    "대응": (30.6, 9.0, False, [("승강기", "1", False), ("승강기제원", "1", False)]),
    "유지관리": (35.6, 12.6, False, [("유지관리업체", "1", False), ("승강기제원", "N", True)]),
    "제조": (40.4, 9.0, False, [("제조사", "1", False), ("승강기제원", "N", True)]),
    "등록": (20.0, 12.6, False, [("역", "1", False), ("ES설치현황", "N", True)]),
    # 같은 실제 에스컬레이터(일련번호 = 공단 고유번호). 설치현황 14대가 공단 목록에 없어 외래키를 두지 않고
    # 뷰 v_unit_priority에서 serial_no = kesa_no로 조인한다. 그래서 점선으로 그린다
    "같은 기기": (31.0, 12.3, False, [("ES설치현황", "1", False), ("승강기제원", "1", False)]),
}
DASHED = {"같은 기기"}  # 외래키 없이 뷰 조인으로만 잇는 관계
# 속성: (소유자, 이름, x, y, 종류) 종류: key, partial, plain, multi, derived
ATTRS = [
    ("노선", "노선번호", 12.6, 17.3, "key"), ("노선", "노선명", 17.4, 17.3, "plain"),
    ("역사", "역사번호", 5.6, 11.2, "key"), ("역사", "역사명", 8.8, 11.2, "plain"),
    ("역", "역번호", 16.6, 11.95, "key"), ("역", "역명", 18.2, 10.2, "plain"),
    ("역", "외부코드", 12.4, 7.3, "plain"), ("역", "정거장 깊이", 17.0, 6.9, "plain"),
    ("승강기", "승강기번호", 25.6, 11.6, "key"), ("승강기", "종류(EV·ES)", 28.4, 10.9, "plain"),
    ("승강기", "승강기명", 29.4, 7.6, "plain"), ("승강기", "설치 위치", 22.2, 11.0, "plain"),
    ("비가동이력", "순번", 27.6, 3.9, "partial"), ("비가동이력", "상태", 27.6, 2.6, "plain"),
    ("비가동이력", "시작 시각", 27.6, 1.3, "plain"), ("비가동이력", "종료 시각", 24.5, 0.6, "plain"),
    ("비가동이력", "지속 시간", 21.4, 0.9, "derived"),
    ("승하차", "일자", 12.3, 0.3, "partial"), ("승하차", "시간대", 13.9, -0.6, "partial"),
    ("승하차", "노인 승하차", 16.6, 0.1, "plain"), ("승하차", "전체 승하차", 18.9, 1.5, "plain"),
    ("환승", "환승 노선", 5.6, 1.6, "partial"), ("환승", "환승 거리", 7.4, 0.3, "plain"),
    ("환승", "환승 시간", 10.0, 0.6, "plain"),
    ("출입구폐쇄", "폐쇄번호", 3.6, 15.8, "key"), ("출입구폐쇄", "장소", 3.6, 13.6, "plain"),
    ("출입구폐쇄", "기간", 6.6, 16.8, "plain"), ("출입구폐쇄", "대체 경로", 9.8, 16.4, "plain"),
    ("분석회차", "회차번호", 41.8, 3.8, "key"), ("분석회차", "실행 시각", 42.2, 2.4, "plain"),
    ("분석회차", "군집 수", 41.8, 1.0, "plain"), ("분석회차", "입력 지표", 38.8, 0.4, "multi"),
    ("군집유형", "군집번호", 30.2, 0.5, "partial"), ("군집유형", "군집 이름", 33.0, 0.5, "plain"),
    ("일별이용", "날짜", 22.0, 2.1, "partial"), ("일별이용", "승차·하차", 17.5, 4.3, "plain"),
    ("승강기제원", "공단번호", 32.6, 6.8, "key"), ("승강기제원", "기종", 34.6, 5.9, "plain"),
    ("승강기제원", "설치일", 37.0, 5.9, "plain"), ("승강기제원", "연식", 39.4, 6.6, "derived"),
    ("승강기제원", "최근 검사 판정", 35.8, 4.5, "plain"),
    ("유지관리업체", "업체코드", 32.4, 17.3, "key"), ("유지관리업체", "업체명", 38.8, 17.3, "plain"),
    ("제조사", "제조사코드", 44.6, 11.2, "key"), ("제조사", "제조사명", 44.6, 6.8, "plain"),
    ("ES설치현황", "일련번호", 21.4, 16.7, "key"), ("ES설치현황", "호기", 27.4, 16.7, "plain"),
    ("ES설치현황", "방향", 28.4, 15.3, "plain"), ("ES설치현황", "근접 출입구", 24.5, 17.0, "plain"),
    ("서울인구", "기준연월", 0.8, 7.8, "key"), ("서울인구", "총인구", 4.0, 7.9, "plain"),
    ("서울인구", "60대 인구", 1.4, 4.0, "plain"), ("서울인구", "70세 이상 인구", 4.2, 5.0, "plain"),
]
# 복합 속성의 단순 속성: (복합 속성 위치, 이름, x, y). 규칙 1(08장 p.37, p.39)로 단순 속성만 열이 된다
# (board_senior, alight_senior, board_all, alight_all)
SUB_ATTRS = [
    ((16.6, 0.1), "노인 승차", 15.2, -1.5), ((16.6, 0.1), "노인 하차", 18.0, -1.55),
    ((18.9, 1.5), "전체 승차", 19.4, -0.6), ((18.9, 1.5), "전체 하차", 21.6, -1.6),
]


def set_korean_font() -> None:
    for name in ("Malgun Gothic", "AppleGothic", "NanumGothic"):
        if any(f.name == name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = name
            break


def center(name) -> tuple[float, float]:
    if isinstance(name, tuple):  # 복합 속성 위치
        return name
    if name in ENTITIES:
        return ENTITIES[name][:2]
    return RELATIONS[name][:2]


def link(ax, a: tuple[float, float], b: tuple[float, float], double: bool = False, ls: str = "-") -> None:
    """두 도형 중심을 잇는다. 필수 참여는 평행한 두 선(이중선)."""
    (x1, y1), (x2, y2) = a, b
    if not double:
        ax.plot([x1, x2], [y1, y2], color=INK, lw=1.1, ls=ls, zorder=1)
        return
    d = math.hypot(x2 - x1, y2 - y1) or 1.0
    ox, oy = -(y2 - y1) / d * 0.07, (x2 - x1) / d * 0.07
    for s in (1, -1):
        ax.plot([x1 + s * ox, x2 + s * ox], [y1 + s * oy, y2 + s * oy], color=INK, lw=1.1, zorder=1)


def entity(ax, name: str, x: float, y: float, weak: bool) -> None:
    w = max(BOX_W, 0.5 * len(name) + 0.4)  # 이름이 긴 개체(유지관리업체 등)는 상자를 넓힌다
    ax.add_patch(Rectangle((x - w / 2, y - BOX_H / 2), w, BOX_H, fc="white", ec=INK, lw=1.6, zorder=3))
    if weak:
        ax.add_patch(Rectangle((x - w / 2 + 0.12, y - BOX_H / 2 + 0.12), w - 0.24, BOX_H - 0.24,
                               fc="none", ec=INK, lw=1.0, zorder=4))
    ax.text(x, y, name, ha="center", va="center", fontsize=12, fontweight="bold", zorder=5)


def relation(ax, name: str, x: float, y: float, identifying: bool) -> None:
    pts = [(x - DIA_W, y), (x, y + DIA_H), (x + DIA_W, y), (x, y - DIA_H)]
    dashed = name in DASHED
    ax.add_patch(Polygon(pts, closed=True, fc="#f3f4f6", ec=INK, lw=1.4, ls="--" if dashed else "-", zorder=3))
    if dashed:
        ax.text(x, y + DIA_H + 0.3, "외래키 없음, 뷰 조인", ha="center", va="center", fontsize=8.5,
                color="#6b7280", zorder=5)
    if identifying:
        k = 0.78
        inner = [(x - DIA_W * k, y), (x, y + DIA_H * k), (x + DIA_W * k, y), (x, y - DIA_H * k)]
        ax.add_patch(Polygon(inner, closed=True, fc="none", ec=INK, lw=1.0, zorder=4))
    ax.text(x, y, name, ha="center", va="center", fontsize=10.5, zorder=5)


def attribute(ax, owner, label: str, x: float, y: float, kind: str) -> None:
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
             "점선 타원 = 유도 속성(지속 시간, 연식)",
             "= 이중선 = 필수 참여, - 단선 = 선택 참여",
             "1 / N / M = 관계의 카디널리티",
             "타원에 달린 타원 = 복합 속성의 단순 속성",
             "점선 마름모·점선 = 외래키 없이 뷰 조인(같은 기기)",
             "주요 속성만 표시. 전체 속성은",
             "  02_ER다이어그램.md 개체–속성 표 참조"]
    ax.text(40.2, 18.0, "\n".join(lines), ha="left", va="top", fontsize=9.5, linespacing=1.7,
            bbox={"boxstyle": "round,pad=0.6", "fc": "white", "ec": "#9ca3af"})


def main() -> None:
    set_korean_font()
    fig, ax = plt.subplots(figsize=(28, 12.2))
    for rel, (_, _, _, ends) in RELATIONS.items():
        for ent, card, total in ends:
            link(ax, center(ent), center(rel), double=total, ls="--" if rel in DASHED else "-")
            cardinality(ax, ent, rel, card)
    for owner, label, x, y, kind in ATTRS:
        attribute(ax, owner, label, x, y, kind)
    for parent, label, x, y in SUB_ATTRS:
        attribute(ax, parent, label, x, y, "plain")
    for name, (x, y, weak) in ENTITIES.items():
        entity(ax, name, x, y, weak)
    for name, (x, y, ident, _) in RELATIONS.items():
        relation(ax, name, x, y, ident)
    legend(ax)
    ax.set_title("subway_access_db 개념적 E-R 다이어그램(첸 표기, 12/7 기기 단위). "
                 "물리 설계에서 더한 이용 프로필(집계)과 관리용 적재 기록은 제외, 속성은 주요 속성만",
                 fontsize=13, pad=12)
    ax.set_xlim(-0.6, 47.6)
    ax.set_ylim(-2.3, 18.4)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(OUT, dpi=150)
    print(OUT)


if __name__ == "__main__":
    main()
