"""07_데이터/ 폴더 경로 (12/2 재구성, 결정 근거: 01_문서/데이터_재선정_결정.md).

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
