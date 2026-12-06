-- 제약조건 위반 테스트: 아래 INSERT는 모두 거부되어야 한다(ERROR가 나와야 정상).
-- 실행: mysql --login-path=endb --default-character-set=utf8mb4 --force subway_access_db < 03_sql/05_constraint_tests.sql
-- 성공한 문장이 있어도 마지막 ROLLBACK으로 되돌린다.
USE subway_access_db;
START TRANSACTION;

-- T1 FK: 없는 역번호의 승하차
INSERT INTO ridership (station_no, ride_date, hour_slot, board_all, alight_all, board_senior, alight_senior)
VALUES (9999, '2025-01-01', 10, 10, 10, 1, 1);

-- T2 PK: 이미 있는 (역, 일자, 시간대) 중복
INSERT INTO ridership (station_no, ride_date, hour_slot, board_all, alight_all, board_senior, alight_senior)
VALUES (150, '2025-01-01', 10, 10, 10, 1, 1);

-- T3 CHECK: 노인 승차가 전체 승차보다 많음
INSERT INTO ridership (station_no, ride_date, hour_slot, board_all, alight_all, board_senior, alight_senior)
VALUES (150, '2026-01-01', 10, 10, 10, 50, 1);

-- T4 CHECK: 시간대 범위 밖(25)
INSERT INTO ridership (station_no, ride_date, hour_slot, board_all, alight_all, board_senior, alight_senior)
VALUES (150, '2026-01-01', 25, 10, 10, 1, 1);

-- T5 UNSIGNED: 음수 인원
INSERT INTO ridership (station_no, ride_date, hour_slot, board_all, alight_all, board_senior, alight_senior)
VALUES (150, '2026-01-02', 10, -1, 10, 0, 0);

-- T6 CHECK: 비가동 종료가 시작보다 이름
INSERT INTO outage (elevator_no, seq, status, start_at, end_at)
VALUES (1, 999, '보수중', '2026-11-17 10:00:00', '2026-11-17 09:00:00');

-- T7 CHECK: 승강기 종류는 EV·ES만
INSERT INTO elevator (station_no, kind, elevator_nm) VALUES (150, 'WL', '테스트 휠체어리프트');

-- T8 UNIQUE: 같은 역에 같은 이름의 승강기
INSERT INTO elevator (station_no, kind, elevator_nm)
SELECT station_no, kind, elevator_nm FROM elevator WHERE elevator_no = 1;

-- T9 CHECK: 출입구 폐쇄 종료일이 시작일보다 이름
INSERT INTO exit_closure (station_no, place, start_date, end_date, first_seen_at, last_seen_at)
VALUES (150, '테스트 출입구', '2026-12-01', '2026-11-01', NOW(), NOW());

-- T10 FK: 역사(complex)가 없는 역
INSERT INTO station (station_no, line_no, station_nm, complex_id) VALUES (9998, 1, '테스트역', 9998);

-- T11 CHECK: 노선 번호 범위 밖(9호선)
INSERT INTO line (line_no, line_nm) VALUES (9, '9호선');

-- T12 FK(NO ACTION): 부모(역) 삭제는 자식(승하차)이 있으면 거부
DELETE FROM station WHERE station_no = 150;

-- T13 CHECK: 시작 시각 확실성은 0 또는 1
INSERT INTO outage (elevator_no, seq, status, start_at, start_known)
VALUES (1, 998, '보수중', '2026-11-17 10:00:00', 2);

-- T14 FK: 군집 이름(cluster_type)이 없는 (회차, 군집 번호)의 결과 (기기 단위: 대상은 elevator_no)
INSERT INTO cluster_result (run_id, elevator_no, cluster_no) VALUES (9999, 1, 1);

-- T15 개체 무결성: 기본키에 NULL (05장 p.32)
INSERT INTO line (line_no, line_nm) VALUES (NULL, '테스트선');

-- T16 UNIQUE(대체키): 1호선의 이름을 2호선 이름으로 바꿈
UPDATE line l JOIN line m ON m.line_no = 2 SET l.line_nm = m.line_nm WHERE l.line_no = 1;

-- T17 UNIQUE(대체키): 같은 호선에 같은 역명
INSERT INTO station (station_no, line_no, station_nm, complex_id)
SELECT 9997, line_no, station_nm, complex_id FROM station WHERE station_no = 150;

-- T18 UNIQUE(대체키): 같은 승강기의 같은 시각 비가동 시작
INSERT INTO outage (elevator_no, seq, status, start_at)
SELECT elevator_no, 997, status, start_at FROM outage LIMIT 1;

-- T19 CHECK: 노인 하차가 전체 하차보다 많음
INSERT INTO ridership (station_no, ride_date, hour_slot, board_all, alight_all, board_senior, alight_senior)
VALUES (150, '2026-01-03', 10, 10, 10, 1, 50);

-- T20 PK: 같은 회차에 같은 입력 지표 두 번
INSERT INTO run_feature (run_id, feature_nm) SELECT run_id, feature_nm FROM run_feature LIMIT 1;

-- T22 FK(ver2): 없는 역번호의 2026 일별 이용
INSERT INTO ridership_daily (station_no, ride_date, board_all, alight_all) VALUES (9999, '2026-11-20', 10, 10);

-- T23 PK(ver2): 이미 있는 (역, 날짜) 중복
INSERT INTO ridership_daily (station_no, ride_date, board_all, alight_all)
SELECT station_no, ride_date, 1, 1 FROM ridership_daily LIMIT 1;

-- T24 개체 무결성(ver2): 기본키 ride_date에 NULL
INSERT INTO ridership_daily (station_no, ride_date, board_all, alight_all) VALUES (150, NULL, 10, 10);

