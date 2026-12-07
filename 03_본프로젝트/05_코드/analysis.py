"""질문 3: 승강기·에스컬레이터(기기) 위험군 군집 분석 → CLUSTER_RUN, RUN_FEATURE, CLUSTER_TYPE, CLUSTER_RESULT 저장 (삽입 SQL).

입력: v_elevator_features (기기 단위 지표, 03_sql/04_views.sql). 연식·관리번호가 있는 기기만 들어 있다.
지표: 연속 연식(년, 일 단위 계산), 고장 횟수(수집 기간, log1p), 피해 규모(Q2 이용객 합계, log1p)
      검사 지적(0/1)은 이진 변수로 K-means 공간을 기계적으로 2분할하므로(실루엣 0.460) 입력에서 빼고 요약표 참고 열로만 둔다.
      고장 일수는 고장 횟수와 상관이 r = 0.99라 입력에서 뺀다.
회차: 3주 관측 기간상 고장 0회(미관측) 기기가 절반 이상이므로 두 회차를 순차 실행·저장한다.
      1) 회차 B(고장 경험 기기 전용, n_outage >= 1) → cluster_summary_broken.csv, cluster_diagnostics_broken.csv
      2) 회차 A(전체 기기, 무고장 군집은 '3주 미관측'으로 정직 명명) → 최신 회차(v_cluster_latest) 및 기본 CSV 4종
방법: 표준화 → K-means. k = 2~6을 모두 평가하고, k >= 3 중 실루엣 최대를 고른다(동률에 가까우면 작은 k 우선).
타당성 점검: 시드 반복·부분표본(80%) 재군집의 ARI, 계층 군집(Ward)과의 ARI·실루엣, 입력 지표 상관(|r| > 0.8 표시)
우선순위: 이 분석은 위험군을 설명하는 부록 용도이며, 정비 우선순위는 SQL 뷰 v_unit_priority의 규칙 등급이 정한다.

사용: python 05_코드/analysis.py
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import db
import numpy as np
import pandas as pd
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.metrics import adjusted_rand_score, calinski_harabasz_score, davies_bouldin_score, silhouette_score
from sklearn.preprocessing import StandardScaler

OUT = Path(__file__).resolve().parents[1] / "04_결과"


def csv_path(name: str) -> Path:
    """결과 CSV 위치: 04_결과/csv/군집/."""
    return OUT / "csv" / "군집" / name


K_RANGE = range(2, 7)  # 평가하는 k
K_MIN_CHOICE = 3  # 고르는 k의 하한. k = 2는 '위험/무난' 이분 수준이라 위험군 분석에는 거칠다(평가·기록만 한다)
SEED = 42
STABILITY_SEEDS = range(10)  # 시드 안정성: 같은 설정으로 시드만 바꿔 다시 군집
N_SUBSAMPLE = 30  # 부분표본 안정성: 반복 횟수
SUBSAMPLE_FRAC = 0.8  # 부분표본 비율(비복원 추출)
HIGH_CORR = 0.8  # 입력 지표 간 |r|이 이보다 크면 중복 지표로 표시
WEAK_SILHOUETTE = 0.5  # 실루엣이 이보다 낮으면 '약한 구조'로 기록(Kaufman & Rousseeuw: 0.26~0.50 약함)

FEATURES = {
    "age_years_cont": "연속 연식",
    "log_outage": "고장 횟수",
    "log_impact": "피해 규모",
}
OUTAGE_FEATURES = ("log_outage", "log_impact")  # 수집 기간이 짧으면 쓰지 않는 지표


def prepare(f: pd.DataFrame) -> pd.DataFrame:
    """연식이 없는 기기를 빼고 지표를 실수로 바꾸며, 고장·피해 지표는 log(1+x)로 치우침을 줄인다."""
    f = f.dropna(subset=["age_years"]).copy()
    if "age_years_cont" not in f.columns:
        f["age_years_cont"] = f["age_years"]
    if "impact_sum" not in f.columns:
        f["impact_sum"] = 0.0
    num = ["age_years", "age_years_cont", "inspect_issue", "n_outage", "n_outage_days", "impact_sum"]
    f[num] = f[num].fillna(0).astype(float)
    f["log_outage"] = np.log1p(f.n_outage)
    f["log_impact"] = np.log1p(f.impact_sum)
    return f.reset_index(drop=True)


MIN_COLLECT_HOURS = 72  # 승강기 수집이 3일 미만이면 고장 지표는 '지금 고장 중인지'만 반영하므로 쓰지 않는다


def collected_hours(period: dict) -> float:
    if not period.get("first_at") or not period.get("last_at"):
        return 0.0
    return (period["last_at"] - period["first_at"]).total_seconds() / 3600


def usable_features(f: pd.DataFrame, hours: float) -> list[str]:
    """분산이 0인 지표와, 수집 기간이 짧을 때의 고장 지표는 군집 입력에서 뺀다."""
    cols = [c for c in FEATURES if f[c].std() > 1e-9]
    if hours < MIN_COLLECT_HOURS:
        cols = [c for c in cols if c not in OUTAGE_FEATURES]
    return cols


def excluded_features(f: pd.DataFrame, hours: float) -> dict[str, str]:
    """usable_features가 뺀 지표와 그 이유. 72시간 규칙과 분산 0 중 실제로 해당하는 이유를 모두 적는다."""
    out = {}
    for c in FEATURES:
        why = []
        if not f[c].std() > 1e-9:
            why.append("기기 간 값 차이 없음(분산 0)")
        if c in OUTAGE_FEATURES and hours < MIN_COLLECT_HOURS:
            why.append(f"수집 {hours:.1f}h < {MIN_COLLECT_HOURS}h")
        if why:
            out[c] = " · ".join(why)
    return out


# ───────────────────────── 군집 타당성
# ───────────────────────── 군집 타당성
def kmeans_labels(x: np.ndarray, k: int, seed: int = SEED, n_init: int = 20) -> np.ndarray:
    return KMeans(n_clusters=k, n_init=n_init, random_state=seed).fit_predict(x)


def seed_stability(x: np.ndarray, labels: np.ndarray, k: int, seeds=STABILITY_SEEDS) -> np.ndarray:
    """시드만 바꿔 다시 군집했을 때 기준 해와의 ARI(1이면 같은 분할)."""
    return np.array([adjusted_rand_score(labels, kmeans_labels(x, k, seed=s)) for s in seeds])


def subsample_stability(x: np.ndarray, labels: np.ndarray, k: int, n_rep: int = N_SUBSAMPLE,
                        frac: float = SUBSAMPLE_FRAC, seed: int = SEED) -> np.ndarray:
    """기기의 frac만 뽑아(비복원) 다시 군집했을 때, 뽑힌 기기에서 기준 해와의 ARI."""
    rng = np.random.default_rng(seed)
    m = round(frac * len(x))
    out = []
    for i in range(n_rep):
        idx = rng.choice(len(x), m, replace=False)
        out.append(adjusted_rand_score(labels[idx], kmeans_labels(x[idx], k, seed=seed + i, n_init=10)))
    return np.array(out)


def ward_comparison(x: np.ndarray, labels: np.ndarray, k: int) -> dict:
    """같은 k의 계층 군집(Ward)과 비교: K-means 해와의 ARI, Ward 해의 실루엣."""
    ward = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(x)
    return {"ward_ari": adjusted_rand_score(labels, ward), "ward_silhouette": silhouette_score(x, ward)}


def diagnose(x: np.ndarray, k_range=K_RANGE) -> pd.DataFrame:
    """k마다 K-means(n_init=20, SEED)를 적합하고 실루엣·CH·DB 지수, 안정성, Ward 비교를 한 행으로 모은다."""
    rows = []
    for k in k_range:
        labels = kmeans_labels(x, k)
        seeds = seed_stability(x, labels, k)
        subs = subsample_stability(x, labels, k)
        rows.append({
            "k": k,
            "silhouette": silhouette_score(x, labels),
            "calinski_harabasz": calinski_harabasz_score(x, labels),
            "davies_bouldin": davies_bouldin_score(x, labels),
            "min_cluster_size": int(np.bincount(labels).min()),
            "seed_ari_mean": seeds.mean(),
            "seed_ari_min": seeds.min(),
            "subsample_ari_mean": subs.mean(),
            "subsample_ari_min": subs.min(),
            **ward_comparison(x, labels, k),
        })
    return pd.DataFrame(rows)


def choose_k(table: pd.DataFrame, k_min: int = K_MIN_CHOICE) -> int:
    """선정 규칙: k >= k_min 중 실루엣 최대. (k < k_min은 기록만 한다)"""
    eligible = table[table.k >= k_min]
    return int(eligible.loc[eligible.silhouette.idxmax(), "k"])


def feature_corr(f: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    return f[cols].astype(float).corr()


def high_corr_pairs(corr: pd.DataFrame, threshold: float = HIGH_CORR) -> list[tuple[str, str, float]]:
    cols = list(corr.columns)
    return [(a, b, float(corr.loc[a, b])) for i, a in enumerate(cols) for b in cols[i + 1:]
            if abs(corr.loc[a, b]) > threshold]



def name_clusters(centers_z: pd.DataFrame, outage_means: pd.Series | None = None) -> dict[int, str]:
    """군집 중심(표준화 값)에서 두드러진 지표 두 개로 이름을 만든다.
    전체 기기 회차에서 평균 고장이 0.5회 미만인 군집은 '고장 적음' 대신 '3주 미관측'으로 정직하게 표기한다."""
    words = {
        "age_years_cont": ("노후", "신형"),
        "age_years": ("노후", "신형"),
        "inspect_issue": ("검사 지적 많음", "검사 지적 적음"),
        "log_outage": ("고장 잦음", "고장 적음"),
        "log_impact": ("고피해", "저피해"),
    }
    names = {}
    for c, row in centers_z.iterrows():
        top = row.abs().sort_values(ascending=False)
        parts = []
        for feat in top.index[:2]:
            if abs(row[feat]) < 0.4:
                continue
            hi, lo = words[feat]
            if feat == "log_outage" and row[feat] <= 0 and outage_means is not None and float(outage_means.get(c, 1.0)) < 0.5:
                parts.append("3주 미관측")
            else:
                parts.append(hi if row[feat] > 0 else lo)
        if outage_means is not None and float(outage_means.get(c, 1.0)) < 0.5 and "3주 미관측" not in parts:
            parts = [p for p in parts if p != "저피해"]
            parts.append("3주 미관측")
        names[c] = "·".join(parts) if parts else "평균형"
    # 같은 이름이 생기면 번호를 붙여 구분
    seen: dict[str, int] = {}
    for c in sorted(names):
        n = names[c]
        seen[n] = seen.get(n, 0) + 1
        if seen[n] > 1:
            names[c] = f"{n} {seen[n]}"
    return names


# ───────────────────────── 저장·실행 (DB 접근은 여기서만)
OUTPUT_FILES = (
    "cluster_k_selection.csv",
    "cluster_diagnostics.csv",
    "cluster_feature_corr.csv",
    "cluster_summary.csv",
    "cluster_diagnostics_broken.csv",
    "cluster_summary_broken.csv",
    "cluster_diagnostics_ev.csv",
    "cluster_summary_ev.csv",
    "cluster_diagnostics_es.csv",
    "cluster_summary_es.csv",
)


def check_writable(names=OUTPUT_FILES) -> None:
    """DB 저장 전에 결과 CSV를 쓸 수 있는지 확인한다. 엑셀 등으로 열려 잠긴 파일이 있으면 DB를 바꾸기 전에 멈춰,
    DB에는 새 회차가 있는데 CSV는 옛 회차로 남는 어긋남을 막는다."""
    for d in {csv_path(n).parent for n in names}:
        d.mkdir(parents=True, exist_ok=True)
    locked = []
    for n in names:
        try:
            with open(csv_path(n), "a"):
                pass
        except PermissionError:
            locked.append(n)
    if locked:
        raise SystemExit(f"결과 파일이 다른 프로그램에서 열려 있어 쓸 수 없습니다: {', '.join(locked)}. "
                         "닫은 뒤 다시 실행하세요(DB는 바꾸지 않았습니다).")


def save(f: pd.DataFrame, k: int, sil: float, used: list[str], data_until) -> int:
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO cluster_run (run_at, k, silhouette, data_until) VALUES (%s, %s, %s, %s)",
                (datetime.now().replace(microsecond=0), k, round(sil, 4), data_until),
            )
            run_id = cur.lastrowid
            cur.executemany(
                "INSERT INTO run_feature (run_id, feature_nm) VALUES (%s, %s)",
                [(run_id, FEATURES[c]) for c in used],
            )
            types = f[["cluster_no", "cluster_nm"]].drop_duplicates().sort_values("cluster_no")
            cur.executemany(
                "INSERT INTO cluster_type (run_id, cluster_no, cluster_nm) VALUES (%s, %s, %s)",
                [(run_id, int(r.cluster_no), r.cluster_nm) for r in types.itertuples()],
            )
            cur.executemany(
                "INSERT INTO cluster_result (run_id, elevator_no, cluster_no) VALUES (%s, %s, %s)",
                [(run_id, int(r.elevator_no), int(r.cluster_no)) for r in f.itertuples()],
            )
        conn.commit()
        return run_id
    finally:
        conn.close()


def _fit_and_save(f: pd.DataFrame, period: dict, hours: float, tag: str, suffix: str = "") -> dict:
    """단일 군집 회차 적합·저장·CSV 출력."""
    f = f.copy().reset_index(drop=True)
    used = usable_features(f, hours)
    dropped = excluded_features(f, hours)
    x = StandardScaler().fit_transform(f[used])
    diag = diagnose(x)
    k = choose_k(diag)
    km = KMeans(n_clusters=k, n_init=20, random_state=SEED).fit(x)
    labels = km.labels_

    # 군집 번호를 중심의 표준화 값 합이 큰(위험 지표가 두루 높은) 순으로 1부터 다시 매긴다(실행마다 번호가 뒤섞이지 않게)
    order = pd.Series(km.cluster_centers_.sum(axis=1)).sort_values(ascending=False).index
    remap = {old: new for new, old in enumerate(order, start=1)}
    f["cluster_no"] = [remap[c] for c in labels]
    centers = pd.DataFrame(km.cluster_centers_, columns=used).rename(index=remap).sort_index()
    outage_means = f.groupby("cluster_no")["n_outage"].mean()
    names = name_clusters(centers, outage_means=outage_means)
    f["cluster_nm"] = f.cluster_no.map(names)

    # 입력 지표 상관: 분산이 있는 후보 지표 전부(군집에서 뺀 지표도 참고로 포함)
    corr = feature_corr(f, [c for c in FEATURES if f[c].std() > 1e-9])
    pairs = high_corr_pairs(corr)

    sil = float(diag.loc[diag.k == k, "silhouette"].iloc[0])
    run_id = save(f, k, sil, used, period["last_at"])
    print(f"\n[{tag}] 승강기 수집 {hours:.1f}시간 → 제외 지표: {dropped or '없음'}")
    write_outputs(f, diag, k, sil, dropped, corr, pairs, run_id, tag=tag, suffix=suffix)
    return {"run_id": run_id, "k": k, "n": len(f), "silhouette": round(sil, 4)}


def run() -> dict:
    f_all = prepare(db.unit_features())
    period = db.collect_period()
    hours = collected_hours(period)
    check_writable()  # CSV가 잠겨 있으면 DB 저장 전에 멈춘다

    # 1) 회차 B: 고장 1회 이상 기기 전용 (3주 미관측 0회 기기 제외 보충 회차)
    f_broken = f_all[f_all["n_outage"] >= 1].copy()
    res_broken = _fit_and_save(f_broken, period, hours, tag="회차 B: 고장 1회 이상 기기 전용", suffix="_broken")

    # 2) 회차 EV: 엘리베이터 단독 (피해 기준 = 2026 고령 추정)
    f_ev = f_all[f_all["kind"] == "EV"].copy()
    res_ev = _fit_and_save(f_ev, period, hours, tag="회차 EV: 엘리베이터 단독(고령 피해 기준)", suffix="_ev")

    # 3) 회차 ES: 에스컬레이터 단독 (피해 기준 = 2026 전체 추정)
    f_es = f_all[f_all["kind"] == "ES"].copy()
    res_es = _fit_and_save(f_es, period, hours, tag="회차 ES: 에스컬레이터 단독(전체 피해 기준)", suffix="_es")

    # 4) 회차 A: 전체 기기 (최신 회차 = v_cluster_latest 기본 표시)
    res_all = _fit_and_save(f_all, period, hours, tag="회차 A: 전체 기기(연속 연식·고장·피해)", suffix="")
    return {"all": res_all, "broken": res_broken, "ev": res_ev, "es": res_es}


def write_outputs(f, diag, k, sil, dropped, corr, pairs, run_id, tag: str = "", suffix: str = "") -> None:
    """결과 CSV를 쓰고 요약을 출력한다. suffix=''이면 기본 4종, '_broken'이면 보충 2종."""
    for d in {csv_path(n).parent for n in OUTPUT_FILES}:
        d.mkdir(parents=True, exist_ok=True)
    if not suffix:
        k_table = diag[["k", "silhouette"]].assign(eligible=(diag.k >= K_MIN_CHOICE).astype(int),
                                                  chosen=(diag.k == k).astype(int))
        k_table.to_csv(csv_path("cluster_k_selection.csv"), index=False, encoding="utf-8-sig")
        corr.round(3).rename_axis("feature").to_csv(csv_path("cluster_feature_corr.csv"), encoding="utf-8-sig")

    best_any = int(diag.loc[diag.silhouette.idxmax(), "k"])
    chosen = diag[diag.k == k].iloc[0]
    notes = [f"{tag} · k={k} 실루엣 {sil:.3f}" + (" (0.5 미만: 약한 군집 구조, 경향 요약으로만 해석)"
                                                   if sil < WEAK_SILHOUETTE else " (0.5 이상: 합리적 군집 구조)")]
    if best_any != k:
        notes.append(f"실루엣 최대는 k={best_any}({diag.silhouette.max():.3f})이나 규칙상 k>={K_MIN_CHOICE}에서 선정")
    notes.append(f"시드 ARI {chosen.seed_ari_mean:.2f} / 부분표본 ARI {chosen.subsample_ari_mean:.2f}"
                 f"(최소 {chosen.subsample_ari_min:.2f}) / Ward ARI {chosen.ward_ari:.2f}")
    if dropped:
        notes.append("입력 제외: " + ", ".join(f"{FEATURES[c]}({why})" for c, why in dropped.items()))
    if pairs:
        notes.append("상관 높은 지표: " + ", ".join(f"{a}~{b} r={r:.2f}" for a, b, r in pairs))
    run_note = " · ".join(notes)

    diag.assign(run_id=run_id, chosen=(diag.k == k).astype(int), n_unit=len(f)).round(4).to_csv(
        csv_path(f"cluster_diagnostics{suffix}.csv"), index=False, encoding="utf-8-sig")

    summary = f.groupby(["cluster_no", "cluster_nm"]).agg(
        n_unit=("elevator_no", "size"),
        n_ev=("kind", lambda s: int((s == "EV").sum())),
        n_es=("kind", lambda s: int((s == "ES").sum())),
        age_years=("age_years_cont", "mean"),
        inspect_issue_rate=("inspect_issue", "mean"),
        n_outage=("n_outage", "mean"),
        n_outage_days=("n_outage_days", "mean"),
        impact_sum=("impact_sum", "mean"),
    ).round(2).reset_index()
    summary = summary.assign(run_id=run_id, run_note=run_note)
    summary.to_csv(csv_path(f"cluster_summary{suffix}.csv"), index=False, encoding="utf-8-sig")

    print(f"run_id={run_id}  기기 {len(f)}대  k={k}  실루엣={sil:.3f}  지표={[c for c in FEATURES if c not in dropped]}")
    print(diag.round(3).to_string(index=False))
    if best_any != k:
        print(f"!! 주의: 실루엣 최대는 k={best_any}({diag.silhouette.max():.3f}). 선정 규칙(k>={K_MIN_CHOICE})에 따라 k={k}")
    if sil < WEAK_SILHOUETTE:
        print(f"!! 한계: 실루엣 {sil:.3f} < {WEAK_SILHOUETTE} → 군집 구조가 약하다. 경향 요약으로만 쓴다")
    print(f"입력 지표 상관(|r| > {HIGH_CORR}): {pairs or '없음'}")
    print(corr.round(2).to_string())
    print(summary.drop(columns="run_note").to_string(index=False))


if __name__ == "__main__":
    run()
