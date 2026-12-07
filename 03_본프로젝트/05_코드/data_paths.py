"""07_데이터/ 폴더 경로 (12/2 재구성, 결정 근거: 01_문서/1202_데이터_재선정_결정.md).

    1a_원본_기준/  한 번 받아 두는 원본. 쓰임새별 묶음 A~D (수정 금지)
    1b_원본_수집/  수집기(collect.py)가 매시 쌓는 원본 (수정 금지)
    2_정제/        preprocess.py가 1a·1b를 읽어 만든 CSV. load_db.py는 이것만 읽는다
"""

from __future__ import annotations

from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]  # 03_본프로젝트
DATA = PROJECT_DIR / "07_데이터"
RAW = DATA / "1a_원본_기준"
SNAP = DATA / "1b_원본_수집"
CLEAN = DATA / "2_정제"

# 수집 기간 끝(12/7 팀 결정: 수집은 12/6까지). 이 시각 이후 스냅샷과 수집 기록은 정제에서 읽지 않는다.
# 수집기는 1b에 계속 파일을 쌓을 수 있지만 1b는 수정하지 않으므로, 읽는 쪽에서 자른다.
# 파일 이름은 collect.py가 수집 시각으로 짓는 'YYYYMMDD_HHMM.json.gz'이다.
COLLECT_END = "2026-12-07 00:00:00"
_END_STEM = COLLECT_END[:4] + COLLECT_END[5:7] + COLLECT_END[8:10] + "_" + COLLECT_END[11:13] + COLLECT_END[14:16]


def snapshot_files(source: str) -> list[Path]:
    """1b_원본_수집/<source>/의 스냅샷 파일 중 수집 기간 안(COLLECT_END 전)의 것만, 이름 순으로."""
    return [p for p in sorted((SNAP / source).glob("*.json.gz")) if p.name[:13] < _END_STEM]

CATEGORY = {  # 원본 파일 이름 → 묶음 폴더
    "A_역정보": ["station_line.json.gz", "station_coord.json.gz", "station_building.json.gz",
               "station_master.json.gz", "transfer.json.gz", "OA-13305_역사심도.csv"],
    "B_이용량": ["ridership_senior.json.gz", "ridership_all.json.gz", "ridership_daily_2026.json.gz",
              "ridership_monthly_hour.json.gz", "OA-12921_승하차_20251231.csv"],
    "C_고령인구": ["population_seoul.json.gz"],
    "D_승강기배경": ["elevator_kesa.json.gz", "es_install_20260901.csv"],  # 설치현황: data.go.kr 15044260 (cp949)
}
_FOLDER_OF = {name: folder for folder, names in CATEGORY.items() for name in names}


def raw_path(filename: str) -> Path:
    """원본 파일 이름(예: 'station_line.json.gz') → 1a_원본_기준/<묶음>/<파일>. 분류표에 없으면 KeyError."""
    return RAW / _FOLDER_OF[filename] / filename
