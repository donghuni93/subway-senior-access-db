"""analysis.py 단위 테스트: DB 없이 순수 DataFrame·배열로 검증한다."""

import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "05_코드"))
import analysis as a


def raw(n=6, **over):
    """v_elevator_features 모양의 작은 입력."""
    d = {
        "elevator_no": list(range(1, n + 1)),
        "kesa_no": [f"K{i}" for i in range(1, n + 1)],
        "kind": ["EV", "ES"] * (n // 2) + ["EV"] * (n % 2),
        "age_years": [float(3 + i) for i in range(n)],
        "age_years_cont": [float(3.2 + i) for i in range(n)],
        "inspect_issue": [0, 1] * (n // 2) + [0] * (n % 2),
        "n_outage": [0] * n,
        "n_outage_days": [0] * n,
        "impact_sum": [0.0] * n,
    }
    d.update(over)
    return pd.DataFrame(d)


def blobs(k=3, per=30, seed=0):
    """서로 멀리 떨어진 k개 덩어리(정답 라벨 포함)."""
    rng = np.random.default_rng(seed)
    centers = np.array([[0, 0], [10, 0], [0, 10], [10, 10]])[:k]
    x = np.vstack([c + rng.normal(scale=0.3, size=(per, 2)) for c in centers])
    return x, np.repeat(np.arange(k), per)


# ───────────────────────── prepare
def test_prepare_drops_missing_age_and_resets_index():
    f = a.prepare(raw(age_years=[5.0, None, 7.0, 8.0, 9.0, 10.0]))
    assert list(f.elevator_no) == [1, 3, 4, 5, 6]
    assert list(f.index) == [0, 1, 2, 3, 4]


def test_prepare_fills_missing_outage_and_adds_logs():
    f = a.prepare(raw(n_outage=[None, 3, 0, 0, 0, 0], n_outage_days=[None, 2, 0, 0, 0, 0]))
    assert f.n_outage.tolist() == [0, 3, 0, 0, 0, 0]
    assert f.log_outage.iloc[1] == pytest.approx(np.log1p(3))
    assert "log_outage_days" not in f  # 고장 횟수와 중복(r = 0.99)이라 군집 입력에서 뺐다
    assert f.log_outage.iloc[0] == 0


# ───────────────────────── 72시간 규칙
def test_collected_hours():
    assert a.collected_hours({"first_at": datetime(2026, 11, 17, 0), "last_at": datetime(2026, 11, 18, 12)}) == 36
    assert a.collected_hours({"first_at": None, "last_at": None}) == 0.0


def test_usable_features_drops_outage_before_72_hours():
    f = a.prepare(raw(n_outage=[0, 1, 0, 3, 0, 5], n_outage_days=[0, 1, 0, 2, 0, 4],
                      impact_sum=[0, 100, 0, 500, 0, 900]))
    short = a.usable_features(f, a.MIN_COLLECT_HOURS - 0.1)
    assert short == ["age_years_cont"]
    assert set(a.OUTAGE_FEATURES) <= set(a.usable_features(f, a.MIN_COLLECT_HOURS))


def test_usable_features_drops_zero_variance():
    f = a.prepare(raw())  # 고장·피해 지표가 모두 0
    assert a.usable_features(f, 1000) == ["age_years_cont"]


def test_excluded_features_reports_reason():
    f = a.prepare(raw())  # 고장·피해 지표가 모두 0
    d = a.excluded_features(f, 10)
    assert set(d) == {"log_outage", "log_impact"}
    assert "분산 0" in d["log_outage"] and "72h" in d["log_outage"]
    g = a.prepare(raw(n_outage=[0, 1, 0, 3, 0, 5], n_outage_days=[0, 1, 0, 2, 0, 4],
                      impact_sum=[0, 100, 0, 500, 0, 900]))
    assert a.excluded_features(g, 10)["log_outage"] == "수집 10.0h < 72h"  # 분산은 있음: 72시간 규칙만
    assert a.excluded_features(g, 100) == {}
    used = a.usable_features(g, 10)
    assert set(used) | set(a.excluded_features(g, 10)) == set(a.FEATURES) and not set(used) & set(a.excluded_features(g, 10))


# ───────────────────────── 군집 이름
def test_name_clusters_top_two_and_average():
    centers = pd.DataFrame(
        {"age_years": [1.2, 0.1, 0.1], "inspect_issue": [0.0, 0.2, 0.0], "log_outage": [-0.8, 0.0, 0.0]}, index=[1, 2, 3])
    names = a.name_clusters(centers)
    assert names[1] == "노후·고장 적음"
    assert names[2] == "평균형"  # |z| >= 0.4인 지표가 없음
    assert names[3] == "평균형 2"  # 같은 이름은 번호로 구분


def test_name_clusters_skips_weak_second_feature():
    centers = pd.DataFrame({"age_years": [-1.0], "log_outage": [0.3]}, index=[1])
    assert a.name_clusters(centers) == {1: "신형"}


# ───────────────────────── 군집 타당성
def test_stability_helpers_on_clear_clusters():
    x, _ = blobs(3)
    labels = a.kmeans_labels(x, 3)
    assert a.seed_stability(x, labels, 3, seeds=range(3)).min() == pytest.approx(1.0)
    subs = a.subsample_stability(x, labels, 3, n_rep=5)
    assert len(subs) == 5 and subs.min() == pytest.approx(1.0)
    w = a.ward_comparison(x, labels, 3)
    assert w["ward_ari"] == pytest.approx(1.0) and w["ward_silhouette"] > 0.8


def test_diagnose_and_choose_k():
    x, _ = blobs(3)
    t = a.diagnose(x, k_range=range(2, 5))
    assert t.k.tolist() == [2, 3, 4]
    assert {"silhouette", "seed_ari_mean", "subsample_ari_mean", "ward_ari", "ward_silhouette"} <= set(t.columns)
    assert a.choose_k(t) == 3


def test_choose_k_respects_minimum():
    t = pd.DataFrame({"k": [2, 3, 4], "silhouette": [0.40, 0.30, 0.35]})
    assert a.choose_k(t) == 4  # k = 2가 최대여도 k >= 3에서 고른다
    assert a.choose_k(t, k_min=2) == 2


def test_feature_corr_flags_high_pairs():
    f = pd.DataFrame({"p": [1, 2, 3, 4, 5], "q": [2, 4, 6, 8, 11], "r": [5, 1, 4, 2, 3]})
    pairs = a.high_corr_pairs(a.feature_corr(f, ["p", "q", "r"]))
    assert [(p, q) for p, q, _ in pairs] == [("p", "q")]
    assert pairs[0][2] > 0.99
