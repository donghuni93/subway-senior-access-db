# Claude Code 구현 지시서: 기기 단위 정비 우선순위 전환 (2026-12-07)

> 근거 결정 문서: `03_본프로젝트/01_문서/1207_기기단위_구현범위_결정.md` (항목 ①~⑦ 확정).
> 본 문서는 Antigravity 설계 논의 결과를 바탕으로 Claude Code가 바로 구현·적재·검증할 수 있도록 작성한 작업 명세다.
> 모든 코드·문서 작성은 `CLAUDE.md` 및 `AGENTS.md` 규칙(원본 보호, `.env` 비열람, `ruff`, `pytest`, 추적표 갱신, `kb-design-reviewer` 독립 검토)을 따른다.

---

## 0. 사용자 확인이 반드시 필요한 단계 (사전 체크)

1. **원본 CSV 배치 (쓰기 금지 경로)**:
   - `es_install_20260901.csv`(data.go.kr 15044260)가 `03_본프로젝트/07_데이터/1a_원본_기준/D_승강기배경/`에 아직 없다.
   - 보호 경로이므로 Claude Code가 직접 쓰지 말고, 사용자가 직접 해당 경로에 복사했는지 확인(또는 dry-run 복사 스크립트 제공 후 사용자 실행)한 뒤 정제를 시작한다.
2. **운영 DB 스키마 재생성 (DROP + CREATE)**:
   - `03_본프로젝트/03_sql/01_schema.sql` 실행은 `subway_access_db`를 삭제 후 새로 만든다.
   - **반드시 사용자 확인을 받은 뒤에만 실행**하고, 실행 직후 `load_db.py` → `04_views.sql` → `02_checks.sql` → `05_constraint_tests.sql` 순서로 복구·검증한다.
3. **Git 커밋·Push**:
   - 사용자가 요청할 때만 현재 `main` 브랜치에 바로 커밋한다.

---

## 1. 변경 대상 파일 목록

### 1.1 SQL 및 DB 스키마
- `03_본프로젝트/03_sql/01_schema.sql` — 신규 4테이블 추가(총 20개), `elevator.kesa_no` 추가, `cluster_result` PK 기기 단위 개조
- `03_본프로젝트/03_sql/04_views.sql` — 신규 뷰 5개 추가(`v_outage_flagged`, `v_unit_outage`, `v_unit_impact`, `v_elevator_features`, `v_unit_priority`), 기존 `v_cluster_latest`·`v_priority` 갱신
- `03_본프로젝트/03_sql/03_queries.sql` — 기기 단위 Q1(기기·업체·연식·검사), Q2(기기 고장 × 이용 피해), Q3(기기 정비 우선순위 + 역사 보조), 부록(기기 군집) 갱신
- `03_본프로젝트/03_sql/02_checks.sql` — 신규 4테이블·`elevator.kesa_no`·`cluster_result` 고아 행, `es_registry` 매칭, `v_outage_flagged` 정합성 점검 추가
- `03_본프로젝트/03_sql/05_constraint_tests.sql` — T26~T33 제약 위반 테스트 추가

### 1.2 Python 파이프라인·분석·화면
- `03_본프로젝트/05_코드/preprocess.py` — 이름 바뀐 승강기 15쌍을 최신 이름으로 1대 1행 통합(결정 ⑤-A), `elevator.csv`에 `kesa_no` 포함(또는 `preprocess_spec.py`와 연동해 통합 매핑 적용), `--live` 실행 시에도 동일 치환 규칙 유지
- `03_본프로젝트/05_코드/preprocess_spec.py` — 15쌍 통합 후 `dup` 해소 확인, `es_registry.csv`에서 `line_no`·`station_nm`을 적재 시 제외(또는 CSV 열 정리)
- `03_본프로젝트/05_코드/load_db.py` — 적재 순서에 `maint_company` → `manufacturer` → `elevator_spec` → `es_registry` → `elevator`(kesa_no 포함) 반영, `--live` 호환 유지
- `03_본프로젝트/05_코드/db.py` — 신규 뷰 조회 함수 추가(기기 Q1~Q3, 업체×연식, 기기 군집 최신 회차)
- `03_본프로젝트/05_코드/analysis.py` — 입력을 `v_elevator_features`(연식·검사 판정·고장 횟수·고장 일수)로 전환, `cluster_result(run_id, elevator_no, cluster_no)` 삽입 SQL 갱신(옛 `priority_rank`·`priority_score` 제거)
- `03_본프로젝트/05_코드/visualize.py` — 기기 단위 분석 결과 그림 갱신
- `03_본프로젝트/05_코드/app.py` — 역 관리자 화면을 팀 노션 기획 흐름(업체×연식 현황, 기기 위험군, 기기 정비 우선순위 표 + 필터)으로 개편, 교통약자·데이터 현황 화면 유지
- `03_본프로젝트/05_코드/draw_erd.py`, `05_코드/draw_er_chen.py` — 20개 테이블 ERD 및 개념적 E-R(첸 표기) 재생성

