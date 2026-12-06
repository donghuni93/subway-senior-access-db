"""질의·분석 결과 시각화 → 04_결과/그림/*.png (보고서·발표용 정적 그림)

q1_hourly_senior_pct.png  시간대별 노인 비중(평일·주말)
q1_top_complexes.png      평일 노인 이용 상위 15개 역사
q2_outage_top.png         역사별 승강기 비가동 누적 시간 상위 15 (수집 기간)
q3_cluster_map.png        기기 위험군 지도(역별 집계, 크기 = 기기 수, 색 = 우세 위험군)
q3_cluster_profile.png    위험군별 평균 지표(작은 그림 여러 개)

사용: python 05_코드/visualize.py
"""

from __future__ import annotations

from pathlib import Path

import db
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from palette import SERIES  # 대시보드(theme.py)와 같은 범주 팔레트

OUT = Path(__file__).resolve().parents[1] / "04_결과" / "그림"

# 색: 기준 팔레트(dataviz reference palette, light mode)
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"


def setup() -> None:
    for name in ("Malgun Gothic", "AppleGothic", "NanumGothic"):
        if any(f.name == name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = name
            break
    plt.rcParams.update({
        "axes.unicode_minus": False,
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "axes.edgecolor": AXIS,
        "axes.labelcolor": INK2,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.titlecolor": INK,
        "axes.titlelocation": "left",
        "axes.axisbelow": True,  # 격자선은 막대 뒤로
    })


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(OUT / name)


def q1_hourly() -> None:
    df = db.hourly_total()
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for i, day in enumerate(["평일", "주말"]):
        g = df[df.day_type == day].sort_values("hour_slot")
        x, y = g.hour_slot.astype(int), g.senior_pct.astype(float)
        ax.plot(x, y, color=SERIES[i], lw=2, marker="o", ms=4, label=day)
        # 이른 새벽은 이용객이 적어 비중이 부풀려지므로 낮 시간대(9~18시) 최고점을 표시
        day_g = g[g.hour_slot.between(9, 18)]
        peak = day_g.loc[day_g.senior_pct.astype(float).idxmax()]
        ax.annotate(f"{day} 낮 최고 {float(peak.senior_pct):.1f}% ({db.slot_label(int(peak.hour_slot))})",
                    (int(peak.hour_slot), float(peak.senior_pct)), xytext=(8, 8 if i == 0 else -26),
                    textcoords="offset points", fontsize=9, color=INK2)
    ax.set_xticks(range(5, 25))
    ax.set_xticklabels([db.slot_label(s).replace("시", "") if s not in (5, 24) else ("~6" if s == 5 else "24~")
                        for s in range(5, 25)], fontsize=8)
    ax.set_ylabel("노인 비중(%)")
    ax.set_xlabel("시간대")
    ax.set_ylim(0, None)
    ax.legend(frameon=False, loc="upper right")
    ax.set_title("시간대별 노인 이용 비중 (2025년, 1~8호선 전체, 승차+하차)")
    save(fig, "q1_hourly_senior_pct.png")


def q1_top() -> None:
    df = db.query(
        "SELECT c.complex_nm, d.senior_weekday, d.senior_pct FROM v_complex_demand d "
        "JOIN station_complex c USING (complex_id) WHERE d.min_days >= 100 ORDER BY d.senior_weekday DESC LIMIT 15"
    ).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 5.6))
    vals = df.senior_weekday.astype(float)
    ax.barh(df.complex_nm, vals, color=SERIES[0], height=0.62)
    for y, (v, p) in enumerate(zip(vals, df.senior_pct.astype(float))):
        ax.text(v, y, f" {v:,.0f}명 (비중 {p:.0f}%)", va="center", fontsize=8.5, color=INK2)
    ax.set_xlim(0, vals.max() * 1.32)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("평일 하루 평균 노인 승차+하차(명)")
    ax.set_title("평일 노인 이용이 많은 역사 상위 15")
    save(fig, "q1_top_complexes.png")


