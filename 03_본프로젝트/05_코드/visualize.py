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
import pandas as pd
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
    extra = db.unit_features()[["elevator_no", "age_years_cont", "impact_sum"]]
    df = df.merge(extra, on="elevator_no", how="left")
    metrics = [
        ("age_years_cont", "연속 연식(년)"),
        ("n_outage", "고장 횟수(건/대)"),
        ("impact_sum", "평균 피해(명/대)"),
        ("inspect_issue", "검사 지적 비율(%, 참고)"),
    ]
    g = df.astype({m: float for m, _ in metrics}).assign(inspect_issue=lambda d: d.inspect_issue * 100).groupby(
        ["cluster_no", "cluster_nm"])[[m for m, _ in metrics]].mean().reset_index()
    n = df.groupby("cluster_no").size()
    fig, axes = plt.subplots(1, len(metrics), figsize=(14, 3.8))
    for ax, (m, label) in zip(axes, metrics):
        colors = [SERIES[int(c) - 1] for c in g.cluster_no]
        ax.bar([f"위험군 {c}" for c in g.cluster_no], g[m], color=colors, width=0.6)
        for x, v in enumerate(g[m]):
            ax.text(x, v, f"{v:,.0f}" if v >= 100 else f"{v:.1f}", ha="center", va="bottom", fontsize=8.5, color=INK2)
        ax.set_title(label, fontsize=10.5)
        ax.grid(axis="x", visible=False)
    fig.suptitle("위험군별 평균 지표   " + "   ".join(
        f"위험군 {r.cluster_no}: {r.cluster_nm} ({n[r.cluster_no]}대)" for r in g.itertuples()),
        x=0.01, ha="left", fontsize=10.5, color=INK)
    fig.tight_layout()
    save(fig, "q3_cluster_profile.png")


def _plot_scatter(df: pd.DataFrame, used: list[str], title_prefix: str, out_name: str) -> None:
    """연속형 3개 지표(연속 연식, log 고장, log 피해) 기준 PCA 2D + 3D 산점도."""
    import analysis
    from matplotlib.lines import Line2D
    from sklearn.decomposition import PCA
    from sklearn.preprocessing import StandardScaler

    x = StandardScaler().fit_transform(df[used])
    pca = PCA(n_components=2).fit(x)
    z = pca.transform(x)
    rng = np.random.default_rng(42)
    z_plot = z + rng.normal(0, 0.02, z.shape)
    cl = sorted(df.cluster_no.unique())
    names = df.drop_duplicates("cluster_no").set_index("cluster_no").cluster_nm

    fig = plt.figure(figsize=(16, 6.8))
    ax = fig.add_subplot(1, 2, 1)
    ax3 = fig.add_subplot(1, 2, 2, projection="3d")
    for no in cl:
        m = (df.cluster_no == no).to_numpy()
        ax.scatter(z_plot[m, 0], z_plot[m, 1], s=14, color=SERIES[int(no) - 1], alpha=0.55, edgecolors="none")
        c = pca.transform(x[m].mean(axis=0, keepdims=True))[0]
        ax.scatter(c[0], c[1], s=260, marker="*", color=SERIES[int(no) - 1], edgecolor=INK, linewidth=1.2, zorder=5)
        ax.annotate(str(no), (c[0], c[1]), xytext=(9, 9), textcoords="offset points", fontsize=11,
                    fontweight="bold", color=INK)
    ev = pca.explained_variance_ratio_
    ax.set_xlabel(f"PC1 ({ev[0]:.0%} 설명)")
    ax.set_ylabel(f"PC2 ({ev[1]:.0%} 설명)")
    ax.set_title(f"입력 지표 {len(used)}개 전체를 PCA로 투영 (두 축 합계 {ev.sum():.0%} 설명)", fontsize=11)

    vx = df.age_years_cont.astype(float)
    vy = df.log_outage.astype(float) + rng.uniform(-0.03, 0.03, len(df))
    vz = df.log_impact.astype(float)
    for no in cl:
        m = (df.cluster_no == no).to_numpy()
        ax3.scatter(vx[m], vy[m], vz[m], s=8, color=SERIES[int(no) - 1], alpha=0.5, depthshade=False)
    ax3.set_xlabel("연속 연식(년)")
    ax3.set_ylabel("고장 횟수 log(1 + 건)")
    ax3.set_zlabel("피해 규모 log(1 + 명)")
    ax3.set_title("입력 지표 세 개를 축으로 한 3차원 산점도", fontsize=11)
    ax3.view_init(elev=18, azim=-62)

    handles = [Line2D([], [], marker="o", ls="", color=SERIES[int(no) - 1],
                      label=f"위험군 {no}: {names[no]} ({int((df.cluster_no == no).sum())}대)") for no in cl]
    handles.append(Line2D([], [], marker="*", ls="", ms=12, color=MUTED, markeredgecolor=INK, label="군집 중심(왼쪽 그림)"))
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9)
    fig.suptitle(f"{title_prefix} (K-means, k={len(cl)}, 기기 {len(df)}대, 입력 지표: "
                 + ", ".join(analysis.FEATURES[c] for c in used) + ")", x=0.01, ha="left", fontsize=12.5,
                 fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0.09, 1, 0.95))
    save(fig, out_name)


