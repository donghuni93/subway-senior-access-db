-- 핵심 질의 (질문 1·2·3은 12/7부터 기기 단위, 역사 단위는 보조 질의, 출입구 안내, 부록 기기 군집). 사용자 입력은 @변수로 두었고, 대시보드(05_코드/db.py)는 같은 질의를 매개변수(%s)로 실행한다.
-- 실행: mysql --login-path=endb subway_access_db < 03_sql/03_queries.sql   (뷰는 03_sql/04_views.sql을 먼저 실행)
-- 한계(시간 불일치): 이용 프로필(ridership_profile, 승하차)은 2025년 자료이고 비가동(outage)은 2026년 11월부터
--   수집한 자료다. 비가동과 이용을 잇는 값(Q2-1, Q2-3의 영향 규모, 뷰 v_unit_impact)은 '2025년의 같은 요일구분·시간대 평균이
--   올해도 비슷하다'는 가정 위의 추정치이며 실제 영향 인원이 아니다.
-- 기기 단위 질의(Q1-*, Q2-1·Q2-3, Q3-1~Q3-3)는 뷰 v_unit_outage·v_unit_impact·v_unit_priority를 쓴다. 고장 횟수는 일괄 종료·수집 공백 등
--   원천 기록 방식의 영향을 걸러낸 use_for_count = 1인 건만 센다(04_views.sql v_outage_flagged).
-- 역사 단위 비가동 통계(Q2-2, Q2-4~Q2-6)는 시작 시각을 아는 구간(start_known = 1)만 쓴다. 매시 수집이라 시간은 1시간 단위 근사치다.
USE subway_access_db;

SET @complex_id = 153;       -- 사용자가 고른 역사(종로3가 153·319·2535 → 153). 역명으로 찾을 때는 v_station에서 complex_id를 먼저 확인한다
SET @day_type   = '평일';      -- 평일 / 주말
SET @hour_slot  = 10;          -- 5=06시 이전, 6~23, 24=24시 이후

-- ───────────── 질문 1. 어떤 승강기가 자주 멈추는가? 유지관리업체·연식·검사 결과와 관련이 있는가? (기기 단위)
-- 뷰 v_unit_outage(승강기 1대 1행)를 쓴다. 공단 제원을 못 찾은 기기(kesa_no NULL)는 업체·연식이 NULL이라 '미확인'으로 묶는다.
-- Q1-1 유지관리업체별 기기 수와 고장 횟수 (GROUP BY·집계, 07장 p.63-69. 뷰는 07장 p.105-106)
SELECT COALESCE(maint_nm, '(공단 제원 없음)') AS maint_nm, COUNT(*) AS n_unit, SUM(kind = 'EV') AS n_ev,
       SUM(n_outage) AS n_outage, ROUND(SUM(n_outage) / COUNT(*), 3) AS outage_per_unit,
       SUM(n_outage > 0) AS n_unit_with_outage
FROM v_unit_outage
GROUP BY maint_nm
ORDER BY n_unit DESC;

-- Q1-2 설치 연식(10년 단위) × 종류별 기기 수와 고장 횟수 (파생 테이블 + GROUP BY, 07장 p.63-69·p.97-100)
--      연식은 공단 설치일부터 마지막 수집 시각까지의 만 연수(age_years)다. 05_코드/db.py의 연식 구간과 같은 10년 단위.
SELECT age_band, kind, COUNT(*) AS n_unit, SUM(n_outage) AS n_outage,
       ROUND(SUM(n_outage) / COUNT(*), 3) AS outage_per_unit, SUM(n_outage > 0) AS n_unit_with_outage
FROM (SELECT kind, n_outage,
             IF(age_years IS NULL, '미확인', CONCAT(FLOOR(age_years / 10) * 10, '년대')) AS age_band
      FROM v_unit_outage) t
GROUP BY age_band, kind
ORDER BY age_band, kind;

