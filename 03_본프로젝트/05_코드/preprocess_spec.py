"""승강기 기기 정보 정제 (12/3, 기기 단위 정비 우선순위 전환, 03_본프로젝트/01_문서/1203_기기단위_정비우선순위_전환_계획초안.md).

고장 정제 규칙(outage)과 무관한 부분만 만든다. 운영 DB에는 아직 적재하지 않는다(load_db.py는 이 파일들을 읽지 않음).

입력
- 2_정제/station.csv, 2_정제/elevator.csv         : preprocess.py 결과(우리 역·승강기 목록)
- 1b_원본_수집/elevator_ev/*.json.gz               : OA-22740. (stnCd, fcltNm) → elvtrSn(하이픈 제거 = 공단 번호)
- 1a_원본_기준/D_승강기배경/elevator_kesa.json.gz  : 공단 15151209 승강기 목록
- 1a_원본_기준/D_승강기배경/es_install_20260901.csv: 교통공사 에스컬레이터 설치현황(data.go.kr 15044260, cp949)

출력 (2_정제/)
- maint_company.csv   (maint_cd, maint_nm)                  공단 mntCpnyCd → mntCpnyNm
- manufacturer.csv    (maker_cd, maker_nm)                  공단 mnfcturCpnyCd → manufacturerName
- elevator_spec.csv   (kesa_no, ...)                        공단 기기 1대 1행. 담당자 실명·전화번호는 버린다
- es_registry.csv     (serial_no, station_no, unit_no, ...) 에스컬레이터 설치현황 1대 1행
- elevator_link.csv   (station_no, elevator_nm, kind, kesa_no, link_method)  우리 승강기 → 공단 번호

사용: uv run python 03_본프로젝트/05_코드/preprocess_spec.py [--es-csv 경로]
"""

from __future__ import annotations

import csv
import io
import re
import sys
from itertools import pairwise
from pathlib import Path

import pandas as pd
from data_paths import CLEAN, raw_path
from preprocess import load_raw, load_snapshots, norm_name, station_key

ES_CSV = raw_path("es_install_20260901.csv")

ES_COLS = {  # 설치현황 CSV 열 → 우리 열
    "호선": "line",
    "역  명": "station_nm",
    "관리번호(호기)": "unit_no",
    "상하행구분": "direction",
    "(근접)출입구번호": "exit_no",
    "시작층(지상_지하)": "from_side",
    "시작층(운행역층)": "from_floor",
    "시작층(상세위치)": "from_detail",
    "종료층(지상_지하)": "to_side",
    "종료층(운행역층)": "to_floor",
    "종료층(상세위치)": "to_detail",
    "승강기형폭": "width_mm",
    "승강기 일련번호": "serial_no",
    "데이터 기준일자": "base_date",
}


def kesa_no(serial: str | None) -> str | None:
    """교통공사 승강기 일련번호('0155-440') → 공단 고유번호('0155440')."""
    if not serial:
        return None
    s = str(serial).replace("-", "").strip()
    return s or None


def unit_of(elevator_nm: str) -> int | None:
    """에스컬레이터 이름에서 호기 번호를 읽는다. 'N호기'가 있으면 그것, 없으면 이름 끝의 숫자('상행1' 꼴).
    '[P2410043]'처럼 끝에 공사 번호가 붙은 이름(9/1 이후 신규 설치)은 끝 숫자로 읽지 않는다."""
    m = re.search(r"(\d+)\s*호기", elevator_nm)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)\s*$", elevator_nm)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- 공단 기기 정보
