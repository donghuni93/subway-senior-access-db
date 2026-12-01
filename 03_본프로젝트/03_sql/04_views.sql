-- 대시보드·분석이 공통으로 쓰는 뷰
-- 실행: mysql --login-path=endb subway_access_db < 03_sql/04_views.sql  (다시 실행해도 됨)
USE subway_access_db;

-- 수집 기간: 승강기 가동현황 스냅샷의 처음·마지막 수집 시각
CREATE OR REPLACE VIEW v_collect_period AS
SELECT MIN(run_at) AS first_at, MAX(run_at) AS last_at, COUNT(*) AS n_snapshots
FROM load_log
WHERE source = 'elevator_status' AND result = 'ok';

-- 수집 공백: 승강기 가동현황 스냅샷 간격이 70분을 넘는 구간(PC 꺼짐 등). 이 구간의 상태 변화는 관측되지 않았다
-- 70분은 05_코드/preprocess.py의 GAP_MINUTES와 같은 값이어야 한다(공백 직후 시작한 비가동 구간은 start_known = 0).
CREATE OR REPLACE VIEW v_collect_gap AS
SELECT prev_at, run_at, TIMESTAMPDIFF(MINUTE, prev_at, run_at) AS gap_min
FROM (
    SELECT run_at, LAG(run_at) OVER (ORDER BY run_at) AS prev_at
    FROM load_log WHERE source = 'elevator_status' AND result = 'ok'
) t
WHERE TIMESTAMPDIFF(MINUTE, prev_at, run_at) > 70;

-- 역 + 역사 + 노선
CREATE OR REPLACE VIEW v_station AS
SELECT s.station_no, s.station_nm, s.line_no, l.line_nm, s.complex_id, c.complex_nm,
       s.fr_code, s.lat, s.lng, s.platform_type, s.floors, s.built_year, s.depth_m
FROM station s
JOIN line l USING (line_no)
JOIN station_complex c USING (complex_id);

-- 승강기 현재 상태: 마지막 수집 시각에 비가동 구간이 열려 있으면(end_at IS NULL) 비가동
CREATE OR REPLACE VIEW v_elevator_now AS
SELECT e.elevator_no, e.kind, e.elevator_nm, e.location, e.section,
       v.station_no, v.station_nm, v.line_no, v.complex_id, v.complex_nm,
       o.status AS down_status, o.start_at AS down_since,
       IF(o.elevator_no IS NULL, '사용가능', o.status) AS status_now,
       ROUND(TIMESTAMPDIFF(MINUTE, o.start_at, p.last_at) / 60, 1) AS down_hours,
       o.start_known AS down_start_known  -- 0이면 down_since는 비가동을 처음 확인한 시각이고 실제 시작은 더 이르다
FROM elevator e
JOIN v_station v USING (station_no)
CROSS JOIN v_collect_period p
LEFT JOIN outage o ON o.elevator_no = e.elevator_no AND o.end_at IS NULL;

-- 비가동 구간별 지속 시간(진행 중이면 마지막 수집 시각까지). 매시 수집이라 1시간 단위 근사치
-- start_known = 0: 첫 관측에 이미 비가동이었거나 수집 공백·응답 누락 직후 비가동이 처음 보여 실제 시작을 모름
--                  (hours는 하한값). 통계에서는 제외한다.
-- gap_overlap = 1: 구간 안이나 시작·종료 직전에 수집 공백(v_collect_gap)이 있어 시각이 공백 길이만큼 부정확할 수 있음
CREATE OR REPLACE VIEW v_outage AS
SELECT o.elevator_no, o.seq, o.status, o.start_at, o.end_at,
       e.kind, e.elevator_nm, e.location, v.station_no, v.station_nm, v.line_no, v.complex_id, v.complex_nm,
       ROUND(TIMESTAMPDIFF(MINUTE, o.start_at, COALESCE(o.end_at, p.last_at)) / 60, 1) AS hours,
       o.end_at IS NULL AS ongoing,
       o.start_known,
       EXISTS (SELECT 1 FROM v_collect_gap g
               WHERE g.run_at >= o.start_at AND g.prev_at < COALESCE(o.end_at, p.last_at)) AS gap_overlap
FROM outage o
JOIN elevator e USING (elevator_no)
JOIN v_station v USING (station_no)
CROSS JOIN v_collect_period p;