### 1.3 테스트 및 설계 문서
- `03_본프로젝트/06_테스트/` — 기존 테스트(`test_app.py`, `test_ver2.py`, `test_preprocess_spec.py`, `test_preprocess_outage.py` 등) 갱신 + **`v_outage_flagged` vs `outage_flagged.csv` 행 단위 100% 일치 테스트** 및 기기 우선순위·15쌍 통합 테스트 추가
- `03_본프로젝트/02_설계/01_요구사항명세서.md` ~ `06_테스트.md` — 기기 단위 요구사항·ER·릴레이션(20개)·정규화(BCNF/3NF)·물리 스키마·테스트 갱신
- `03_본프로젝트/02_설계/07_설계근거_추적표.md` — 변환 규칙 4(1-17행), 신규 테이블·키·FK·CHECK·3NF·뷰 항목 추가, 8절 미해결 18번 해결 처리
- `03_본프로젝트/01_문서/진행기록.md`, `01_문서/현재_상태.md` — 변경 내역 및 20개 테이블 기준 갱신
- `uv run python 03_본프로젝트/05_코드/build_guide_html.py` — 문서 갱신 후 읽기 가이드 재생성

---

## 2. 테이블 정의 초안 (`03_sql/01_schema.sql`)

> 기존 16개 테이블 중 14개는 구조 불변. 신규 4개 추가 + 기존 2개(`elevator`, `cluster_result`) 수정 → **총 20개 테이블**.
> 모든 열 길이와 도메인은 2026-12-07 기준 `07_데이터/2_정제/*.csv` 실측값으로 검증하였다.

### 2.1 신규 테이블 4개

#### (1) `maint_company` — 유지보수업체 (3NF 분리, 27행)
```sql
CREATE TABLE maint_company (
    maint_cd  CHAR(9)      NOT NULL COMMENT '공단 유지관리업체 코드 (9자리)',
    maint_nm  VARCHAR(40)  NOT NULL COMMENT '유지관리업체명',
    PRIMARY KEY (maint_cd)
);
```
- **설계 주의**: 업체 코드는 사업자/지점 단위로 부여되므로 `maint_nm`에 `UNIQUE`를 걸지 않는다(`manufacturer`와 일관).
- **정규형**: 결정자는 `maint_cd`뿐 → BCNF.

#### (2) `manufacturer` — 제조사 (3NF 분리, 98행)
```sql
CREATE TABLE manufacturer (
    maker_cd  CHAR(9)      NOT NULL COMMENT '공단 제조업체 코드 (9자리)',
    maker_nm  VARCHAR(40)  NOT NULL COMMENT '제조업체명',
    PRIMARY KEY (maker_cd)
);
```
- **설계 주의**: 실측 결과 98행 중 `maker_nm` 고유값이 95종(동명 코드 3쌍 존재)이므로 **`maker_nm`에 `UNIQUE`를 선언하면 안 된다.**
- **정규형**: 결정자는 `maker_cd`뿐 → BCNF.

