"""07_데이터/ 폴더 재구성(데이터 재선정 결정, 12/2). 재구성 작업 때 한 번 실행한다.

    raw/api/*, raw/file/*  → 1a_원본_기준/{A_역정보, B_이용량, C_고령인구, D_승강기배경}/
    snapshots/             → 1b_원본_수집/
    clean/                 → 2_정제/

raw·snapshots는 보호 구역이라 Claude가 옮기지 않는다. 사용자가 VS Code 터미널에서 실행한다.
    uv run python 03_본프로젝트/05_코드/reorganize_data_folders.py           # 미리보기(아무것도 옮기지 않음)
    uv run python 03_본프로젝트/05_코드/reorganize_data_folders.py --apply   # 실제 이동
실행한 뒤 preprocess.py 등 경로를 쓰는 코드, guard_paths 훅, 문서의 경로를 함께 고친다.
결정 근거: 03_본프로젝트/01_문서/1202_데이터_재선정_결정.md
"""

import shutil
import sys
from pathlib import Path

from data_paths import CATEGORY, CLEAN, DATA, SNAP, raw_path

RENAME = {DATA / "snapshots": SNAP, DATA / "clean": CLEAN}


def is_tool_state(p: Path) -> bool:
    """raw/.omc/ 같은 숨김 폴더는 도구가 만든 상태 파일이라 원본이 아니다."""
    return any(part.startswith(".") for part in p.relative_to(DATA / "raw").parts)


def plan() -> list[tuple[Path, Path]]:
    """옛 위치: API로 받은 것(.json.gz)은 raw/api/, 내려받은 파일(.csv)은 raw/file/."""
    names = [n for ns in CATEGORY.values() for n in ns]
    moves = [(DATA / "raw" / ("api" if n.endswith(".json.gz") else "file") / n, raw_path(n)) for n in names]
    moves += list(RENAME.items())
    return moves


def main(apply: bool) -> None:
    moves = plan()
    listed = {src for src, _ in moves}
    leftovers = [p for p in (DATA / "raw").rglob("*") if p.is_file() and p not in listed and not is_tool_state(p)]
    problems = [f"원본 없음: {s}" for s, _ in moves if not s.exists()]
    problems += [f"대상이 이미 있음: {d}" for _, d in moves if d.exists()]
    problems += [f"분류표에 없는 raw 파일: {p}" for p in leftovers]
    for s, d in moves:
        print(f"{s.relative_to(DATA)}  →  {d.relative_to(DATA)}")
    if problems:
        print("\n중단:", *problems, sep="\n  ")
        sys.exit(1)
    if not apply:
        print("\n미리보기만 했다. 실제로 옮기려면 --apply를 붙인다.")
        return
    for s, d in moves:
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(s), str(d))
    remaining = [p for p in (DATA / "raw").rglob("*") if p.is_file() and not is_tool_state(p)]
    if remaining:
        print("raw/에 원본이 남아 있어 raw/를 지우지 않는다:", *remaining, sep="\n  ")
    else:
        shutil.rmtree(DATA / "raw")  # 빈 api/·file/과 도구 상태 폴더만 남은 상태
    print(f"\n{len(moves)}건 이동 완료.")


if __name__ == "__main__":
    main("--apply" in sys.argv)