-- 역사별 비가동 통계(질문 2). n_outage·outage_hours와 _ev 지표는 시작 시각을 아는 구간(start_known = 1)만 센다.
-- n_down_now는 현재 상태이므로 시작 시각과 관계없이 진행 중인 구간을 모두 센다.
CREATE OR REPLACE VIEW v_complex_outage AS
SELECT c.complex_id, c.complex_nm,
       COUNT(DISTINCT e.elevator_no)                         AS n_elevator,
       COUNT(DISTINCT IF(e.kind = 'EV', e.elevator_no, NULL)) AS n_ev,
       COUNT(DISTINCT IF(e.kind = 'ES', e.elevator_no, NULL)) AS n_es,
       COUNT(IF(o.start_known = 1, o.elevator_no, NULL))      AS n_outage,
       COALESCE(SUM(IF(o.start_known = 1, o.hours, 0)), 0)   AS outage_hours,
       COALESCE(SUM(o.ongoing), 0)                           AS n_down_now,
       COUNT(IF(o.start_known = 0, o.elevator_no, NULL))      AS n_outage_unknown_start,
       COUNT(IF(o.start_known = 1 AND e.kind = 'EV', o.elevator_no, NULL))    AS n_outage_ev,
       COALESCE(SUM(IF(o.start_known = 1 AND e.kind = 'EV', o.hours, 0)), 0) AS outage_hours_ev
FROM station_complex c
JOIN station s USING (complex_id)
LEFT JOIN elevator e ON e.station_no = s.station_no
LEFT JOIN v_outage o ON o.elevator_no = e.elevator_no
GROUP BY c.complex_id, c.complex_nm;

-- 역사별 고령 수요(질문 1·3): 하루 평균(시간대 합), 노인 비중, 오전 9~16시 노인 집중도
CREATE OR REPLACE VIEW v_complex_demand AS
SELECT complex_id,
       SUM(IF(day_type = '평일', avg_senior, 0))                                AS senior_weekday,
       SUM(IF(day_type = '평일', avg_all, 0))                                   AS all_weekday,
       SUM(IF(day_type = '주말', avg_senior, 0))                                AS senior_weekend,
       ROUND(100 * SUM(avg_senior) / NULLIF(SUM(avg_all), 0), 1)                 AS senior_pct,
       MIN(n_days)                                                             AS min_days
FROM ridership_profile
GROUP BY complex_id;

-- 역사별 분석 지표(질문 3 군집 입력)
CREATE OR REPLACE VIEW v_complex_features AS
SELECT c.complex_id, c.complex_nm,
       COUNT(DISTINCT s.line_no)                       AS n_lines,
       MAX(ABS(s.depth_m))                             AS vertical_m,
       MAX(s.depth_m < 0)                              AS elevated,
       AVG(s.lat) AS lat, AVG(s.lng) AS lng,
       d.senior_weekday, d.all_weekday, d.senior_pct, d.min_days,
       (SELECT MAX(t.transfer_sec) FROM transfer t JOIN station s2 USING (station_no)
         WHERE s2.complex_id = c.complex_id)          AS max_transfer_sec,
       o.n_elevator, o.n_ev, o.n_es, o.n_outage, o.outage_hours, o.n_down_now,
       ROUND(o.outage_hours / NULLIF(o.n_elevator, 0), 2) AS outage_hours_per_elevator,
       o.n_outage_unknown_start, o.n_outage_ev, o.outage_hours_ev,
       ROUND(o.outage_hours_ev / NULLIF(o.n_ev, 0), 2) AS outage_hours_per_ev
FROM station_complex c
JOIN station s USING (complex_id)
LEFT JOIN v_complex_demand d USING (complex_id)
LEFT JOIN v_complex_outage o USING (complex_id)
GROUP BY c.complex_id, c.complex_nm, d.senior_weekday, d.all_weekday, d.senior_pct, d.min_days,
         o.n_elevator, o.n_ev, o.n_es, o.n_outage, o.outage_hours, o.n_down_now,
         o.n_outage_unknown_start, o.n_outage_ev, o.outage_hours_ev;

-- 현재 게시 중인 출입구 폐쇄(마지막 출입구 수집에서도 관측되었고 종료일이 지나지 않은 건)
CREATE OR REPLACE VIEW v_closure_now AS
SELECT x.closure_id, v.station_no, v.station_nm, v.line_no, v.complex_id, v.complex_nm,
       x.place, x.start_date, x.end_date, x.reason, x.detour
FROM exit_closure x
JOIN v_station v USING (station_no)
WHERE x.last_seen_at = (SELECT MAX(run_at) FROM load_log WHERE source = 'exit_closure' AND result = 'ok')
  AND (x.end_date IS NULL OR x.end_date >= CURDATE());