def q2_outage() -> None:
    df = db.complex_outage(15).iloc[::-1]
    period = db.collect_period()
    fig, ax = plt.subplots(figsize=(8, 5.6))
    if df.empty:
        ax.text(0.5, 0.5, "수집 기간 중 비가동 기록 없음", ha="center", va="center", transform=ax.transAxes)
    else:
        vals = df.outage_hours.astype(float)
        ax.barh(df.complex_nm, vals, color=SERIES[1], height=0.62)
        for y, (v, n, t) in enumerate(zip(vals, df.n_outage, df.n_elevator)):
            ax.text(v, y, f" {v:,.1f}시간 · {n}건 / 승강기 {t}대", va="center", fontsize=8.5, color=INK2)
        ax.set_xlim(0, max(vals.max(), 0.1) * 1.45)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("비가동 누적 시간(시간, 매시 수집 기준 근사치)")
    ax.set_title(f"역사별 승강기 비가동 누적 시간 상위 15\n수집 {period['first_at']:%m/%d %H시} ~ {period['last_at']:%m/%d %H시}",
                 fontsize=12)
    save(fig, "q2_outage_top.png")


def q3_map() -> None:
    df = db.cluster_latest().dropna(subset=["lat", "lng"])
    if df.empty:
        print("군집 결과 없음: 05_코드/analysis.py를 먼저 실행")
        return
    # 역별로 기기 수를 세어, 크기 = 기기 수, 색 = 그 역에서 가장 많은 위험군(동수면 번호가 작은 군집)
    cnt = df.groupby(["station_no", "cluster_no"]).size().rename("n").reset_index()
    dom = cnt.sort_values(["station_no", "n", "cluster_no"], ascending=[True, False, True]).drop_duplicates("station_no")
    st = df.groupby("station_no").agg(lat=("lat", "first"), lng=("lng", "first"), n_unit=("elevator_no", "size"))
    st = st.join(dom.set_index("station_no").cluster_no)
    names = df.drop_duplicates("cluster_no").set_index("cluster_no").cluster_nm
    fig, ax = plt.subplots(figsize=(8.5, 7.5))
    for no, g in st.groupby("cluster_no"):
        size = 12 + 160 * np.sqrt(g.n_unit / st.n_unit.max())
        ax.scatter(g.lng.astype(float), g.lat.astype(float), s=size, color=SERIES[int(no) - 1], alpha=0.85,
                   edgecolor=SURFACE, linewidth=1.2, label=f"위험군 {no}: {names[no]} (역 {len(g)}곳)")
    ax.set_aspect(1 / np.cos(np.radians(37.55)))
    ax.set_xlabel("경도")
    ax.set_ylabel("위도")
    ax.legend(frameon=False, loc="lower left", fontsize=9)
    ax.set_title("기기 위험군 지도 (원 크기 = 역의 승강기·에스컬레이터 수, 색 = 역에서 가장 많은 위험군)")
    save(fig, "q3_cluster_map.png")


def q3_profile() -> None:
    df = db.cluster_latest()
    if df.empty:
        return
    metrics = [
        ("age_years", "연식(년)"),
        ("inspect_issue", "검사 지적 비율(%)"),
        ("n_outage", "고장 횟수(건/대)"),
        ("n_outage_days", "고장 일수(일/대)"),
    ]
    g = df.astype({m: float for m, _ in metrics}).assign(inspect_issue=lambda d: d.inspect_issue * 100).groupby(
        ["cluster_no", "cluster_nm"])[[m for m, _ in metrics]].mean().reset_index()
    n = df.groupby("cluster_no").size()
    fig, axes = plt.subplots(1, len(metrics), figsize=(13, 3.6))
    for ax, (m, label) in zip(axes, metrics):
        colors = [SERIES[int(c) - 1] for c in g.cluster_no]
        ax.bar([f"위험군 {c}" for c in g.cluster_no], g[m], color=colors, width=0.6)
        for x, v in enumerate(g[m]):
            ax.text(x, v, f"{v:,.0f}" if v >= 100 else f"{v:.1f}", ha="center", va="bottom", fontsize=8.5, color=INK2)
        ax.set_title(label, fontsize=10.5)
        ax.grid(axis="x", visible=False)
    fig.suptitle("위험군별 평균 지표   " + "   ".join(
        f"위험군 {r.cluster_no}: {r.cluster_nm} ({n[r.cluster_no]}대)" for r in g.itertuples()),
        x=0.01, ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    save(fig, "q3_cluster_profile.png")


def main() -> None:
    setup()
    q1_hourly()
    q1_top()
    q2_outage()
    q3_map()
    q3_profile()


if __name__ == "__main__":
    main()