#### (3) `elevator_spec` — 공단 승강기 제원 (1:1 분리, 2,824행)
```sql
CREATE TABLE elevator_spec (
    kesa_no            CHAR(7)      NOT NULL COMMENT '승강기안전공단 고유번호(앞자리 0 보존, 7자리)',
    kind_nm            VARCHAR(20)  NOT NULL COMMENT '공단 기종명(에스컬레이터·장애인용·승객용 등)',
    building_nm        VARCHAR(40)  NOT NULL COMMENT '공단 건물명',
    install_place      VARCHAR(30)  NULL     COMMENT '설치장소',
    first_install_date DATE         NULL     COMMENT '최초설치일',
    install_date       DATE         NULL     COMMENT '설치일',
    model              VARCHAR(30)  NULL     COMMENT '모델명',
    rated_speed        VARCHAR(20)  NULL     COMMENT '정격속도(단위 문자열 포함)',
    rated_cap          VARCHAR(20)  NULL     COMMENT '적재인원(EV만, ES는 NULL)',
    status_nm          VARCHAR(30)  NOT NULL COMMENT '공단 운행상태(운행중·운행중지 등)',
    last_inspect_date  DATE         NULL     COMMENT '최근 검사일',
    last_inspect_kind  VARCHAR(10)  NULL     COMMENT '최근 검사종류(정기·정밀·수시·설치)',
    last_result        VARCHAR(20)  NULL     COMMENT '최근 검사판정(합격·조건부합격·불합격 등)',
    maint_cd           CHAR(9)      NOT NULL,
    maker_cd           CHAR(9)      NOT NULL,
    PRIMARY KEY (kesa_no),
    KEY ix_spec_maint (maint_cd),
    KEY ix_spec_maker (maker_cd),
    CONSTRAINT fk_spec_maint FOREIGN KEY (maint_cd) REFERENCES maint_company (maint_cd),
    CONSTRAINT fk_spec_maker FOREIGN KEY (maker_cd) REFERENCES manufacturer (maker_cd),
    CONSTRAINT ck_spec_install_dates CHECK (
        first_install_date IS NULL OR install_date IS NULL OR install_date >= first_install_date)
);
```
- **참조 옵션**: `maint_company`·`manufacturer`는 기준 정보이므로 `ON DELETE` 미지정(NO ACTION — 추적표 2-17/2-18 기준 일관).
- **CHECK 검증**: 실측 `install_date < first_install_date` = 0건.
- **정규형**: `maint_cd`·`maker_cd`의 이름 이행 종속을 제거했으므로 결정자는 `kesa_no`뿐 → BCNF.

#### (4) `es_registry` — 서울교통공사 에스컬레이터 설치현황 (1,881행)
```sql
CREATE TABLE es_registry (
    serial_no    CHAR(7)           NOT NULL COMMENT '승강기 일련번호(하이픈 제거 7자리, 앞자리 0 보존)',
    station_no   SMALLINT UNSIGNED NOT NULL,
    unit_no      TINYINT UNSIGNED  NOT NULL COMMENT '역 안 관리번호(호기)',
    direction    VARCHAR(10)       NOT NULL COMMENT '상행·하행·상/하겸용',
    exit_no      VARCHAR(20)       NOT NULL COMMENT '근접 출입구(예: 내부, 4번출구)',
    from_side    CHAR(2)           NOT NULL COMMENT '시작층 지상/지하',
    from_floor   VARCHAR(10)       NOT NULL COMMENT '시작층',
    from_detail  VARCHAR(50)       NULL     COMMENT '시작층 상세위치',
    to_side      CHAR(2)           NOT NULL COMMENT '종료층 지상/지하',
    to_floor     VARCHAR(10)       NOT NULL COMMENT '종료층',
    to_detail    VARCHAR(50)       NULL     COMMENT '종료층 상세위치',
    width_mm     SMALLINT UNSIGNED NULL     COMMENT '형폭(mm: 800·1000·1200)',
    base_date    DATE              NOT NULL COMMENT '데이터 기준일자',
    PRIMARY KEY (serial_no),
    UNIQUE KEY uk_es_reg_station_unit (station_no, unit_no),
    KEY ix_es_reg_station_exit (station_no, exit_no, direction),
    CONSTRAINT fk_es_reg_station FOREIGN KEY (station_no) REFERENCES station (station_no),
    CONSTRAINT ck_es_reg_dir CHECK (direction IN ('상행', '하행', '상/하겸용')),
    CONSTRAINT ck_es_reg_from_side CHECK (from_side IN ('지하', '지상')),
    CONSTRAINT ck_es_reg_to_side CHECK (to_side IN ('지하', '지상')),
    CONSTRAINT ck_es_reg_width CHECK (width_mm IS NULL OR width_mm BETWEEN 500 AND 2000)
);
```
- **설계 주의**:
  - 원본 CSV의 `line_no`, `station_nm`은 `station_no`에 종속(3NF 위반)하므로 **테이블에 넣지 않는다.**
  - `serial_no` 1,881건 중 14건(암사역사공원 등)이 공단 목록(`elevator_spec`)에 없으므로 `serial_no`에 `elevator_spec`로의 FK는 걸지 않는다.
  - `fk_es_reg_station`은 부모가 역(기준 정보)이므로 `ON DELETE` 미지정(NO ACTION).