-- ───────────── 질문 3. 접근성(계단 없는 경로)이 끊기기 쉬운 역사와 우선 관리 역사
-- 무장애 경로 단절 구간: 역사의 엘리베이터(EV)가 '모두' 동시에 비가동인 구간.
--   관계대수 디비전(06장 p.36-38)의 생각이다: 어떤 시각 t에 비가동인 EV 집합이 그 역사의 EV 전체를 포함하면 단절이다.
--   SQL에서는 EV 비가동 구간끼리 시각 조건(b.start_at <= a.start_at < b.until_at)으로 세타 조인(06장 p.32-33)하고,
--   시각 a.start_at마다 겹친 EV 수를 세어(GROUP BY) 역사의 EV 수와 같은 그룹만 HAVING으로 남긴다(07장 p.63-69).
--   단절은 마지막으로 멈춘 EV의 시작 시각(a.start_at)에 시작하고, 그때 멈춰 있던 EV 중 가장 먼저 복구된 시각에 끝난다.
--   디비전 연산을 직접 쓴 것이 아니라 '모두'라는 조건을 개수 비교(COUNT = 역사의 EV 수)로 옮긴 것이다.
--   같은 비가동 구간을 a, b로 두 번 쓰는 자기 조인, FROM 절 부속 질의문, COALESCE, JOIN … ON 형태는
--   강의 예제에 없다 [강의 범위 밖: 모델 일반 지식].
--   수집 공백에 걸친 구간은 공백 동안도 비가동으로 치므로, 단절 시간(hours)도 같은 가정 위의 값이다.
--   비가동 구간은 시작 시각을 아는지와 관계없이 모두 쓴다(관측된 비가동은 사실이다). 시작을 모르는 구간에서 시작한
--   단절은 cut_start_known = 0이다. 마지막 수집 시각에 막 시작한(길이 0) 구간은 겹침 조건을 만족하지 않아 빠진다.
CREATE OR REPLACE VIEW v_ev_cut AS
SELECT a.complex_id, a.complex_nm, n.n_ev,
       a.start_at                                                      AS cut_start,
       MIN(b.until_at)                                                 AS cut_end,
       ROUND(TIMESTAMPDIFF(MINUTE, a.start_at, MIN(b.until_at)) / 60, 1) AS hours,
       MIN(b.ongoing)                                                  AS ongoing,       -- 1: 지금도 모든 EV가 비가동
       MIN(a.start_known)                                              AS cut_start_known
FROM (SELECT o.*, COALESCE(o.end_at, p.last_at) AS until_at
      FROM v_outage o CROSS JOIN v_collect_period p WHERE o.kind = 'EV') a
JOIN (SELECT o.*, COALESCE(o.end_at, p.last_at) AS until_at
      FROM v_outage o CROSS JOIN v_collect_period p WHERE o.kind = 'EV') b
  ON b.complex_id = a.complex_id AND b.start_at <= a.start_at AND a.start_at < b.until_at
JOIN (SELECT s.complex_id, COUNT(*) AS n_ev
      FROM elevator e JOIN station s USING (station_no)
      WHERE e.kind = 'EV' GROUP BY s.complex_id) n
  ON n.complex_id = a.complex_id
GROUP BY a.complex_id, a.complex_nm, n.n_ev, a.start_at
HAVING COUNT(DISTINCT b.elevator_no) = n.n_ev;