-- Q1-3 최근 검사 판정별 기기 수와 고장 횟수 (GROUP BY, 07장 p.63-69). 검사 지적(조건부합격 등)과 고장의 관련을 본다
SELECT COALESCE(last_result, '(검사 기록 없음)') AS last_result, COUNT(*) AS n_unit,
       SUM(n_outage) AS n_outage, ROUND(SUM(n_outage) / COUNT(*), 3) AS outage_per_unit
FROM v_unit_outage
GROUP BY last_result
ORDER BY n_unit DESC;

-- Q1-4 유지관리업체 × 연식(10년 단위): 기기 20대 이상인 칸만 (GROUP BY 두 열 + HAVING, 07장 p.63-69)
--      db.py의 질문 1 함수(업체 × 연식)와 같은 집계다.
SELECT maint_nm, FLOOR(age_years / 10) * 10 AS age_band, COUNT(*) AS n_unit, SUM(n_outage) AS n_outage,
       ROUND(SUM(n_outage) / COUNT(*), 3) AS outage_per_unit
FROM v_unit_outage
WHERE maint_nm IS NOT NULL AND age_years IS NOT NULL
GROUP BY maint_nm, FLOOR(age_years / 10) * 10
HAVING COUNT(*) >= 20
ORDER BY outage_per_unit DESC, n_unit DESC;

-- Q1-5 고장이 많은 승강기 상위 20 (ORDER BY·LIMIT, 07장 p.52-54). 고장 일수는 고장이 시작된 서로 다른 날짜 수
SELECT elevator_no, complex_nm, station_nm, kind, elevator_nm, maint_nm, age_years, last_result,
       n_outage, n_outage_days, n_long_term, is_down_now
FROM v_unit_outage
ORDER BY n_outage DESC, n_outage_days DESC, elevator_no
LIMIT 20;

-- ───────────── 보조 질의 S. 고령 이용 수요는 어느 역, 어느 시간대에 집중되는가? (역사 단위 수요 분석, 기기 단위 질문 1의 배경)
-- S-1 평일 하루 평균 노인 이용(승차+하차)이 많은 역사 상위 15
SELECT c.complex_nm, d.senior_weekday, d.all_weekday, d.senior_pct
FROM v_complex_demand d JOIN station_complex c USING (complex_id)
WHERE d.min_days >= 100
ORDER BY d.senior_weekday DESC
LIMIT 15;

-- S-2 노인 비중이 높은 역사 상위 15 (하루 평균 이동 1만 회 이상)
SELECT c.complex_nm, d.senior_pct, d.senior_weekday, d.all_weekday
FROM v_complex_demand d JOIN station_complex c USING (complex_id)
WHERE d.all_weekday >= 10000
ORDER BY d.senior_pct DESC
LIMIT 15;

-- S-3 선택한 역의 시간대별 평균 이용과 노인 비중
SELECT p.day_type, p.hour_slot, p.avg_all, p.avg_senior,
       ROUND(100 * p.avg_senior / NULLIF(p.avg_all, 0), 1) AS senior_pct
FROM ridership_profile p
WHERE p.complex_id = @complex_id
ORDER BY p.day_type, p.hour_slot;

-- S-4 전체 역사 합계: 시간대별 노인 비중 (노인 이용이 몰리는 시간대)
SELECT day_type, hour_slot, SUM(avg_senior) AS senior, SUM(avg_all) AS total,
       ROUND(100 * SUM(avg_senior) / SUM(avg_all), 1) AS senior_pct
FROM ridership_profile
GROUP BY day_type, hour_slot
ORDER BY day_type, hour_slot;

-- S-5 원본 RIDERSHIP 직접 집계 예(월별 노인 이용 추이, 조인·집계)
SELECT DATE_FORMAT(r.ride_date, '%Y-%m') AS ym,
       SUM(r.board_senior + r.alight_senior) AS senior,
       ROUND(100 * SUM(r.board_senior + r.alight_senior) / SUM(r.board_all + r.alight_all), 1) AS senior_pct
FROM ridership r
GROUP BY ym
ORDER BY ym;

