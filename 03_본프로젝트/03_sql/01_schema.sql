-- 고령 이용 수요와 승강기 운영 정보를 통합한 서울 지하철 이용 지원 시스템
-- 물리 스키마 (MySQL 8.0.46, utf8mb4)
-- 실행: mysql --login-path=endb < 03_sql/01_schema.sql
-- 제안서 표 5의 9개 릴레이션에서 출발해 실제 API 응답과 설계 변경(ver2·12/7 기기 단위)을 거쳐 테이블 20개가 되었다. 변경 이유는 02_설계/03_릴레이션스키마.md 참고.
-- 12/7 기기 단위 전환: 공단 기기 정보 4개(maint_company, manufacturer, elevator_spec, es_registry)를 더하고
--   elevator.kesa_no, cluster_result(기기 단위)를 바꿨다 → 테이블 20개. 결정: 03_본프로젝트/01_문서/1207_기기단위_구현범위_결정.md

DROP DATABASE IF EXISTS subway_access_db;
CREATE DATABASE subway_access_db DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE subway_access_db;

-- ① 노선
CREATE TABLE line (
    line_no   TINYINT UNSIGNED NOT NULL,
    line_nm   VARCHAR(10)      NOT NULL,
    PRIMARY KEY (line_no),
    UNIQUE KEY uk_line_nm (line_nm),               -- 대체키(07장 p.13)
    CONSTRAINT ck_line_no CHECK (line_no BETWEEN 1 AND 8)
);

-- ①-2 역사(驛舍): 같은 건물을 쓰는 호선별 역의 묶음.
--      환승역은 승하차·승강기가 한 호선 코드로만 기록되는 경우가 있어(충무로·청구 등) 분석은 역사 단위로 한다.
CREATE TABLE station_complex (
    complex_id  SMALLINT UNSIGNED NOT NULL COMMENT '묶음 안 가장 작은 역번호',
    complex_nm  VARCHAR(30)       NOT NULL,
    PRIMARY KEY (complex_id),
    UNIQUE KEY uk_complex_nm (complex_nm)          -- 대체키(07장 p.13)
);

-- ② 역 (호선별 역, 환승역은 호선마다 별도 행)
CREATE TABLE station (
    station_no     SMALLINT UNSIGNED NOT NULL COMMENT '역번호 = 역코드(STN_CD)의 정수값, 예: 서울역 1호선 150(0150), 방화 2511',
    fr_code        VARCHAR(10)       NULL COMMENT '외부코드(안내용 역 번호), 예: 서울역 133, 용답 211-1',
    line_no        TINYINT UNSIGNED  NOT NULL,
    station_nm     VARCHAR(30)       NOT NULL,
    lat            DECIMAL(9,6)      NULL,
    lng            DECIMAL(9,6)      NULL,
    platform_type  VARCHAR(10)       NULL COMMENT '승강장 형식(섬식·상대식 등)',
    floors         VARCHAR(10)       NULL COMMENT '역사 층수(예: B2)',
    built_year     SMALLINT UNSIGNED NULL,
    depth_m        DECIMAL(5,2)      NULL COMMENT '정거장 깊이(m). 음수 = 지상보다 높은 고가역(예: 뚝섬 -19.07). 수직 이동 부담은 ABS로 본다',
    complex_id     SMALLINT UNSIGNED NOT NULL,
    PRIMARY KEY (station_no),
    UNIQUE KEY uk_station_fr_code (fr_code),
    UNIQUE KEY uk_station_line_nm (line_no, station_nm),  -- 대체키: 같은 호선에 같은 역명은 하나
    KEY ix_station_line (line_no),
    KEY ix_station_complex (complex_id),
    CONSTRAINT fk_station_line FOREIGN KEY (line_no) REFERENCES line (line_no),
    CONSTRAINT fk_station_complex FOREIGN KEY (complex_id) REFERENCES station_complex (complex_id),
    CONSTRAINT ck_station_depth CHECK (depth_m IS NULL OR depth_m BETWEEN -50 AND 100)
);

-- ③ 환승 (환승 대상에 다른 운영기관 노선이 섞여 있어 대상은 노선명으로 둔다)
CREATE TABLE transfer (
    station_no    SMALLINT UNSIGNED NOT NULL,
    to_line       VARCHAR(20)       NOT NULL COMMENT '환승 노선(예: 4호선, 공항철도)',
    distance_m    SMALLINT UNSIGNED NULL,
    transfer_sec  SMALLINT UNSIGNED NULL,
    PRIMARY KEY (station_no, to_line),
    CONSTRAINT fk_transfer_station FOREIGN KEY (station_no) REFERENCES station (station_no)
);