-- T25 CHECK(ver2): 60대 + 70세 이상이 총인구보다 많음
INSERT INTO population_senior (base_ym, pop_total, pop_60s, pop_70plus) VALUES ('209901', 100, 60, 50);

-- T26 FK(12/7 기기 단위): 없는 유지관리업체 코드의 공단 제원 (maker_cd는 있는 값)
INSERT INTO elevator_spec (kesa_no, kind_nm, building_nm, status_nm, maint_cd, maker_cd)
SELECT 'ZZ00026', '테스트', '테스트', '테스트', 'NOMAINT99', MIN(maker_cd) FROM manufacturer;

-- T27 FK: 없는 제조업체 코드의 공단 제원 (maint_cd는 있는 값)
INSERT INTO elevator_spec (kesa_no, kind_nm, building_nm, status_nm, maint_cd, maker_cd)
SELECT 'ZZ00027', '테스트', '테스트', '테스트', MIN(maint_cd), 'NOMAKER99' FROM maint_company;

-- T28 CHECK: 설치일이 최초설치일보다 이름
INSERT INTO elevator_spec (kesa_no, kind_nm, building_nm, status_nm, maint_cd, maker_cd, first_install_date, install_date)
SELECT 'ZZ00028', '테스트', '테스트', '테스트', (SELECT MIN(maint_cd) FROM maint_company), MIN(maker_cd),
       '2020-01-01', '2019-01-01' FROM manufacturer;

-- T29 UNIQUE(대체키): 이미 다른 승강기가 쓰는 공단 고유번호 (1:1 관계를 DB가 강제)
INSERT INTO elevator (station_no, kind, elevator_nm, kesa_no)
SELECT station_no, kind, 'T29 테스트 승강기', kesa_no FROM elevator WHERE kesa_no IS NOT NULL LIMIT 1;

-- T30 FK: 공단 제원에 없는 고유번호를 가진 승강기
INSERT INTO elevator (station_no, kind, elevator_nm, kesa_no) VALUES (150, 'EV', 'T30 테스트 승강기', 'ZZ00030');

-- T31 CHECK: 에스컬레이터 방향은 상행·하행·상/하겸용만
INSERT INTO es_registry (serial_no, station_no, unit_no, direction, exit_no, from_side, from_floor, to_side, to_floor, base_date)
VALUES ('ZZ00031', 150, 250, '좌행', '내부', '지하', 'B1', '지하', 'B2', '2026-09-01');

-- T32 UNIQUE(대체키): 같은 역에 같은 호기 번호 (일련번호만 다름)
INSERT INTO es_registry (serial_no, station_no, unit_no, direction, exit_no, from_side, from_floor, to_side, to_floor, base_date)
SELECT 'ZZ00032', station_no, unit_no, direction, exit_no, from_side, from_floor, to_side, to_floor, base_date
FROM es_registry LIMIT 1;

-- T33 FK: 없는 승강기의 군집 결과. 군집 회차·이름은 이 트랜잭션 안에서만 만들고(ROLLBACK으로 사라진다),
--     실패 원인이 군집 이름이 아니라 승강기 번호임을 분명히 한다. 아래 T21도 같은 회차(@r)를 쓴다.
INSERT INTO cluster_run (run_at, k) VALUES (NOW(), 1);
SET @r = LAST_INSERT_ID();
INSERT INTO cluster_type (run_id, cluster_no, cluster_nm) VALUES (@r, 1, '테스트 군집');
INSERT INTO run_feature (run_id, feature_nm) VALUES (@r, '테스트 지표');
INSERT INTO cluster_result (run_id, elevator_no, cluster_no) VALUES (@r, 4294967295, 1);

-- T21 CASCADE 확인(오류가 아니라 결과 표로 확인): T33에서 만든 임시 분석 회차(@r)에 결과 1건을 넣고 회차를 지우면
--     자식 run_feature·cluster_type과 손자 cluster_result가 함께 지워져 0이 나와야 한다.
--     승강기(elevator)는 부모 쪽이라 지워지지 않아야 한다(elevator_left = 1).
INSERT INTO cluster_result (run_id, elevator_no, cluster_no) SELECT @r, MIN(elevator_no), 1 FROM elevator;
SELECT 'T21 전' AS test, (SELECT COUNT(*) FROM cluster_result WHERE run_id = @r) AS cluster_result_before;
DELETE FROM cluster_run WHERE run_id = @r;
SELECT 'T21' AS test,
       (SELECT COUNT(*) FROM run_feature WHERE run_id = @r)    AS run_feature_left,
       (SELECT COUNT(*) FROM cluster_type WHERE run_id = @r)   AS cluster_type_left,
       (SELECT COUNT(*) FROM cluster_result WHERE run_id = @r) AS cluster_result_left,
       (SELECT COUNT(*) FROM elevator WHERE elevator_no = (SELECT MIN(elevator_no) FROM elevator)) AS elevator_left;

ROLLBACK;
-- 잔여 행 점검: 테스트용 행이 하나도 남지 않아야 한다(모두 0)
SELECT 'residue' AS chk,
       (SELECT COUNT(*) FROM elevator_spec WHERE kesa_no LIKE 'ZZ%') AS spec,
       (SELECT COUNT(*) FROM elevator WHERE elevator_nm LIKE 'T__ 테스트%') AS elevator,
       (SELECT COUNT(*) FROM es_registry WHERE serial_no LIKE 'ZZ%') AS es_registry,
       (SELECT COUNT(*) FROM cluster_type WHERE cluster_nm = '테스트 군집') AS cluster_type;
SELECT 'done' AS constraint_tests;