-- S-6 피크 시간대 집중도: @day_type 하루 노인 이용(승차+하차) 중 가장 많은 3개 시간대의 비중
--      시간대는 20칸(06시 이전·06~23시·24시 이후)이라 고르게 퍼지면 약 15%. 상위 15곳과 선택한 역사를 함께 보인다
WITH ranked AS (
    SELECT complex_id, hour_slot, avg_senior,
           ROW_NUMBER() OVER (PARTITION BY complex_id ORDER BY avg_senior DESC, hour_slot) AS rn,
           SUM(avg_senior) OVER (PARTITION BY complex_id) AS day_senior
    FROM ridership_profile
    WHERE day_type = @day_type
), conc AS (
    SELECT r.complex_id,
           ROUND(100 * SUM(IF(r.rn <= 3, r.avg_senior, 0)) / NULLIF(MAX(r.day_senior), 0), 1) AS top3_share_pct,
           GROUP_CONCAT(IF(r.rn <= 3, r.hour_slot, NULL) ORDER BY r.rn) AS top3_slots,
           ROUND(MAX(r.day_senior), 0) AS senior_day
    FROM ranked r JOIN v_complex_demand d USING (complex_id)
    WHERE d.min_days >= 100
    GROUP BY r.complex_id
), ranked_conc AS (
    SELECT conc.*, RANK() OVER (ORDER BY top3_share_pct DESC) AS conc_rank FROM conc
)
SELECT x.conc_rank, c.complex_nm, x.top3_share_pct, x.top3_slots, x.senior_day,
       x.complex_id = @complex_id AS selected
FROM ranked_conc x JOIN station_complex c USING (complex_id)
WHERE x.conc_rank <= 15 OR x.complex_id = @complex_id
ORDER BY x.conc_rank;

-- S-7 평일/주말 비율: 평일 하루 평균 노인 이용 ÷ 주말(공휴일 포함) 하루 평균 노인 이용
--      1보다 크면 평일에 더 몰리는 역사(통근·통원형), 1에 가까우면 주말 나들이 수요도 큰 역사. 상위 15곳과 선택한 역사
WITH ratio AS (
    SELECT complex_id, senior_weekday, senior_weekend,
           ROUND(senior_weekday / NULLIF(senior_weekend, 0), 2) AS weekday_weekend_ratio
    FROM v_complex_demand
    WHERE min_days >= 100
), ranked_ratio AS (
    SELECT ratio.*, RANK() OVER (ORDER BY weekday_weekend_ratio DESC) AS ratio_rank FROM ratio
)
SELECT x.ratio_rank, c.complex_nm, ROUND(x.senior_weekday, 0) AS senior_weekday,
       ROUND(x.senior_weekend, 0) AS senior_weekend, x.weekday_weekend_ratio,
       x.complex_id = @complex_id AS selected
FROM ranked_ratio x JOIN station_complex c USING (complex_id)
WHERE x.ratio_rank <= 15 OR x.complex_id = @complex_id
ORDER BY x.ratio_rank;

-- ───────────── 질문 2. 승강기가 멈추면 누가 얼마나 피해를 보는가? (기기 단위)
-- 뷰 v_unit_impact(고장 시각의 이용 규모 추정 합, EV는 고령·ES는 전체)와 v_unit_outage(고장 횟수)를 승강기 번호로 조인한다.
-- impact_sum은 2025년 이용 패턴과 2026 일별 이용으로 추정한 값이지 실제 영향 인원이 아니다.
-- Q2-1 고장 × 이용 피해: 피해 추정 합이 큰 승강기 상위 20 (조인 + ORDER BY, 07장 p.77-79)
SELECT u.elevator_no, u.complex_nm, u.station_nm, u.kind, u.elevator_nm, u.n_outage, u.n_outage_timing,
       i.target, i.impact_sum, i.impact_avg, i.n_fallback
FROM v_unit_outage u
JOIN v_unit_impact i ON i.elevator_no = u.elevator_no
ORDER BY i.impact_sum DESC, u.elevator_no
LIMIT 20;