def build_kesa(rows: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """공단 목록 → (업체, 제조사, 기기 제원). 업체·제조사는 코드 → 이름 함수 종속을 떼어 낸 표(3NF)."""
    def code_table(code: str, name: str, cols: list[str]) -> pd.DataFrame:
        pairs = {(r[code], r[name]) for r in rows}
        codes = [c for c, _ in pairs]
        if len(codes) != len(set(codes)):  # 코드 하나에 이름이 둘이면 분해 전제가 깨진다
            raise ValueError(f"{code} → {name} 이 함수 종속이 아님")
        return pd.DataFrame(sorted(pairs), columns=cols)

    company = code_table("mntCpnyCd", "mntCpnyNm", ["maint_cd", "maint_nm"])
    maker = code_table("mnfcturCpnyCd", "manufacturerName", ["maker_cd", "maker_nm"])

    def nz(v):
        return None if v in ("", "-", "--", None) else v

    spec = pd.DataFrame([{
        "kesa_no": r["elevatorNo"],
        "kind_nm": r["elvtrKindNm"],
        "building_nm": r["buldNm"],
        "install_place": nz(r.get("installationPlace")),
        "first_install_date": nz(r["frstInstallationDe"]),
        "install_date": nz(r["installationDe"]),
        "model": nz(r["elvtrModel"]),
        "rated_speed": nz(r["ratedSpeed"]),
        "rated_cap": nz(r.get("ratedCap")),
        "status_nm": r["elvtrStts"],
        "last_inspect_date": nz(r["lastInspctDe"]),
        "last_inspect_kind": nz(r["lastInspctKind"]),
        "last_result": nz(r["lastResultNm"]),
        "maint_cd": r["mntCpnyCd"],
        "maker_cd": r["mnfcturCpnyCd"],
    } for r in rows])
    if spec.kesa_no.duplicated().any():
        raise ValueError("공단 elevatorNo 중복")
    return company, maker, spec.sort_values("kesa_no")


# ---------------------------------------------------------------- 에스컬레이터 설치현황
def read_es_csv(path: Path) -> list[dict]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp949"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    return list(csv.DictReader(io.StringIO(text)))


def build_es_registry(rows: list[dict], by_name: dict) -> pd.DataFrame:
    out = []
    for r in rows:
        rec = {ES_COLS[k]: (v.strip() if isinstance(v, str) else v) for k, v in r.items() if k in ES_COLS}
        line = int(re.sub(r"\D", "", rec["line"]))
        rec["station_no"] = by_name.get(station_key(line, rec["station_nm"]))
        rec["line_no"] = line
        rec["unit_no"] = int(rec["unit_no"])
        rec["serial_no"] = kesa_no(rec["serial_no"])
        out.append(rec)
    df = pd.DataFrame(out)
    if df.station_no.isna().any():
        raise ValueError(f"설치현황 역 매칭 실패: {df.loc[df.station_no.isna(), ['line_no', 'station_nm']].values[:5]}")
    # 호선·역명은 station_no에 종속하므로(이행적 함수 종속) 저장하지 않는다. 역 매칭에만 쓴다.
    cols = ["serial_no", "station_no", "unit_no", "direction", "exit_no",
            "from_side", "from_floor", "from_detail", "to_side", "to_floor", "to_detail", "width_mm", "base_date"]
    df = df[cols].astype({"station_no": int})
    if df.serial_no.duplicated().any():
        raise ValueError("설치현황 일련번호 중복")
    if df.duplicated(["station_no", "unit_no"]).any():
        raise ValueError("설치현황 (역, 호기) 중복")
    return df


# ---------------------------------------------------------------- 우리 승강기 → 공단 번호
def build_link(elevator: pd.DataFrame, es_reg: pd.DataFrame | None, kesa_nos: set[str]) -> pd.DataFrame:
    """link_method: ev_sn(EV, OA-22740 일련번호), es_unit(ES, 설치현황 역+호기), none(못 이음).
    kesa_no는 공단 목록에 실제로 있는 번호만 남긴다(없으면 serial_no만 남기고 kesa_no는 비움)."""
    ev_sn: dict[tuple[int, str], str] = {}
    for doc in load_snapshots("elevator_ev"):
        for r in doc["rows"]:
            ev_sn[(int(r["stnCd"]), r["fcltNm"])] = r.get("elvtrSn")
    es_map = {} if es_reg is None else {(r.station_no, r.unit_no): r.serial_no for r in es_reg.itertuples()}

    rows = []
    for e in elevator.itertuples():
        serial, method = None, "none"
        if e.kind == "EV":
            serial = kesa_no(ev_sn.get((int(e.station_no), e.elevator_nm)))
            method = "ev_sn" if serial else "none"
        elif e.kind == "ES":
            u = unit_of(e.elevator_nm)
            serial = es_map.get((int(e.station_no), u)) if u is not None else None
            method = "es_unit" if serial else "none"
        rows.append({
            "station_no": int(e.station_no), "elevator_nm": e.elevator_nm, "kind": e.kind,
            "serial_no": serial, "kesa_no": serial if serial in kesa_nos else None, "link_method": method,
        })
    df = pd.DataFrame(rows)
    dup = df.kesa_no.notna() & df.kesa_no.duplicated(keep=False)
    if dup.any():  # 공단 번호 하나에 우리 승강기 둘이 붙으면 1:1이 깨진다 → 둘 다 비운다
        df.loc[dup, ["kesa_no", "link_method"]] = [None, "dup"]
    return df


# ---------------------------------------------------------------- 이름이 바뀐 승강기 통합표
RENAME_COLS = ["station_no", "old_nm", "new_nm", "serial_no"]


def seen_range() -> dict[tuple[int, str], tuple[str, str]]:
    """(역번호, 승강기 이름) → (처음 관측 시각, 마지막 관측 시각). 가동현황 스냅샷 기준."""
    out: dict[tuple[int, str], tuple[str, str]] = {}
    for doc in load_snapshots("elevator_status"):
        ts = doc["collected_at"]
        for r in doc["rows"]:
            k = (int(r["STN_CD"]), r["ELVTR_NM"])
            first, _ = out.get(k, (ts, ts))
            out[k] = (first, ts)
    return out


def build_rename(link: pd.DataFrame, seen: dict, old: pd.DataFrame | None = None) -> pd.DataFrame:
    """같은 일련번호를 가진 이름들 → 마지막에 관측된 이름 하나(팀원 고장 정제 규칙 R1).
    두 이름이 같은 시각에 함께 관측됐거나 역이 다르면 이름 변경이 아니므로 묶지 않는다(dup으로 남는다).
    preprocess.py가 통합을 적용하면 elevator.csv에서 옛 이름이 사라지므로, 이전 표(old)의 행은 그대로 둔다."""
    rows = []
    cand = link[link.serial_no.notna() & link.serial_no.duplicated(keep=False)]
    for serial, g in cand.groupby("serial_no"):
        keys = [(int(r.station_no), r.elevator_nm) for r in g.itertuples()]
        if len({s for s, _ in keys}) > 1 or any(k not in seen for k in keys):
            continue
        keys.sort(key=lambda k: seen[k][1])
        if any(seen[a][1] >= seen[b][0] for a, b in pairwise(keys)):  # 관측 기간이 겹침
            continue
        rows += [{"station_no": s, "old_nm": nm, "new_nm": keys[-1][1], "serial_no": serial} for s, nm in keys[:-1]]
    df = pd.DataFrame(rows, columns=RENAME_COLS)
    if old is not None and len(old):
        df = pd.concat([old[RENAME_COLS], df]).drop_duplicates(["station_no", "old_nm"], keep="last")
    return df.sort_values(["station_no", "old_nm"]).reset_index(drop=True)


def main(argv: list[str]) -> None:
    es_path = Path(argv[argv.index("--es-csv") + 1]) if "--es-csv" in argv else ES_CSV
    st = pd.read_csv(CLEAN / "station.csv", encoding="utf-8-sig")
    by_name = {(r.line_no, norm_name(r.station_nm)): r.station_no for r in st.itertuples()}
    elevator = pd.read_csv(CLEAN / "elevator.csv", encoding="utf-8-sig")

    company, maker, spec = build_kesa(load_raw("elevator_kesa"))
    es_reg = build_es_registry(read_es_csv(es_path), by_name) if es_path.exists() else None
    if es_reg is None:
        print(f"에스컬레이터 설치현황 없음({es_path}) → ES는 연결하지 않음")
    link = build_link(elevator, es_reg, set(spec.kesa_no))
    rename_path = CLEAN / "elevator_rename.csv"
    old = pd.read_csv(rename_path, encoding="utf-8-sig", dtype={"serial_no": str}) if rename_path.exists() else None
    rename = build_rename(link, seen_range(), old)
    if (link.link_method == "dup").any():
        print(f"이름 통합 전 dup {int((link.link_method == 'dup').sum())}행 → preprocess.py를 다시 실행해 통합을 적용한다")

    outputs = {"maint_company": company, "manufacturer": maker, "elevator_spec": spec, "elevator_link": link,
               "elevator_rename": rename}
    if es_reg is not None:
        outputs["es_registry"] = es_reg
    for name, df in outputs.items():
        df.to_csv(CLEAN / f"{name}.csv", index=False, encoding="utf-8-sig")
        print(f"{name:15s} {len(df):>7,d} rows")

    print("\n연결 결과 (종류 × 방법, 공단 번호 있음)")
    summary = link.assign(has_kesa=link.kesa_no.notna()).groupby(["kind", "link_method", "has_kesa"]).size()
    print(summary.to_string())


if __name__ == "__main__":
    main(sys.argv[1:])