-- 역사별 우선 관리 지표와 등급(질문 3). 모든 역사가 한 행씩 나오도록 station_complex 기준 외부 조인(07장 p.77-79)한다.
--   관측 비가동(ev_hours_obs 등)은 시작 시각을 아는지와 관계없이 수집 기간 안에서 비가동으로 관측된 시간이다.
--   시작을 모르는 구간도 넣는 이유: 우선 관리는 '수집 기간 동안 접근성이 얼마나 끊겼나'를 보는 것이고, 수집 전부터
--   이어진 장기 보수는 그 기간 내내 실제로 멈춰 있었다. 시작을 모르면 수집 기간 밖의 시간을 모를 뿐 관측 시간은 정확하다.
--   (발생 빈도·MTTR 통계인 질문 2는 계속 start_known = 1만 쓴다.) 수집 공백에 걸친 구간은 공백 동안도 비가동으로 친다.
--   등급(CASE는 [강의 범위 밖: 모델 일반 지식]. 관계대수 합집합(06장 p.12)의 생각으로 조건마다 SELECT를 나눠 합쳐도
--   같은 결과이나, SQL의 UNION 구문은 강의에 없다)
--     1 무장애 경로 단절: 수집 기간 중 역사의 EV가 모두 동시에 멈춘 적이 있음(v_ev_cut)
--     2 단일 장애점: EV가 1대 이하(1대면 그 1대가 멈추는 순간 단절, 0대는 승강기 자료에 EV 기록이 없음)
--     3 EV 비가동 발생   4 에스컬레이터(ES)만 비가동 발생   5 관측된 비가동 없음
--   정렬(우선 관리 순서, 03_queries.sql Q3-4): grade, ev_hours_per_ev DESC, senior_weekday DESC
CREATE OR REPLACE VIEW v_priority AS
SELECT c.complex_id, c.complex_nm,
       COALESCE(e.n_ev, 0)                                     AS n_ev,
       COALESCE(e.n_es, 0)                                     AS n_es,
       COALESCE(k.n_cut, 0)                                    AS n_cut,
       COALESCE(k.cut_hours, 0)                                AS cut_hours,
       COALESCE(x.n_ev_outage, 0)                              AS n_ev_outage,
       COALESCE(x.ev_hours_obs, 0)                             AS ev_hours_obs,
       ROUND(COALESCE(x.ev_hours_obs, 0) / NULLIF(e.n_ev, 0), 1) AS ev_hours_per_ev,
       COALESCE(x.n_es_outage, 0)                              AS n_es_outage,
       COALESCE(x.es_hours_obs, 0)                             AS es_hours_obs,
       COALESCE(x.n_down_ev_now, 0)                            AS n_down_ev_now,
       d.senior_weekday,
       CASE WHEN k.n_cut > 0                     THEN 1
            WHEN COALESCE(e.n_ev, 0) <= 1        THEN 2
            WHEN x.n_ev_outage > 0               THEN 3
            WHEN x.n_es_outage > 0               THEN 4
            ELSE 5 END                                         AS grade,
       CASE WHEN k.n_cut > 0                     THEN '무장애 경로 단절 발생'
            WHEN COALESCE(e.n_ev, 0) = 0         THEN '단일 장애점(엘리베이터 기록 없음)'
            WHEN e.n_ev = 1                      THEN '단일 장애점(엘리베이터 1대)'
            WHEN x.n_ev_outage > 0               THEN '엘리베이터 비가동 발생'
            WHEN x.n_es_outage > 0               THEN '에스컬레이터만 비가동'
            ELSE '관측된 비가동 없음' END                       AS grade_nm
FROM station_complex c
LEFT JOIN (SELECT s.complex_id, SUM(el.kind = 'EV') AS n_ev, SUM(el.kind = 'ES') AS n_es
           FROM elevator el JOIN station s USING (station_no) GROUP BY s.complex_id) e
       ON e.complex_id = c.complex_id
LEFT JOIN (SELECT complex_id,
                  SUM(kind = 'EV') AS n_ev_outage, SUM(IF(kind = 'EV', hours, 0)) AS ev_hours_obs,
                  SUM(kind = 'ES') AS n_es_outage, SUM(IF(kind = 'ES', hours, 0)) AS es_hours_obs,
                  SUM(kind = 'EV' AND ongoing = 1) AS n_down_ev_now
           FROM v_outage GROUP BY complex_id) x
       ON x.complex_id = c.complex_id
LEFT JOIN (SELECT complex_id, COUNT(*) AS n_cut, SUM(hours) AS cut_hours FROM v_ev_cut GROUP BY complex_id) k
       ON k.complex_id = c.complex_id
LEFT JOIN v_complex_demand d ON d.complex_id = c.complex_id;

-- 부록(참고 분석). 최신 군집 분석 결과 — 질문 3의 답이 아니라 역사 유형을 요약한 참고 자료다.
--   cluster_result.priority_rank·priority_score는 군집 회차의 가중합 점수이고, 질문 3의 우선 관리 순서는 v_priority를 쓴다. (군집 이름은 cluster_type에서 조인)
CREATE OR REPLACE VIEW v_cluster_latest AS
SELECT r.run_id, r.complex_id, c.complex_nm, r.cluster_no, t.cluster_nm, r.priority_rank, r.priority_score
FROM cluster_result r
JOIN cluster_type t USING (run_id, cluster_no)
JOIN station_complex c USING (complex_id)
WHERE r.run_id = (SELECT MAX(run_id) FROM cluster_run);

-- ───────────── ver2. 2026 고령 이용 추정 (2026 노인 승하차 실측 자료는 없다)
-- 서울 고령 인구 비율. 원천(행정안전부 15108072)이 10세 단위라 65세 이상은 "60대의 절반 + 70세 이상"으로 근사한다.
--   계산할 수 있는 값이라 테이블에 저장하지 않고 뷰에서 구한다(유도 속성, 04장 p.19). 60세 이상·70세 이상 비율은 근사의 민감도 확인용이다.
--   고령화 보정과 65세 근사는 [강의 범위 밖: 모델 일반 지식](추적표 6-21)이다.
CREATE OR REPLACE VIEW v_senior_ratio AS
SELECT base_ym, pop_total, pop_60s, pop_70plus,
       (pop_60s / 2 + pop_70plus) / pop_total AS share_65_approx,
       (pop_60s + pop_70plus) / pop_total     AS share_60plus,
       pop_70plus / pop_total                 AS share_70plus