- **정규형**: 후보키는 `serial_no`와 `(station_no, unit_no)`. 결정자 모두 후보키 → BCNF.

### 2.2 기존 테이블 수정 2개

#### (1) `elevator` — `kesa_no` 열·UNIQUE·FK 추가 (결정 ④-2A, ⑤-A)
- 추가 열: `kesa_no CHAR(7) NULL COMMENT '공단 고유번호(1:1 선택 참여, 매칭 불가 기기는 NULL)'`
- 추가 제약:
  - `UNIQUE KEY uk_elevator_kesa (kesa_no)` — 1:1 관계 강제(대체키, NULL 여러 개 허용)
  - `CONSTRAINT fk_elevator_spec FOREIGN KEY (kesa_no) REFERENCES elevator_spec (kesa_no)` — 부모(`elevator_spec`)는 공단 기준 정보이므로 `ON DELETE` 미지정(NO ACTION)
- **정제 규칙 (결정 ⑤-A)**: `preprocess.py`에서 같은 `serial_no`/`kesa_no`를 공유하는 이름 변경 15쌍(30행)을 **가장 최근 스냅샷에 등장한 이름 1행**으로 통합한다(`elevator` 2,766→2,751행). 옛 이름이 이전 스냅샷이나 향후 스냅샷에 나타나도 최신 이름으로 정규화해 `outage` 구간을 잇는다.
- **DDL 생성 순서**: `elevator`가 `elevator_spec`을 참조하므로 `01_schema.sql`에서 `maint_company` → `manufacturer` → `elevator_spec`을 `elevator` **앞에** 정의한다.

#### (2) `cluster_result` — 기기 단위 개조 (결정 ⑥-A)
```sql
CREATE TABLE cluster_result (
    run_id       SMALLINT UNSIGNED NOT NULL,
    elevator_no  INT UNSIGNED      NOT NULL,
    cluster_no   TINYINT UNSIGNED  NOT NULL,
    PRIMARY KEY (run_id, elevator_no),
    KEY ix_cluster_type (run_id, cluster_no),
    CONSTRAINT fk_cluster_type FOREIGN KEY (run_id, cluster_no) REFERENCES cluster_type (run_id, cluster_no)
        ON DELETE CASCADE,
    CONSTRAINT fk_cluster_elevator FOREIGN KEY (elevator_no) REFERENCES elevator (elevator_no)
        ON DELETE CASCADE
);
```
- **변경점**: `complex_id` → `elevator_no`, 옛 역사 가중합용 `priority_rank`·`priority_score` 제거(파생 순위는 뷰 `v_unit_priority`의 정렬로만 산출).
- **참조 옵션**: `fk_cluster_elevator`는 승강기 철거 시 종속 결과 삭제가 정상 운영 작업이므로 `ON DELETE CASCADE` (기존 `fk_outage_elevator`와 동일 기준, 추적표 2-18행).
- **정규형**: `(run_id, elevator_no) → cluster_no`, 결정자는 기본키뿐 → BCNF.

---

## 3. 뷰 정의 초안 (`03_sql/04_views.sql`)

> 기존 뷰 중 `v_collect_period`, `v_collect_gap`, `v_station`, `v_elevator_now`, `v_outage`, `v_complex_demand`, `v_closure_now`, `v_ev_cut`, `v_senior_ratio`, `v_aging_factor`, `v_senior_est_hour`, `v_senior_est_daily`는 유지한다.

### 3.1 신규 뷰 5개