-- Q2-2 (보조, 역사 단위) 역사별 비가동 횟수·누적 시간 (수집 기간 기준, 뷰 v_complex_outage의 GROUP BY 집계, 07장 p.63-69)
SELECT complex_nm, n_elevator, n_outage, outage_hours, n_down_now,
       ROUND(outage_hours / NULLIF(n_elevator, 0), 2) AS hours_per_elevator
FROM v_complex_outage
WHERE n_outage > 0
ORDER BY outage_hours DESC
LIMIT 20;

-- Q2-3 지금 멈춰 있는 승강기와 지금까지 누적 피해 추정 (외부 조인 + WHERE, 07장 p.77-79). 승강기 종류별로 먼저 보이도록 EV 우선
SELECT u.elevator_no, u.complex_nm, u.station_nm, u.kind, u.elevator_nm, u.maint_nm, u.n_outage,
       COALESCE(i.impact_sum, 0) AS impact_sum, i.target
FROM v_unit_outage u
LEFT JOIN v_unit_impact i ON i.elevator_no = u.elevator_no
WHERE u.is_down_now = 1
ORDER BY (u.kind = 'EV') DESC, impact_sum DESC, u.elevator_no;

-- Q2-4 (보조) 비가동 지속 시간의 중앙값과 평균 복구 시간(MTTR), 엘리베이터(EV)·에스컬레이터(ES) 따로
--      끝난 구간(ongoing = 0)만 계산한다. 아직 진행 중인 구간은 끝을 모르므로(우측 절단) n_ongoing으로 따로 보이며,
--      긴 비가동이 진행 중이면 중앙값·MTTR은 실제보다 작게 나온다
WITH closed AS (
    SELECT kind, hours,
           ROW_NUMBER() OVER (PARTITION BY kind ORDER BY hours) AS rn,
           COUNT(*) OVER (PARTITION BY kind) AS n
    FROM v_outage
    WHERE start_known = 1 AND ongoing = 0
), stats AS (
    SELECT kind, MAX(n) AS n_closed,
           AVG(IF(rn IN (FLOOR((n + 1) / 2), CEIL((n + 1) / 2)), hours, NULL)) AS median_hours,
           AVG(hours) AS mttr_hours
    FROM closed
    GROUP BY kind
), still_open AS (
    SELECT kind, COUNT(*) AS n_ongoing
    FROM v_outage
    WHERE start_known = 1 AND ongoing = 1
    GROUP BY kind
)
SELECT k.kind, COALESCE(s.n_closed, 0) AS n_closed, ROUND(s.median_hours, 1) AS median_hours,
       ROUND(s.mttr_hours, 1) AS mttr_hours, COALESCE(o.n_ongoing, 0) AS n_ongoing
FROM (SELECT 'EV' AS kind UNION ALL SELECT 'ES') k
LEFT JOIN stats s USING (kind)
LEFT JOIN still_open o USING (kind);

-- Q2-5 승강기 1대당 주간 비가동 빈도(건/대/주), EV·ES 따로: 시작 시각을 아는 비가동 건수 ÷ 승강기 수 ÷ 수집 주 수
--      수집 기간이 짧으면 한두 건이 크게 부풀려지므로 collect_weeks를 같이 본다
SELECT e.kind, COUNT(DISTINCT e.elevator_no) AS n_elevator, COUNT(o.elevator_no) AS n_outage,
       ROUND(TIMESTAMPDIFF(MINUTE, p.first_at, p.last_at) / 60 / 24 / 7, 3) AS collect_weeks,
       ROUND(COUNT(o.elevator_no) / COUNT(DISTINCT e.elevator_no)
             / NULLIF(TIMESTAMPDIFF(MINUTE, p.first_at, p.last_at) / 60 / 24 / 7, 0), 3) AS outages_per_elevator_week
FROM elevator e
CROSS JOIN v_collect_period p
LEFT JOIN outage o ON o.elevator_no = e.elevator_no AND o.start_known = 1
GROUP BY e.kind, p.first_at, p.last_at
ORDER BY e.kind DESC;