def q3_scatter() -> None:
    """회차 A(전체 기기) 및 회차 B(고장 1회 이상 기기 전용) 산점도를 각각 저장한다."""
    import analysis

    feats = analysis.prepare(db.unit_features())
    used = analysis.usable_features(feats, analysis.collected_hours(db.collect_period()))

    # 회차 A (최신 회차 = 전체 기기)
    labels = db.cluster_latest()[["elevator_no", "cluster_no", "cluster_nm"]]
    df_all = feats.merge(labels, on="elevator_no", how="inner").reset_index(drop=True)
    if df_all.empty:
        print("군집 결과 없음: 05_코드/analysis.py를 먼저 실행")
        return
    _plot_scatter(df_all, used, "기기 위험군 산점도 (전체 기기)", "q3_cluster_scatter.png")

    # 회차 B (고장 1회 이상 기기 전용, cluster_summary_broken.csv의 run_id 참조)
    broken_csv = analysis.csv_path("cluster_summary_broken.csv")
    if broken_csv.exists():
        b_run_id = int(pd.read_csv(broken_csv)["run_id"].iloc[0])
        b_labels = db.query(
            "SELECT r.elevator_no, r.cluster_no, t.cluster_nm FROM cluster_result r "
            "JOIN cluster_type t USING (run_id, cluster_no) WHERE r.run_id = %s",
            (b_run_id,),
        )
        df_b = feats.merge(b_labels, on="elevator_no", how="inner").reset_index(drop=True)
        if not df_b.empty:
            _plot_scatter(df_b, used, "고장 경험 기기 전용 위험군 산점도 (고장 >= 1회)", "q3_cluster_scatter_broken.png")

    # 회차 EV / ES 분리 비교 산점도 (왼쪽 EV 단독, 오른쪽 ES 단독)
    ev_csv = analysis.csv_path("cluster_summary_ev.csv")
    es_csv = analysis.csv_path("cluster_summary_es.csv")
    if ev_csv.exists() and es_csv.exists():
        from sklearn.decomposition import PCA
        from sklearn.preprocessing import StandardScaler

        fig, axes = plt.subplots(1, 2, figsize=(16, 6.6))
        rng = np.random.default_rng(42)
        specs = [
            (axes[0], ev_csv, "엘리베이터(EV) 단독 · 고령 피해 기준"),
            (axes[1], es_csv, "에스컬레이터(ES) 단독 · 전체 피해 기준"),
        ]
        for ax, csv_f, sub_title in specs:
            rid = int(pd.read_csv(csv_f)["run_id"].iloc[0])
            lab = db.query(
                "SELECT r.elevator_no, r.cluster_no, t.cluster_nm FROM cluster_result r "
                "JOIN cluster_type t USING (run_id, cluster_no) WHERE r.run_id = %s",
                (rid,),
            )
            sub = feats.merge(lab, on="elevator_no", how="inner").reset_index(drop=True)
            x = StandardScaler().fit_transform(sub[used])
            pca = PCA(n_components=2).fit(x)
            z = pca.transform(x) + rng.normal(0, 0.02, (len(sub), 2))
            names = sub.drop_duplicates("cluster_no").set_index("cluster_no").cluster_nm
            for no in sorted(sub.cluster_no.unique()):
                m = (sub.cluster_no == no).to_numpy()
                ax.scatter(z[m, 0], z[m, 1], s=16, color=SERIES[int(no) - 1], alpha=0.6, edgecolors="none",
                           label=f"위험군 {no}: {names[no]} ({int(m.sum())}대)")
                c = pca.transform(x[m].mean(axis=0, keepdims=True))[0]
                ax.scatter(c[0], c[1], s=240, marker="*", color=SERIES[int(no) - 1], edgecolor=INK, linewidth=1.2, zorder=5)
                ax.annotate(str(no), (c[0], c[1]), xytext=(8, 8), textcoords="offset points", fontsize=10.5,
                            fontweight="bold", color=INK)
            ev_r = pca.explained_variance_ratio_
            ax.set_xlabel(f"PC1 ({ev_r[0]:.0%} 설명)")
            ax.set_ylabel(f"PC2 ({ev_r[1]:.0%} 설명)")
            ax.set_title(f"{sub_title} (n={len(sub)}, k={sub.cluster_no.nunique()})", fontsize=11.5)
            ax.legend(frameon=False, loc="best", fontsize=8.5)
        fig.suptitle("기종별 분리 군집 비교: EV(고령 피해) vs ES(전체 피해)", x=0.01, ha="left", fontsize=13,
                     fontweight="bold", color=INK)
        fig.tight_layout(rect=(0, 0, 1, 0.95))
        save(fig, "q3_cluster_scatter_ev_es.png")

    # 고장 1회 이상 기기 전용 EV / ES 분리 비교 산점도 (3주 미관측 0회 제외)
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA
    from sklearn.metrics import silhouette_score
    from sklearn.preprocessing import StandardScaler

    fig, axes = plt.subplots(1, 2, figsize=(16, 6.6))
    rng = np.random.default_rng(42)
    broken_specs = [
        (axes[0], "EV", "고장 EV 전용(고장 >= 1회) · 고령 피해 기준"),
        (axes[1], "ES", "고장 ES 전용(고장 >= 1회) · 전체 피해 기준"),
    ]
    for ax, kd, sub_title in broken_specs:
        sub = feats[(feats["kind"] == kd) & (feats["n_outage"] >= 1)].copy().reset_index(drop=True)
        x = StandardScaler().fit_transform(sub[used])
        best_k = max(range(3, 7), key=lambda k: silhouette_score(
            x, KMeans(n_clusters=k, n_init=20, random_state=analysis.SEED).fit_predict(x)))
        km = KMeans(n_clusters=best_k, n_init=20, random_state=analysis.SEED).fit(x)
        sil = silhouette_score(x, km.labels_)
        order = pd.Series(km.cluster_centers_.sum(axis=1)).sort_values(ascending=False).index
        remap = {old: new for new, old in enumerate(order, start=1)}
        sub["cluster_no"] = [remap[c] for c in km.labels_]
        centers = pd.DataFrame(km.cluster_centers_, columns=used).rename(index=remap).sort_index()
        names = analysis.name_clusters(centers, outage_means=sub.groupby("cluster_no")["n_outage"].mean())
        pca = PCA(n_components=2).fit(x)
        z = pca.transform(x) + rng.normal(0, 0.02, (len(sub), 2))
        for no in sorted(sub.cluster_no.unique()):
            m = (sub.cluster_no == no).to_numpy()
            g = sub[m]
            lbl = (f"위험군 {no}: {names[no]} ({int(m.sum())}대 · "
                   f"연식 {g.age_years_cont.mean():.1f}년 · {g.n_outage.mean():.1f}회 · 피해 {g.impact_sum.mean():,.0f})")
            ax.scatter(z[m, 0], z[m, 1], s=18, color=SERIES[int(no) - 1], alpha=0.65, edgecolors="none", label=lbl)
            c = pca.transform(x[m].mean(axis=0, keepdims=True))[0]
            ax.scatter(c[0], c[1], s=240, marker="*", color=SERIES[int(no) - 1], edgecolor=INK, linewidth=1.2, zorder=5)
            ax.annotate(str(no), (c[0], c[1]), xytext=(8, 8), textcoords="offset points", fontsize=10.5,
                        fontweight="bold", color=INK)
        ev_r = pca.explained_variance_ratio_
        ax.set_xlabel(f"PC1 ({ev_r[0]:.0%} 설명)")
        ax.set_ylabel(f"PC2 ({ev_r[1]:.0%} 설명)")
        ax.set_title(f"{sub_title} (n={len(sub)}, k={best_k}, sil={sil:.3f})", fontsize=11)
        ax.legend(frameon=False, loc="best", fontsize=8)
    fig.suptitle("고장 경험 기기(>=1회) 기종별 분리 군집 비교: EV(고령 피해) vs ES(전체 피해)",
                 x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    save(fig, "q3_cluster_scatter_ev_es_broken.png")


def main() -> None:
    setup()
    q1_hourly()
    q1_top()
    q2_outage()
    q3_map()
    q3_profile()
    q3_scatter()


if __name__ == "__main__":
    main()
