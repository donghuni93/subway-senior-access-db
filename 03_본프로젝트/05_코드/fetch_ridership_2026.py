"""2026년 전체 승하차(노인 구분 없음) 원본을 내려받아 그대로 저장한다.

- daily  : OA-12914 서울시 지하철 호선별 역별 승하차 인원(CardSubwayStatsNew). 역 × 날짜, 시간대 없음.
           2026-01-01부터 자료가 있는 마지막 날까지(공개는 약 3일 늦다). 비가동 기간의 실제 이용 규모에 쓴다.
- monthly: OA-12252 서울시 지하철 호선별 역별 시간대별 승하차 인원(CardSubwayTime). 역 × 월 × 시간대.
           2025-01 ~ 마지막 공개 월. 2025 시간대 패턴을 2026에 빌려 써도 되는지 검증하는 데 쓴다.

저장: 07_데이터/raw/api/ridership_daily_2026.json.gz, ridership_monthly_hour.json.gz
      ({"name", "service", "dataset", "fetched_at", "periods", "rows"}) — fetch_reference.py와 같은 형식
사용: python 05_코드/fetch_ridership_2026.py [daily|monthly ...]   # 생략 시 둘 다
"""

from __future__ import annotations

import gzip
import json
import sys
import time
from datetime import date, datetime, timedelta

from collect import BASE_URL, PROJECT_DIR, http_get_json, load_api_key

RAW_API_DIR = PROJECT_DIR / "07_데이터" / "raw" / "api"
PAGE = 1000


def fetch_period(key: str, service: str, period: str) -> list[dict]:
    """한 기간(날짜 YYYYMMDD 또는 월 YYYYMM)의 모든 행. 자료가 없으면 빈 목록."""
    rows: list[dict] = []
    start = 1
    while True:
        url = f"{BASE_URL}/{key}/json/{service}/{start}/{start + PAGE - 1}/{period}/"
        for attempt in range(3):
            try:
                payload = http_get_json(url)
                break
            except Exception as e:  # noqa: BLE001 - 네트워크 오류는 재시도
                if attempt == 2:
                    raise RuntimeError(str(e).replace(key, "***")) from None
                time.sleep(5 * (attempt + 1))
        body = payload.get(service)
        if body is None:  # INFO-200: 해당 기간 자료 없음
            return rows
        rows += body["row"]
        if start + PAGE - 1 >= int(body["list_total_count"]):
            return rows
        start += PAGE


def save(name: str, service: str, dataset: str, periods: list[str], rows: list[dict], started: datetime) -> None:
    RAW_API_DIR.mkdir(parents=True, exist_ok=True)
    doc = {"name": name, "service": service, "dataset": dataset,
           "fetched_at": started.isoformat(timespec="seconds"), "periods": periods, "rows": rows}
    path = RAW_API_DIR / f"{name}.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    print(f"{name}: 기간 {len(periods)}개, {len(rows)}행 저장 → {path.name}", flush=True)


def fetch_daily(key: str) -> None:
    started = datetime.now().astimezone()
    rows: list[dict] = []
    periods: list[str] = []
    # API는 최근 일정 기간만 보관한다(12/1 확인: 2026-01-05 이전은 0건, 3월부터 있음). 앞쪽의 빈 날은 건너뛰고,
    # 자료가 나온 뒤 7일 연속 비면(공개 지연, 약 3일) 멈춘다.
    d, misses = date(2026, 1, 1), 0
    while d <= started.date() and misses < 7:
        got = fetch_period(key, "CardSubwayStatsNew", d.strftime("%Y%m%d"))
        if got:
            rows += got
            periods.append(d.strftime("%Y%m%d"))
            misses = 0
        elif periods:
            misses += 1
        d += timedelta(days=1)
    save("ridership_daily_2026", "CardSubwayStatsNew", "OA-12914", periods, rows, started)


def fetch_monthly(key: str) -> None:
    started = datetime.now().astimezone()
    rows: list[dict] = []
    periods: list[str] = []
    y, m = 2025, 1
    while (y, m) <= (started.year, started.month):
        ym = f"{y}{m:02d}"
        got = fetch_period(key, "CardSubwayTime", ym)
        if got:
            rows += got
            periods.append(ym)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    save("ridership_monthly_hour", "CardSubwayTime", "OA-12252", periods, rows, started)


def main(argv: list[str]) -> int:
    key = load_api_key()
    jobs = {"daily": fetch_daily, "monthly": fetch_monthly}
    for name in argv or list(jobs):
        jobs[name](key)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