-- Q2-6 역사별 승강기 1대당 주간 비가동 빈도(EV·ES 따로). 비가동이 있었던 역사 상위 20과 선택한 역사
SELECT o.complex_nm, o.n_ev, o.n_outage_ev,
       ROUND(o.n_outage_ev / NULLIF(o.n_ev, 0) / w.weeks, 3) AS ev_per_elevator_week,
       o.n_es, o.n_outage - o.n_outage_ev AS n_outage_es,
       ROUND((o.n_outage - o.n_outage_ev) / NULLIF(o.n_es, 0) / w.weeks, 3) AS es_per_elevator_week,
       o.complex_id = @complex_id AS selected
FROM v_complex_outage o
CROSS JOIN (SELECT NULLIF(TIMESTAMPDIFF(MINUTE, first_at, last_at), 0) / 60 / 24 / 7 AS weeks
            FROM v_collect_period) w
WHERE o.n_outage > 0 OR o.complex_id = @complex_id
ORDER BY selected DESC, ev_per_elevator_week DESC, es_per_elevator_week DESC
LIMIT 21;

-- ───────────── 질문 3. 어떤 승강기부터 정비해야 하는가? (기기 단위 우선순위, 역사 단위는 보조)
-- 답은 뷰 v_unit_priority(승강기 1대 1행의 등급 1~5)의 정렬로만 구한다. 등급 규칙은 04_views.sql v_unit_priority 주석에 있다.
-- 정렬: grade, n_outage DESC, n_outage_days DESC, impact_sum DESC, elevator_no (db.UNIT_PRIORITY_ORDER와 같다).
--       가중치 점수를 쓰지 않으므로 순서는 이 기준들만으로 설명된다. 보수 시간은 원천의 일괄 복구 기록 때문에 순위에 쓰지 않는다.
-- Q3-1 기종별 최우선 정비 목록 (뷰 + WHERE + ORDER BY·LIMIT, 07장 p.52-54·p.105-106)
--   등급은 두 기종에 같은 뷰로 매기지만, 결과는 기종별로 나누어 제시한다(12/7 결정).
--   엘리베이터는 무장애 경로·고령 이용 관점이고(영향 = 고령 추정 이동), 에스컬레이터는 반복 고장·전체 이용 관점이라
--   (영향 = 전체 이동, 계단이 있어 1등급 없음) 피해 기준이 다르므로 한 목록에 섞지 않는다.
-- Q3-1a 엘리베이터 최우선 10대
SELECT elevator_no, complex_nm, station_nm, elevator_nm, maint_nm, age_years,
       grade, grade_nm, n_outage, n_outage_days, n_long_term, is_down_now, impact_sum, n_alt, ev_cut, cluster_nm
FROM v_unit_priority
WHERE kind = 'EV'
ORDER BY grade, n_outage DESC, n_outage_days DESC, impact_sum DESC, elevator_no
LIMIT 10;

-- Q3-1b 에스컬레이터 최우선 20대 (n_alt = 같은 출입구·방향의 다른 에스컬레이터 수, 참고)
SELECT elevator_no, complex_nm, station_nm, elevator_nm, maint_nm, age_years,
       grade, grade_nm, n_outage, n_outage_days, n_long_term, is_down_now, impact_sum, n_alt, cluster_nm
FROM v_unit_priority
WHERE kind = 'ES'
ORDER BY grade, n_outage DESC, n_outage_days DESC, impact_sum DESC, elevator_no
LIMIT 20;

-- Q3-2 등급 × 종류별 승강기 수와 평균 지표 (GROUP BY, 07장 p.63-69)
SELECT grade, grade_nm, kind, COUNT(*) AS n_unit, SUM(n_outage) AS n_outage,
       ROUND(AVG(impact_sum), 0) AS avg_impact_sum, SUM(is_down_now) AS n_down_now
FROM v_unit_priority
GROUP BY grade, grade_nm, kind
ORDER BY grade, kind DESC;