-- ④-1 유지관리업체 (12/7 기기 단위 전환, 한국승강기안전공단 15151209)
--      공단 원본은 기기마다 업체 코드와 업체명을 함께 준다. kesa_no → maint_cd → maint_nm 이행적 함수 종속을
--      없애려고 분리한다(3NF, 09장 p.34-39). 업체 코드는 사업자·지점 단위라 이름 중복 가능성이 있어 UNIQUE를 두지 않는다.
CREATE TABLE maint_company (
    maint_cd  CHAR(9)      NOT NULL COMMENT '공단 유지관리업체 코드',
    maint_nm  VARCHAR(40)  NOT NULL COMMENT '유지관리업체명',
    PRIMARY KEY (maint_cd)
);

-- ④-2 제조사 (분리 이유는 ④-1과 같다). 98개 코드에 이름은 95종이라(같은 이름에 코드가 여럿인 이름 2개, 해당 코드 5개) 이름은 키가 아니다.
CREATE TABLE manufacturer (
    maker_cd  CHAR(9)      NOT NULL COMMENT '공단 제조업체 코드',
    maker_nm  VARCHAR(40)  NOT NULL COMMENT '제조업체명',
    PRIMARY KEY (maker_cd)
);

-- ④-3 공단 승강기 제원 (기기 1대 1행). ELEVATOR와 1:1이며 양쪽 모두 선택 참여다
--      (공단 목록에는 휠체어리프트 등 우리 수집 대상이 아닌 기기가 있고, 우리 승강기 중 일부는 공단 번호를 못 찾는다).
--      변환 규칙 4-1(08장 p.45-46)에 따라 별도 릴레이션으로 두고, 외래키는 ELEVATOR.kesa_no 한쪽에만 둔다.
CREATE TABLE elevator_spec (
    kesa_no            CHAR(7)      NOT NULL COMMENT '공단 고유번호(앞자리 0 보존, 7자리)',
    kind_nm            VARCHAR(20)  NOT NULL COMMENT '공단 기종명(에스컬레이터·장애인용·승객용 등)',
    building_nm        VARCHAR(40)  NOT NULL COMMENT '공단 건물명',
    install_place      VARCHAR(30)  NULL COMMENT '설치장소',
    first_install_date DATE         NULL COMMENT '최초설치일',
    install_date       DATE         NULL COMMENT '설치일',
    model              VARCHAR(30)  NULL COMMENT '모델명',
    rated_speed        VARCHAR(20)  NULL COMMENT '정격속도(단위 문자열 포함)',
    rated_cap          VARCHAR(20)  NULL COMMENT '적재인원(EV만)',
    status_nm          VARCHAR(30)  NOT NULL COMMENT '공단 운행상태',
    last_inspect_date  DATE         NULL COMMENT '최근 검사일',
    last_inspect_kind  VARCHAR(10)  NULL COMMENT '최근 검사종류(정기·정밀·수시·설치)',
    last_result        VARCHAR(20)  NULL COMMENT '최근 검사판정(합격·조건부합격·불합격 등)',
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

-- ④-4 서울교통공사 에스컬레이터 설치현황 (data.go.kr 15044260, 2026-09-01 기준). 상하행·근접 출입구로 대체 여유를 계산한다.
--      원본의 호선·역명은 station_no에 종속하므로(이행적 함수 종속) 두지 않는다. 일련번호 14개는 공단 목록에 없어
--      elevator_spec으로 외래키를 걸지 않는다.
CREATE TABLE es_registry (
    serial_no    CHAR(7)           NOT NULL COMMENT '승강기 일련번호(하이픈 제거, 앞자리 0 보존)',
    station_no   SMALLINT UNSIGNED NOT NULL,
    unit_no      TINYINT UNSIGNED  NOT NULL COMMENT '역 안 관리번호(호기)',
    direction    VARCHAR(10)       NOT NULL COMMENT '상행·하행·상/하겸용',
    exit_no      VARCHAR(20)       NOT NULL COMMENT '근접 출입구(예: 내부, 4번출구)',
    from_side    CHAR(2)           NOT NULL COMMENT '시작층 지상/지하',
    from_floor   VARCHAR(10)       NOT NULL,
    from_detail  VARCHAR(50)       NULL,
    to_side      CHAR(2)           NOT NULL COMMENT '종료층 지상/지하',
    to_floor     VARCHAR(10)       NOT NULL,
    to_detail    VARCHAR(50)       NULL,
    width_mm     SMALLINT UNSIGNED NULL COMMENT '형폭(mm)',
    base_date    DATE              NOT NULL COMMENT '데이터 기준일자',
    PRIMARY KEY (serial_no),
    UNIQUE KEY uk_es_reg_station_unit (station_no, unit_no),  -- 대체키: 역 안 호기 번호는 하나
    KEY ix_es_reg_station_exit (station_no, exit_no, direction),
    CONSTRAINT fk_es_reg_station FOREIGN KEY (station_no) REFERENCES station (station_no),
    CONSTRAINT ck_es_reg_dir CHECK (direction IN ('상행', '하행', '상/하겸용')),
    CONSTRAINT ck_es_reg_from_side CHECK (from_side IN ('지하', '지상')),
    CONSTRAINT ck_es_reg_to_side CHECK (to_side IN ('지하', '지상')),
    CONSTRAINT ck_es_reg_width CHECK (width_mm IS NULL OR width_mm BETWEEN 500 AND 2000)
);

-- ④ 승강기 (엘리베이터·에스컬레이터). 수집 중 이름이 바뀐 15대는 정제 단계에서 마지막 이름 하나로 합쳤다(팀원 규칙 R1).
CREATE TABLE elevator (
    elevator_no  INT UNSIGNED      NOT NULL AUTO_INCREMENT,
    station_no   SMALLINT UNSIGNED NOT NULL,
    kind         CHAR(2)           NOT NULL COMMENT 'EV 엘리베이터, ES 에스컬레이터',
    elevator_nm  VARCHAR(100)      NOT NULL COMMENT 'API 승강기명 (역 안에서 유일)',
    location     VARCHAR(100)      NULL COMMENT '설치 위치',
    section      VARCHAR(20)       NULL COMMENT '운행 구간(예: B1-1F)',
    fclt_no      VARCHAR(10)       NULL COMMENT 'OA-22740 시설번호 (엘리베이터만)',
    kesa_no      CHAR(7)           NULL COMMENT '공단 고유번호(1:1 선택 참여, 못 찾은 기기는 NULL)',
    PRIMARY KEY (elevator_no),
    UNIQUE KEY uk_elevator_name (station_no, elevator_nm),
    UNIQUE KEY uk_elevator_fclt (fclt_no),
    UNIQUE KEY uk_elevator_kesa (kesa_no),                -- 대체키: 1:1 관계를 DB가 강제한다(NULL은 여럿 허용)
    CONSTRAINT fk_elevator_station FOREIGN KEY (station_no) REFERENCES station (station_no),
    CONSTRAINT fk_elevator_spec FOREIGN KEY (kesa_no) REFERENCES elevator_spec (kesa_no),
    CONSTRAINT ck_elevator_kind CHECK (kind IN ('EV', 'ES'))
);

-- ⑤ 승강기 비가동 이력 (약한 개체: 승강기별 순번)
CREATE TABLE outage (
    elevator_no  INT UNSIGNED     NOT NULL,
    seq          SMALLINT UNSIGNED NOT NULL,
    status       VARCHAR(10)      NOT NULL COMMENT 'API 운행상태 값(예: 보수중)',
    start_at     DATETIME         NOT NULL COMMENT '비가동이 처음 관측된 수집 시각',
    end_at       DATETIME         NULL COMMENT '가동이 다시 관측된 수집 시각, 진행 중이면 NULL',
    start_known  TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '1 = 가동 관측 뒤 시작, 0 = 첫 관측에 이미 비가동(실제 시작 모름, 통계 제외)',
    PRIMARY KEY (elevator_no, seq),
    UNIQUE KEY uk_outage_start (elevator_no, start_at),  -- 대체키: 한 승강기의 같은 시각 비가동 시작은 하나
    KEY ix_outage_open (end_at),
    CONSTRAINT fk_outage_elevator FOREIGN KEY (elevator_no) REFERENCES elevator (elevator_no) ON DELETE CASCADE,
    CONSTRAINT ck_outage_period CHECK (end_at IS NULL OR end_at > start_at),
    CONSTRAINT ck_outage_start_known CHECK (start_known IN (0, 1))
);

-- ⑥ 승하차 (역·일자·시간대, 전체와 노인)
CREATE TABLE ridership (
    station_no     SMALLINT UNSIGNED NOT NULL,
    ride_date      DATE              NOT NULL,
    hour_slot      TINYINT UNSIGNED  NOT NULL COMMENT '5=06시 이전, 6~23=해당 시각부터 1시간, 24=24시 이후',
    board_all      INT UNSIGNED      NULL,
    alight_all     INT UNSIGNED      NULL,
    board_senior   INT UNSIGNED      NULL,
    alight_senior  INT UNSIGNED      NULL,
    PRIMARY KEY (station_no, ride_date, hour_slot),
    KEY ix_ridership_date (ride_date),
    CONSTRAINT fk_ridership_station FOREIGN KEY (station_no) REFERENCES station (station_no),
    CONSTRAINT ck_ridership_slot CHECK (hour_slot BETWEEN 5 AND 24),
    CONSTRAINT ck_ridership_senior CHECK (
        board_senior IS NULL OR board_all IS NULL OR board_senior <= board_all),
    CONSTRAINT ck_ridership_senior_alight CHECK (
        alight_senior IS NULL OR alight_all IS NULL OR alight_senior <= alight_all)
);

-- ⑦ 출입구 임시폐쇄
CREATE TABLE exit_closure (
    closure_id     INT UNSIGNED      NOT NULL AUTO_INCREMENT,
    station_no     SMALLINT UNSIGNED NOT NULL,
    place          VARCHAR(100)      NOT NULL,
    start_date     DATE              NOT NULL,
    end_date       DATE              NULL,
    reason         VARCHAR(100)      NULL,
    detour         VARCHAR(100)      NOT NULL DEFAULT '',
    first_seen_at  DATETIME          NOT NULL COMMENT 'API에서 처음 관측한 수집 시각',
    last_seen_at   DATETIME          NOT NULL COMMENT 'API에서 마지막으로 관측한 수집 시각',
    PRIMARY KEY (closure_id),
    UNIQUE KEY uk_closure (station_no, place, start_date, detour),
    CONSTRAINT fk_closure_station FOREIGN KEY (station_no) REFERENCES station (station_no),
    CONSTRAINT ck_closure_period CHECK (end_date IS NULL OR end_date >= start_date)
);

-- ⑧ 분석 회차와 결과 (군집 분석, 12/7부터 승강기 1대 단위)
CREATE TABLE cluster_run (
    run_id       SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
    run_at       DATETIME          NOT NULL,
    k            TINYINT UNSIGNED  NOT NULL COMMENT '군집 수',
    silhouette   DECIMAL(5,4)      NULL,
    data_until   DATETIME          NULL COMMENT '사용한 승강기 수집 자료의 마지막 시각',
    PRIMARY KEY (run_id)
);

-- 회차별 입력 지표: 한 회차에 지표가 여럿인 다중 값 속성이므로 별도 릴레이션으로 분리한다(변환 규칙 5, 08장 p.49 / 1NF, 09장 p.21)
CREATE TABLE run_feature (
    run_id      SMALLINT UNSIGNED NOT NULL,
    feature_nm  VARCHAR(30)       NOT NULL COMMENT '군집 입력 지표 이름(예: 노인 비중)',
    PRIMARY KEY (run_id, feature_nm),
    CONSTRAINT fk_feature_run FOREIGN KEY (run_id) REFERENCES cluster_run (run_id) ON DELETE CASCADE
);

-- 회차별 군집 이름: cluster_nm은 (run_id, cluster_no)에 종속하므로 결과와 분리한다(3NF)
CREATE TABLE cluster_type (
    run_id        SMALLINT UNSIGNED NOT NULL,
    cluster_no    TINYINT UNSIGNED  NOT NULL,
    cluster_nm    VARCHAR(40)       NOT NULL COMMENT '군집 해석 이름',
    PRIMARY KEY (run_id, cluster_no),
    CONSTRAINT fk_cluster_run FOREIGN KEY (run_id) REFERENCES cluster_run (run_id) ON DELETE CASCADE
);

-- 분류(군집유형 M : 승강기 N). 12/7 기기 단위 전환: 대상을 역사(complex_id)에서 승강기(elevator_no)로 바꿨다.
--   우선순위는 뷰 v_unit_priority의 정렬로만 구하므로 순위·점수 열은 저장하지 않는다.
CREATE TABLE cluster_result (
    run_id        SMALLINT UNSIGNED NOT NULL,
    elevator_no   INT UNSIGNED      NOT NULL,
    cluster_no    TINYINT UNSIGNED  NOT NULL,
    PRIMARY KEY (run_id, elevator_no),
    KEY ix_cluster_type (run_id, cluster_no),
    CONSTRAINT fk_cluster_type FOREIGN KEY (run_id, cluster_no) REFERENCES cluster_type (run_id, cluster_no)
        ON DELETE CASCADE,
    CONSTRAINT fk_cluster_elevator FOREIGN KEY (elevator_no) REFERENCES elevator (elevator_no) ON DELETE CASCADE
);

-- 집계 테이블(물리 설계상 성능용 파생 데이터): 역사 × 요일구분 × 시간대 평균 이용객.
-- RIDERSHIP 200만 행을 대시보드가 매번 집계하지 않도록 적재 후 한 번 계산해 둔다(05_코드/load_db.py가 다시 계산).
CREATE TABLE ridership_profile (
    complex_id     SMALLINT UNSIGNED NOT NULL,
    day_type       CHAR(2)           NOT NULL COMMENT '평일 또는 주말',
    hour_slot      TINYINT UNSIGNED  NOT NULL,
    avg_all        DECIMAL(9,1)      NULL COMMENT '하루 평균 승차+하차',
    avg_senior     DECIMAL(9,1)      NULL COMMENT '하루 평균 노인 승차+하차',
    n_days         SMALLINT UNSIGNED NOT NULL,
    PRIMARY KEY (complex_id, day_type, hour_slot),
    CONSTRAINT fk_profile_complex FOREIGN KEY (complex_id) REFERENCES station_complex (complex_id),
    CONSTRAINT ck_profile_day CHECK (day_type IN ('평일', '주말'))
);

-- ⑥-2 2026 일별 전체 승하차 (ver2, OA-12914). 시간대·노인 구분이 없는 자료다.
--      RIDERSHIP에 넣으면 기본키 열 hour_slot이 NULL이 되므로(기본키는 NULL 불가, 개체 무결성) 별도 릴레이션으로 둔다.
--      역 없이 존재할 수 없는 약한 개체: 소유 개체 키 station_no + 부분키 ride_date (변환 규칙 3-2, 08장 p.44)
CREATE TABLE ridership_daily (
    station_no  SMALLINT UNSIGNED NOT NULL,
    ride_date   DATE              NOT NULL,
    board_all   INT UNSIGNED      NULL,
    alight_all  INT UNSIGNED      NULL,
    PRIMARY KEY (station_no, ride_date),
    CONSTRAINT fk_daily_station FOREIGN KEY (station_no) REFERENCES station (station_no)
);

-- 서울 주민등록 인구 (ver2, 고령화 보정용, 행정안전부 15108072). 기준 연월마다 총인구와 60대·70세 이상 인구.
--      원천이 10세 단위라 65세 경계 값이 없다. 받은 값 그대로 저장하고, 65세 이상 근사(60대의 절반 + 70세 이상)와
--      비율은 뷰에서 계산한다(계산 가능한 값은 저장하지 않는다). 다른 릴레이션과 관계가 없는 독립 릴레이션
CREATE TABLE population_senior (
    base_ym     CHAR(6)       NOT NULL COMMENT '기준 연월 YYYYMM(월말 주민등록 기준)',
    pop_total   INT UNSIGNED  NOT NULL,
    pop_60s     INT UNSIGNED  NOT NULL COMMENT '만 60~69세',
    pop_70plus  INT UNSIGNED  NOT NULL COMMENT '만 70세 이상',
    PRIMARY KEY (base_ym),
    CONSTRAINT ck_pop_senior CHECK (pop_60s + pop_70plus <= pop_total)
);

-- ⑨ 적재 기록 (수집 스냅샷 1개 = 1행, 파일 적재 1회 = 1행)
CREATE TABLE load_log (
    load_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
    source     VARCHAR(30)  NOT NULL,
    run_at     DATETIME     NOT NULL COMMENT '수집 시각(스냅샷) 또는 적재 실행 시각',
    row_cnt    INT UNSIGNED NOT NULL DEFAULT 0,
    result     VARCHAR(10)  NOT NULL,
    message    VARCHAR(300) NULL,
    PRIMARY KEY (load_id),
    UNIQUE KEY uk_load (source, run_at),
    CONSTRAINT ck_load_result CHECK (result IN ('ok', 'error', 'skip'))
);
