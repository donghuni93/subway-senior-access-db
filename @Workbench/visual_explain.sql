-- ============================================================================
-- MySQL Workbench Visual Explain 캡처용 SQL (2026-12-08)
-- 사용법:
--   1) 각 쿼리 안에 커서를 두고 [번개+돋보기 아이콘] (Explain Current Statement, Ctrl+Alt+X) 클릭
--   2) 결과 창 우측 [Execution Plan] -> [Visual Explain] 화면을 캡처해 지정 경로에 저장
-- ============================================================================

USE subway_access_db;

-- ----------------------------------------------------------------------------
-- [캡처 3-A] 199만 행 원천 테이블(ridership) 복합 PK 범위 탐색
-- 저장 경로: 03_본프로젝트/04_결과/그림/wb_explain_ridership.png
-- 기대 결과: type = range, key = PRIMARY, rows ≈ 13,828, Using temporary
-- ----------------------------------------------------------------------------
SELECT station_no, hour_slot, AVG(board_senior + alight_senior) AS avg_senior
FROM ridership
WHERE station_no = 239
  AND ride_date BETWEEN '2025-01-01' AND '2025-12-31'
GROUP BY station_no, hour_slot;


-- ----------------------------------------------------------------------------
-- [캡처 3-B] 9,620행 성능용 집계 테이블(ridership_profile) PK 바로 조회
-- 저장 경로: 03_본프로젝트/04_결과/그림/wb_explain_profile.png
-- 기대 결과: type = ref, key = PRIMARY, rows = 20 (임시 테이블 없음)
-- ----------------------------------------------------------------------------
SELECT complex_id, hour_slot, avg_senior
FROM ridership_profile
WHERE complex_id = 239
  AND day_type = '평일';


-- ----------------------------------------------------------------------------
-- [캡처 4] Q3 핵심 우선순위 뷰(v_unit_priority) 다중 뷰 확장·조인 실행 계획
-- 저장 경로: 03_본프로젝트/04_결과/그림/wb_explain_unit_priority.png
-- 팁: 그래프가 크면 왼쪽 위 줌 슬라이더/Fit to Window 버튼으로 전체가 보이게 맞춘 뒤 캡처
-- ----------------------------------------------------------------------------
SELECT grade, complex_nm, elevator_nm, n_outage, n_outage_days, impact_sum
FROM v_unit_priority
WHERE kind = 'EV'
  AND n_outage > 0
ORDER BY grade, n_outage DESC, n_outage_days DESC, impact_sum DESC
LIMIT 10;
