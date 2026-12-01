"""공공데이터포털(data.go.kr) 원본을 내려받아 그대로 저장한다 (ver2).

- population : 행정안전부_행정동별(통반단위) 성/연령별 주민등록 인구수(15108072), 서울특별시 단일 시도(lv=5)의
               월별 총인구와 10세 단위 연령대 인구. 2025-01 ~ 마지막 공개 월. 고령화 보정 배율에 쓴다.
- elevator   : 한국승강기안전공단_승강기정보및검사이력 조회(15151209) 승강기목록(getElevatorListM).
               건물명 '서울교통공사'로 서울·경기·인천을 검색한다. 설치일·최근 검사 판정·유지보수업체 등 제원 정보.

인증키: 환경변수 DATA_GO_KR_KEY 또는 저장소 루트 .env의 DATA_GO_KR_KEY(일반 인증키, Decoding). 로그에 남기지 않는다.
저장: 07_데이터/raw/api/{population_seoul,elevator_kesa}.json.gz  ({"name", "service", "dataset", "fetched_at", "rows"})
사용: python 05_코드/fetch_datagokr.py [population|elevator ...]   # 생략 시 둘 다
응답이 느려(한 번에 30초 넘게 걸리기도 한다) 요청마다 최대 5번, 대기 시간을 늘려 가며 다시 시도한다.
"""

from __future__ import annotations

import gzip
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

from collect import PROJECT_DIR, REPO_ROOT

RAW_API_DIR = PROJECT_DIR / "07_데이터" / "raw" / "api"
POP_URL = "https://apis.data.go.kr/1741000/admmSexdAgePpltn/selectAdmmSexdAgePpltn"
ELV_URL = "https://apis.data.go.kr/B553664/ElevatorInformationService/getElevatorListM"
SEOUL = "1100000000"  # 행정기관코드: 서울특별시
RETRIES = 5


def load_key() -> str:
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    env_file = REPO_ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("DATA_GO_KR_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        raise SystemExit("DATA_GO_KR_KEY가 없습니다. 저장소 루트 .env에 넣어 주세요.")
    return key


def get(url: str, params: dict, key: str) -> bytes:
    q = urllib.parse.urlencode({"serviceKey": key, **params})
    last = ""
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(f"{url}?{q}", timeout=90) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001 - 시간 초과·일시 오류는 재시도
            last = str(e).replace(key, "***")
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"{RETRIES}번 실패: {last}")


def save(name: str, service: str, dataset: str, rows: list[dict], started: datetime) -> None:
    RAW_API_DIR.mkdir(parents=True, exist_ok=True)
    doc = {"name": name, "service": service, "dataset": dataset,
           "fetched_at": started.isoformat(timespec="seconds"), "rows": rows}
    path = RAW_API_DIR / f"{name}.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    print(f"{name}: {len(rows)}행 저장 → {path.name}", flush=True)


def fetch_population(key: str) -> None:
    started = datetime.now().astimezone()
    rows: list[dict] = []
    y, m = 2025, 1
    while (y, m) <= (started.year, started.month):
        ym = f"{y}{m:02d}"
        params = {"admmCd": SEOUL, "srchFrYm": ym, "srchToYm": ym, "lv": "5", "regSeCd": "1",
                  "type": "JSON", "numOfRows": 10, "pageNo": 1}
        body = json.loads(get(POP_URL, params, key).decode("utf-8"))["Response"]
        items = (body.get("items") or {}).get("item") if isinstance(body.get("items"), dict) else None
        if items:
            rows += items if isinstance(items, list) else [items]
            print(f"  {ym} 받음", flush=True)
        else:
            print(f"  {ym} 자료 없음", flush=True)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    save("population_seoul", "admmSexdAgePpltn", "15108072", rows, started)


def fetch_elevator(key: str) -> None:
    started = datetime.now().astimezone()
    rows: list[dict] = []
    for sido in ("서울", "경기", "인천"):  # 1~8호선 일부 역은 경기도에 있다
        page = 1
        while True:
            params = {"pageNo": page, "numOfRows": 100, "sido": sido, "buld_nm": "서울교통공사"}
            root = ET.fromstring(get(ELV_URL, params, key))
            items = [{c.tag: (c.text or "") for c in it} for it in root.findall(".//item")]
            rows += [{"sido_query": sido, **it} for it in items]
            total = int(root.findtext(".//totalCount") or 0)
            if page * 100 >= total or not items:
                print(f"  {sido}: {total}건", flush=True)
                break
            page += 1
    save("elevator_kesa", "ElevatorInformationService/getElevatorListM", "15151209", rows, started)


def main(argv: list[str]) -> int:
    key = load_key()
    jobs = {"population": fetch_population, "elevator": fetch_elevator}
    for name in argv or list(jobs):
        jobs[name](key)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
