-- ============================================================================
-- MySQL Workbench 무결성 제약 위반 테스트 대표 5종 (보고서 2.5 테스트 증빙용)
-- 사용법:
--   1) 아래 1~5번 문장에 차례로 커서를 두고 Ctrl+Enter를 5번 누른다.
--   2) 하단 Action Output 창에 빨간 [X] Error Code 5줄이 모두 뜨면 캡처!
--      저장 경로: @Workbench/wb_constraint_errors.png
--   3) 모든 문장이 DB 제약으로 거부되므로 실제 데이터는 변경되지 않는다(안전용 ROLLBACK 포함).
-- ============================================================================

USE subway_access_db;
START TRANSACTION;

-- [1] 개체 무결성 (PK NULL 거부 -> Error 1048)
INSERT INTO line (line_no, line_nm) VALUES (NULL, '테스트선');

-- [2] UNIQUE 대체키 (1:1 관계 강제: 이미 연결된 kesa_no 중복 -> Error 1062)
INSERT INTO elevator (station_no, kind, elevator_nm, kesa_no)
SELECT station_no, kind, 'T29 테스트 승강기', kesa_no
FROM elevator WHERE kesa_no IS NOT NULL LIMIT 1;

-- [3] 참조 무결성 ON DELETE NO ACTION (자식이 있는 부모 역 삭제 거부 -> Error 1451)
DELETE FROM station WHERE station_no = 150;

-- [4] 참조 무결성 FK (공단 제원에 없는 kesa_no 삽입 거부 -> Error 1452)
INSERT INTO elevator (station_no, kind, elevator_nm, kesa_no)
VALUES (150, 'EV', 'T30 테스트 승강기', 'ZZ00030');

-- [5] 도메인·CHECK 무결성 (노인 승차 > 전체 승차 거부 -> Error 3819)
INSERT INTO ridership (station_no, ride_date, hour_slot, board_all, alight_all, board_senior, alight_senior)
VALUES (150, '2026-01-01', 10, 10, 10, 50, 1);

ROLLBACK;