FROM population_senior;

-- 고령화 보정 배율: 그 달의 고령 비율 ÷ 2025년 평균 고령 비율(노인 승하차 자료의 해). 서울 전체에 하나의 값이므로
--   모든 역사에 같은 배율을 곱한다(역사 순위는 바뀌지 않고 추정 인원만 달라진다). 12/2 기준 2026-11 배율 1.050.
CREATE OR REPLACE VIEW v_aging_factor AS
SELECT r.base_ym,
       ROUND(r.share_65_approx / b.s65, 4) AS factor,          -- 기본값(65세 이상 근사)
       ROUND(r.share_60plus    / b.s60, 4) AS factor_60plus,   -- 민감도 하한 쪽
       ROUND(r.share_70plus    / b.s70, 4) AS factor_70plus    -- 민감도 상한 쪽
FROM v_senior_ratio r
CROSS JOIN (SELECT AVG(share_65_approx) AS s65, AVG(share_60plus) AS s60, AVG(share_70plus) AS s70
            FROM v_senior_ratio WHERE base_ym LIKE '2025%') b;

-- 2026 역사·날짜·시간대별 노인 이용 추정 = 2026 그날 역사 총 이용(ridership_daily, 실측)
--   × 2025 같은 역사·요일구분의 [그 시간대 노인 평균 ÷ 하루 전체 평균](ridership_profile) × 그 달의 고령화 배율.
--   2025 시간대 패턴을 빌려 쓰는 근거: 2025 vs 2026 같은 달 역별 시간대 모양 상관 중앙값 0.999(04_결과/csv/검증/).
--   2026 요일구분은 토·일만 주말로 본다(2026 공휴일은 반영하지 않은 근사). 그 달의 배율이 아직 없으면 가장 최근 달 배율을 쓴다.
--   조인·집계·뷰(07장 p.63-69, p.70-76, p.107-110)에 MySQL 함수(IF, COALESCE, DAYOFWEEK, DATE_FORMAT, ROUND)와
--   FROM 절 부속 질의문을 더해 계산한다(추적표 6-10, 6-17). 다른 해의 비율을 빌려 쓰는 추정 방법 자체는
--   [강의 범위 밖: 모델 일반 지식](추적표 6-20)이다.
CREATE OR REPLACE VIEW v_senior_est_hour AS
SELECT d.complex_id, d.ride_date, p.hour_slot, d.day_type,
       d.n_all                                                       AS day_all_2026,
       ROUND(d.n_all * p.avg_senior / t.day_avg_all, 1)              AS est_senior_raw,  -- 보정 전
       ROUND(d.n_all * p.avg_senior / t.day_avg_all
             * COALESCE(f.factor, (SELECT factor FROM v_aging_factor WHERE base_ym = (SELECT MAX(base_ym) FROM v_aging_factor))), 1) AS est_senior
FROM (SELECT s.complex_id, r.ride_date,
             IF(DAYOFWEEK(r.ride_date) IN (1, 7), '주말', '평일') AS day_type,
             SUM(COALESCE(r.board_all, 0) + COALESCE(r.alight_all, 0)) AS n_all
      FROM ridership_daily r JOIN station s USING (station_no)
      GROUP BY s.complex_id, r.ride_date) d
JOIN ridership_profile p ON p.complex_id = d.complex_id AND p.day_type = d.day_type
JOIN (SELECT complex_id, day_type, SUM(avg_all) AS day_avg_all
      FROM ridership_profile GROUP BY complex_id, day_type HAVING SUM(avg_all) > 0) t
  ON t.complex_id = d.complex_id AND t.day_type = d.day_type
LEFT JOIN v_aging_factor f ON f.base_ym = DATE_FORMAT(d.ride_date, '%Y%m');

-- 2026 역사·날짜별 노인 이용 추정(시간대 합)
CREATE OR REPLACE VIEW v_senior_est_daily AS
SELECT complex_id, ride_date, day_type, MAX(day_all_2026) AS day_all_2026,
       ROUND(SUM(est_senior_raw), 0) AS est_senior_raw, ROUND(SUM(est_senior), 0) AS est_senior
FROM v_senior_est_hour
GROUP BY complex_id, ride_date, day_type;