1. **`v_outage_flagged`** (결정 ②-A, ③-A, ⑦-A)
   - **한 행의 의미**: `outage` 1건 + 팀원 정제 규칙 R1~R6 판정 표시.
   - **기반**: `v_outage` + `v_collect_period` + `v_collect_gap` + `load_log`(`source='elevator_status' AND result='ok'`).
   - **주요 열**:
     - `v_outage` 기본 열 + `e.kesa_no`
     - `f_pre_existing`: `o.start_at = p.first_at` (0/1)
     - `f_start_gap`: `o.start_known = 0 AND o.start_at <> p.first_at` (0/1)
     - `f_end_gap`: `o.end_at IN (SELECT run_at FROM v_collect_gap)` (0/1)
     - `f_batch_end`: `o.end_at IN (SELECT end_at FROM outage WHERE end_at IS NOT NULL GROUP BY end_at HAVING COUNT(*) >= 40)` (0/1)
     - `f_long_term`: `TIMESTAMPDIFF(SECOND, o.start_at, COALESCE(o.end_at, p.last_at)) / 3600 >= 168` (0/1)
     - `f_single_obs`: `o.end_at IS NOT NULL AND o.end_at = next_snap` (`load_log`의 `LEAD(run_at) OVER (ORDER BY run_at)`로 계산, 0/1)
     - `use_for_count`: `f_pre_existing = 0` (고장 횟수·고장 일수 집계 포함 여부)
     - `use_for_timing`: `o.start_known = 1` (시작 시간대·Q2 피해 집계 포함 여부)
     - `dur_h`: `ROUND(TIMESTAMPDIFF(SECOND, o.start_at, COALESCE(o.end_at, p.last_at)) / 3600, 2)`
     - `dur_bound`: `'정확'` / `'하한'` / `'상한'` / `'불확실'` (`preprocess_outage.py` 105~110행과 동일 논리)

2. **`v_unit_outage`** (Q1: 무엇이 자주 멈추나 — 기기 1대 1행)
   - **한 행의 의미**: `elevator` 1대별 공단 제원·업체·제조사·고장 횟수·고장 일수.
   - **기반**: `elevator` JOIN `v_station` LEFT JOIN `elevator_spec` LEFT JOIN `maint_company` LEFT JOIN `manufacturer` LEFT JOIN `v_outage_flagged` (GROUP BY `elevator_no`).
   - **주요 열**: `elevator_no`, `kesa_no`, `kind`, `elevator_nm`, `station_no`, `station_nm`, `line_no`, `complex_id`, `complex_nm`, `install_date`, `age_years`(수집 기준 연식, 유도 계산), `last_inspect_date`, `last_result`, `maint_cd`, `maint_nm`, `maker_cd`, `maker_nm`, `n_outage`(`SUM(use_for_count)`), `n_outage_days`(`COUNT(DISTINCT IF(use_for_count=1, DATE(start_at), NULL))`), `n_outage_timing`(`SUM(use_for_timing)`), `n_long_term`(`SUM(f_long_term)`), `is_down_now`(`MAX(ongoing)`), `exact_dur_avg_h`(`AVG(IF(dur_bound='정확', dur_h, NULL))`, 참고치).

3. **`v_unit_impact`** (Q2: 멈추면 누가 얼마나 피해를 보나 — 기기 1대 1행)
   - **한 행의 의미**: 각 기기의 고장 시작 시각(`use_for_timing = 1`)과 해당 역사·날짜·시간대 이용객을 조인한 관측 피해 규모.
   - **기반**: `v_outage_flagged`(WHERE `use_for_timing = 1`) + `v_senior_est_hour`(2026 고령 추정, EV용) + 2026 시간대 전체 이용(또는 `ridership_profile` 기반 시간대 전체 이용, ES용).
   - **피해 계산 규칙**:
     - **EV**: 고장 시작 시각(`DATE(start_at)`, `HOUR(start_at)` — 0~4시는 5, 24시는 24로 클램핑)의 **2026 추정 고령 이용객(`v_senior_est_hour.est_senior`)** 합계 및 1건당 평균. (`ridership_daily`가 11/28까지만 있거나 최신일이 비어 있는 날은 `ridership_profile.avg_senior × 최신 고령화 배율`로 폴백 처리하고 폴백 여부를 주석·테스트로 명시한다.)
     - **ES**: 같은 방식의 **전체 이용객** 합계 및 1건당 평균(`ridership_daily` × 2025 시간대 비율, 미수집 일자는 `ridership_profile.avg_all` 폴백).
     - 함께 노출할 배경 열: `avg_day_target`(평일 기준 해당 역사의 일평균 대상 이용객 — EV는 고령, ES는 전체).