-- Q3-3 선택한 역사의 승강기별 등급과 이유 (뷰 + WHERE + ORDER BY)
SELECT elevator_no, station_nm, kind, elevator_nm, grade, grade_nm, n_outage, n_outage_days, n_alt, ev_cut,
       is_down_now, impact_sum, maint_nm, age_years, last_result
FROM v_unit_priority
WHERE complex_id = @complex_id
ORDER BY grade, n_outage DESC, n_outage_days DESC, impact_sum DESC, elevator_no;

-- 역사 단위 보조(무장애 경로 단절·역사 등급). 뷰 v_ev_cut·v_priority는 04_views.sql 설명 참고.
-- Q3-4 우선 관리 역사 상위 20: 등급 → 엘리베이터 1대당 고장 횟수 → 1대당 고장 일수 → 평일 노인 이동 순 (ORDER BY, 07장 p.52-54)
--      db.PRIORITY_ORDER와 같은 순서다. 등급의 뜻은 grade_nm 열에 있다.
--      EV 기록이 없는 역사(n_ev = 0)는 ev_count_per_ev가 NULL이다. MySQL은 NULL을 가장 작은 값으로 보아 DESC에서 맨 뒤에 두지만,
--      강의는 내림차순에서 널을 맨 먼저 출력한다고 설명한다(07장 p.52). MySQL과 강의의 차이다.
SELECT complex_nm, grade, grade_nm, n_ev, n_cut, cut_hours, n_ev_count, ev_count_per_ev, ev_days_per_ev,
       n_down_ev_now, ROUND(senior_weekday, 0) AS senior_weekday
FROM v_priority
ORDER BY grade, ev_count_per_ev DESC, ev_days_per_ev DESC, senior_weekday DESC, complex_id
LIMIT 20;

-- Q3-5 무장애 경로 단절 구간: 역사의 엘리베이터가 모두 동시에 비가동이던 구간(디비전, 06장 p.36-38)
SELECT complex_nm, n_ev, cut_start, cut_end, hours, ongoing, cut_start_known
FROM v_ev_cut
ORDER BY hours DESC;

-- Q3-6 선택한 역사의 등급과 이유
SELECT complex_nm, grade, grade_nm, n_ev, n_es, n_cut, cut_hours, n_ev_outage, n_ev_count, ev_count_per_ev, ev_days_per_ev,
       n_down_ev_now, ROUND(senior_weekday, 0) AS senior_weekday
FROM v_priority
WHERE complex_id = @complex_id;

-- ───────────── 부록(참고 분석). 승강기 위험군 군집 — 질문 3의 답이 아니다(군집 결과는 05_코드/analysis.py가 CLUSTER_RESULT에 저장)
--   군집 대상은 승강기 1대이며(12/7 기기 단위 전환), 질문 3의 우선 정비 순서는 Q3-1a·Q3-1b이다. 분석 회차가 없으면 0행이다.
-- A-1 최신 회차의 군집별 승강기 수와 평균 지표 (뷰 v_cluster_latest + 조인 + GROUP BY, 07장 p.63-69·p.72-79)
SELECT c.cluster_no, c.cluster_nm, COUNT(*) AS n_unit, SUM(c.kind = 'EV') AS n_ev,
       ROUND(AVG(f.age_years), 1) AS avg_age_years, ROUND(AVG(f.inspect_issue) * 100, 1) AS inspect_issue_pct,
       ROUND(AVG(f.n_outage), 2) AS avg_n_outage, ROUND(AVG(f.n_outage_days), 2) AS avg_n_outage_days
FROM v_cluster_latest c JOIN v_elevator_features f USING (elevator_no)
GROUP BY c.cluster_no, c.cluster_nm
ORDER BY c.cluster_no;

-- ───────────── 이동 안내. 선택한 역의 폐쇄 출입구와 대체 경로
SELECT x.station_nm, x.line_no, x.place, x.start_date, x.end_date, x.reason, x.detour
FROM v_closure_now x
WHERE x.complex_id = @complex_id;
