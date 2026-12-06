"""질문 3: 승강기·에스컬레이터(기기) 위험군 군집 분석 → CLUSTER_RUN, RUN_FEATURE, CLUSTER_TYPE, CLUSTER_RESULT 저장 (삽입 SQL).

입력: v_elevator_features (기기 단위 지표, 03_sql/04_views.sql). 연식·관리번호가 있는 기기만 들어 있다.
지표: 연식(년), 검사 지적 여부(0/1), 고장 횟수(수집 기간, 로그)
      고장 일수는 고장 횟수와 상관이 r = 0.99(12/7 실행)라 사실상 같은 지표다. 둘 다 넣으면 고장이 두 번 반영되고
      군집 이름의 상위 두 지표를 둘 다 차지하므로 입력에서 뺀다. 고장 일수는 군집 요약과 v_unit_priority 정렬에 남는다.
      종류(EV/ES)는 군집 입력에 넣지 않는다. 0/1 지표를 하나 더 넣으면 표준화 뒤 종류가 군집을 좌우하기 쉽고,
      목적이 '지표 조합이 비슷한 기기 묶기'이므로 종류는 군집 요약(EV·ES 대수)에서 구성비로 따로 보여 준다.
방법: 표준화 → K-means. k = 2~6을 모두 평가하고, 위험군 분석 목적상 k >= 3 중 실루엣 최대를 고른다
      (k = 2는 '두 덩어리로 갈리는가'를 보는 기준선으로만 기록) → 군집 중심으로 이름 붙이기
      군집 번호는 중심의 표준화 값 합이 큰(위험 지표가 두루 높은) 순으로 1부터 매긴다.
타당성 점검: 시드 반복·부분표본(80%) 재군집의 ARI, 계층 군집(Ward)과의 ARI·실루엣, 입력 지표 상관(|r| > 0.8 표시)
우선순위: 이 분석은 위험군을 설명하는 용도이며 점수·순위를 매기지 않는다. 정비 우선순위는 SQL 뷰 v_unit_priority의 규칙 등급이 정한다.

사용: python 05_코드/analysis.py
결과: 04_결과/csv/군집/cluster_k_selection.csv(k별 실루엣), cluster_diagnostics.csv(k별 타당성),
      cluster_feature_corr.csv(입력 지표 상관), cluster_summary.csv(군집별 기기 수·종류 구성·지표 평균)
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
    "age_years": "연식",
    "inspect_issue": "검사 지적",
    "log_outage": "고장 횟수",
}
OUTAGE_FEATURES = ("log_outage",)  # 수집 기간이 짧으면 쓰지 않는 지표


def prepare(f: pd.DataFrame) -> pd.DataFrame:
    """연식이 없는 기기를 빼고 지표를 실수로 바꾸며, 고장 지표는 log(1+x)로 치우침을 줄인다."""
    f = f.dropna(subset=["age_years"]).copy()
    num = ["age_years", "inspect_issue", "n_outage", "n_outage_days"]
    f[num] = f[num].fillna(0).astype(float)
    f["log_outage"] = np.log1p(f.n_outage)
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



def name_clusters(centers_z: pd.DataFrame) -> dict[int, str]:
    """군집 중심(표준화 값)에서 두드러진 지표 두 개로 이름을 만든다. 예: '노후·고장 잦음'"""
    words = {
        "age_years": ("노후", "신형"),
        "inspect_issue": ("검사 지적 많음", "검사 지적 적음"),
        "log_outage": ("고장 잦음", "고장 적음"),
    }
    names = {}
    for c, row in centers_z.iterrows():
        top = row.abs().sort_values(ascending=False)
        parts = [words[f][0] if row[f] > 0 else words[f][1] for f in top.index[:2] if abs(row[f]) >= 0.4]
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
OUTPUT_FILES = ("cluster_k_selection.csv", "cluster_diagnostics.csv", "cluster_feature_corr.csv", "cluster_summary.csv")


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


def run() -> dict:
    f = prepare(db.unit_features())
    period = db.collect_period()
    hours = collected_hours(period)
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
    names = name_clusters(centers)
    f["cluster_nm"] = f.cluster_no.map(names)

    # 입력 지표 상관: 분산이 있는 후보 지표 전부(군집에서 뺀 지표도 참고로 포함)
    corr = feature_corr(f, [c for c in FEATURES if f[c].std() > 1e-9])
    pairs = high_corr_pairs(corr)

    sil = float(diag.loc[diag.k == k, "silhouette"].iloc[0])
    check_writable()  # CSV가 잠겨 있으면 DB 저장 전에 멈춘다
    run_id = save(f, k, sil, used, period["last_at"])
    print(f"승강기 수집 {hours:.1f}시간 → 제외 지표: {dropped or '없음'}")
    try:
        write_outputs(f, diag, k, sil, dropped, corr, pairs, run_id)
    except PermissionError as e:  # 확인과 쓰기 사이에 파일이 열린 경우
        print(f"!! run_id={run_id}는 DB에 저장됐지만 {e.filename}을 쓰지 못했습니다. 파일을 닫고 analysis.py를 "
              "다시 실행하면 새 회차로 DB와 CSV가 함께 갱신됩니다(대시보드는 가장 최근 회차를 씁니다).")
        raise
    return {"run_id": run_id, "k": k, "n": len(f)}


def write_outputs(f, diag, k, sil, dropped, corr, pairs, run_id) -> None:
    """결과 CSV 4종(OUTPUT_FILES)을 쓰고 요약을 출력한다."""
    for d in {csv_path(n).parent for n in OUTPUT_FILES}:
        d.mkdir(parents=True, exist_ok=True)
    k_table = diag[["k", "silhouette"]].assign(eligible=(diag.k >= K_MIN_CHOICE).astype(int),
                                              chosen=(diag.k == k).astype(int))
    k_table.to_csv(csv_path("cluster_k_selection.csv"), index=False, encoding="utf-8-sig")

    best_any = int(diag.loc[diag.silhouette.idxmax(), "k"])
    chosen = diag[diag.k == k].iloc[0]
    notes = [f"k={k} 실루엣 {sil:.3f}" + (" (0.5 미만: 약한 군집 구조, 위험군은 경향 요약으로만 해석)"
                                         if sil < WEAK_SILHOUETTE else "")]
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
        csv_path("cluster_diagnostics.csv"), index=False, encoding="utf-8-sig")
    corr.round(3).rename_axis("feature").to_csv(csv_path("cluster_feature_corr.csv"), encoding="utf-8-sig")

    summary = f.groupby(["cluster_no", "cluster_nm"]).agg(
        n_unit=("elevator_no", "size"),
        n_ev=("kind", lambda s: int((s == "EV").sum())),
        n_es=("kind", lambda s: int((s == "ES").sum())),
        age_years=("age_years", "mean"),
        inspect_issue_rate=("inspect_issue", "mean"),
        n_outage=("n_outage", "mean"),
        n_outage_days=("n_outage_days", "mean"),
    ).round(2).reset_index()
    summary = summary.assign(run_id=run_id, run_note=run_note)
    summary.to_csv(csv_path("cluster_summary.csv"), index=False, encoding="utf-8-sig")

    print(f"run_id={run_id}  기기 {len(f)}대  k={k}  실루엣={sil:.3f}  지표={[c for c in FEATURES if c not in dropped]}")
    print(diag.round(3).to_string(index=False))
    if best_any != k:
        print(f"!! 주의: 실루엣 최대는 k={best_any}({diag.silhouette.max():.3f}). 선정 규칙(k>={K_MIN_CHOICE})에 따라 k={k}")
    if sil < WEAK_SILHOUETTE:
        print(f"!! 한계: 실루엣 {sil:.3f} < {WEAK_SILHOUETTE} → 군집 구조가 약하다. 위험군은 경향 요약으로만 쓴다")
    print(f"입력 지표 상관(|r| > {HIGH_CORR}): {pairs or '없음'}")
    print(corr.round(2).to_string())
    print(summary.drop(columns="run_note").to_string(index=False))


if __name__ == "__main__":
    run()