4. **`v_elevator_features`** (기기 단위 군집 입력용 평탄화 뷰 — 기기 1대 1행)
   - **한 행의 의미**: `analysis.py`가 K-평균 위험군 분류에 사용하는 기기 1대당 입력 지표 표(공단 제원이 연결된 기기 대상).
   - **기반**: `v_unit_outage`.
   - **주요 열**: `elevator_no`, `kesa_no`, `kind`, `complex_id`, `complex_nm`, `age_years`(연식), `inspect_issue`(검사 판정이 `'합격'` 외 조건부합격·불합격 등인지 0/1 또는 순서 점수), `n_outage`(고장 횟수), `n_outage_days`(고장 일수).

5. **`v_unit_priority`** (Q3: 어디부터 고치나 — 기기 1대 1행 정비 우선순위)
   - **한 행의 의미**: 기기 1대별 고장(Q1) × 피해(Q2) × 대체 여유 × 최신 위험군(`v_cluster_latest`)을 통합한 정비 우선순위 표.
   - **기반**: `v_unit_outage` LEFT JOIN `v_unit_impact` LEFT JOIN `es_registry`(`e.kesa_no = es.serial_no`) LEFT JOIN `v_cluster_latest` + 대체 여유 서브쿼리.
   - **대체 여유 계산**:
     - **EV**: 같은 역사(`complex_id`)의 전체 EV 대수 - 1 (`n_alt_ev`). `n_alt_ev = 0`이면 단일 장애점(대체 불가).
     - **ES**: `es_registry` 연결 시 같은 역(`station_no`)·같은 출입구(`exit_no`)·같은 방향(`direction`)의 다른 ES 대수 (`n_alt_es`). `es_registry` 미연결 시 NULL(역사 전체 ES 대수를 보조 열로 병기).
   - **우선순위 등급·정렬(SQL 중심, 파생 순번 비저장)**:
     - 등급 예시(명확한 규칙, `CASE`는 `[강의 범위 밖: 모델 일반 지식]`):
       - `1`: 대체 불가(`n_alt = 0`)이면서 고장 발생(`n_outage > 0`) 또는 현재 멈춤
       - `2`: 고장 다발(`n_outage >= 3` 또는 `n_long_term > 0`)
       - `3`: 고장 1~2회 발생
       - `4`: 고장 0회이나 대체 불가(`n_alt = 0`) 또는 노후(20년 이상)·조건부합격
       - `5`: 그 외
     - 정렬 기준(`03_queries.sql`): `priority_grade ASC, n_outage DESC, n_outage_days DESC, est_impact_sum DESC`.
     - 군집 결과(`cluster_no`, `cluster_nm`)는 함께 조인해 참고 위험군으로 보여 준다(실루엣이 낮아도 SQL 우선순위 정렬이 흔들리지 않도록 분리).

### 3.2 기존 뷰 갱신 2개
- **`v_cluster_latest`**: `cluster_result`가 `elevator_no` 기준이 되므로 `elevator`·`v_station`과 조인해 기기 단위 최신 군집 결과를 반환한다.
- **`v_priority`** (역사 단위 보조 뷰): 기존 5등급 구조와 `v_ev_cut`은 유지하되, **12/6 분석에서 신뢰 불가로 판명된 "관측 비가동 시간(`ev_hours_per_ev`)" 대신 `v_outage_flagged`(`use_for_count = 1`) 기반 "EV 1대당 고장 횟수·고장 일수"**로 정렬 기준을 보정한다.

---

## 4. 완료 기준 (Acceptance Criteria)

1. **무결성 점검 (`03_sql/02_checks.sql`)**: 신규 점검 포함 **모든 항목 0행**.
   - 추가 점검: `elevator_spec` 고아 행(`maint_cd`, `maker_cd`), `elevator.kesa_no` 고아 행, `es_registry.station_no` 고아 행, `cluster_result.elevator_no` 고아 행, 15쌍 통합 후 `elevator` 내 중복 `kesa_no` 0건, `v_outage_flagged`와 `outage` 행 수 일치.
2. **제약 위반 테스트 (`03_sql/05_constraint_tests.sql`)**: 기존 T1~T25 + 신규 **T26~T33** 모두 기대 오류로 거부(또는 CASCADE 동작 확인 후 ROLLBACK).
   - T26: `elevator_spec`에 없는 `maint_cd` 삽입 → ERROR 1452
   - T27: `elevator_spec`에 없는 `maker_cd` 삽입 → ERROR 1452
   - T28: `elevator_spec`에 `install_date < first_install_date` 삽입 → ERROR 3819
   - T29: `elevator`에 중복 `kesa_no` 삽입 (`uk_elevator_kesa`) → ERROR 1062
   - T30: `elevator`에 없는 `kesa_no` 삽입 (`fk_elevator_spec`) → ERROR 1452
   - T31: `es_registry`에 잘못된 `direction` 삽입 (`ck_es_reg_dir`) → ERROR 3819
   - T32: `es_registry`에 같은 `(station_no, unit_no)` 중복 삽입 → ERROR 1062
   - T33: `cluster_result`에 없는 `elevator_no` 삽입 → ERROR 1452
3. **자동 테스트 및 린트**:
   - `uv run pytest 03_본프로젝트/06_테스트` 전체 통과 (신규 테스트 포함):
     - **`v_outage_flagged` 뷰 출력과 `preprocess_outage.py`가 만든 `outage_flagged.csv`의 6개 플래그(`f_*`)·`dur_bound`·집계 대상 건수가 100% 일치하는지 검증** (단, 15쌍 통합에 따른 `unit_id`/`elevator_nm` 정규화 차이는 일치 조건에 반영).
     - `v_unit_priority` 대체 여유·등급 규칙 검증, 기기 단위 `analysis.py` 실행 검증.
   - `uv run ruff check 03_본프로젝트` 통과 (0 errors).
4. **손계산 대조 예시 (구현 후 실제 DB 질의 결과와 대조해 `06_테스트.md`에 기록)**:
   - **예시 1 (ES, 2-A 모수 차이 검증)**: `kesa_no = '1808585'` (홍대입구 239, `승강기)에스컬레이터-홍대입구 1번출구 5호기`) — 12/3~12/6 정제 기준 `use_for_count=1` 고장 **14건 / 12일**, `use_for_timing=1` **11건**(`f_start_gap` 3건 제외). `v_unit_outage`와 `v_unit_impact`에서 각각 14·12·11이 정확히 일치하고, `es_registry`의 출입구·방향 대체 여유가 수작업 계산과 맞는지 확인한다.
   - **예시 2 (EV)**: `kesa_no = '2116587'` (단대오거리 2824, `승강기)엘리베이터-단대오거리 내부 2호기`) — 정제 기준 `use_for_count=1` 고장 **5건 / 4일**, `use_for_timing=1` **4건**. `v_unit_impact`의 2026 고령 추정 피해 합계와 역사 내 EV 대체 여유(`n_alt_ev`)를 손계산과 대조한다.
   - **예시 3 (이름 변경 15쌍 통합 검증)**: 남위례역(`station_no = 2828`)의 `ELEVATOR` EV 대수가 통합 전 6대 → 통합 후 **3대**인지, 이수(7) 13호기(`kesa_no = '1804186'`)가 1행으로 통합되고 고장 3건이 모두 보존되는지 확인한다.
5. **문서·추적표·독립 검토**:
   - `02_설계/01~07` 문서, `ERD.png`(20개 테이블), `ER_개념_첸표기.png`, `01_문서/진행기록.md` 갱신 완료.
   - 별도 읽기 전용 에이전트(`kb-design-reviewer`)로 강의 원문 대조 및 설계 검토를 수행해 높음 등급 0건 확인.
   - `uv run python 03_본프로젝트/05_코드/build_guide_html.py` 실행으로 읽기 가이드 최신화.
