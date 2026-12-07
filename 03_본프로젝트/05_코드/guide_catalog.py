"""인수인계 읽기 가이드: 문서 목록(읽는 순서)과 외부 자료 링크.

guide_app.py(Streamlit)와 build_guide_html.py(정적 HTML)가 함께 쓴다. DB·인증키가 필요 없다.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # 03_본프로젝트/


@dataclass(frozen=True)
class Doc:
    group: str
    title: str
    path: str  # ROOT 기준 상대경로
    kind: str  # md | code | sql | image | csv
    desc: str

    @property
    def file(self) -> Path:
        return ROOT / self.path

    @property
    def slug(self) -> str:
        # 한글 경로를 그대로 쓰면 브라우저가 location.hash를 퍼센트 인코딩해 id 비교가 실패한다. ASCII로 고정한다.
        return "d_" + hashlib.md5(self.path.encode("utf-8")).hexdigest()[:10]


G0 = "0. ver2에서 바뀐 것"
DOCS: list[Doc] = [
    # 0. ver2에서 바뀐 것 (ver1 = main 브랜치). docs/는 03_본프로젝트/ 밖이라 ../docs/ 로 적는다.
    Doc(G0, "목적 재정의: 고장 1건의 무게", "01_문서/1202_목적_재정의_고장의_무게_결정.md", "md", "ver1은 질문 1·2·3이 따로 답했다. ver2는 세 질문을 사슬로 잇고 주 사용자를 역 관리자로 정했다."),
    Doc(G0, "질문 3 SQL 기준 교체", "01_문서/1201_질문3_SQL기준_교체_결정.md", "md", "ver1 질문 3은 군집 분석이었다. ver2는 뷰·SQL로 답하고 군집은 부록으로 내렸다."),
    Doc(G0, "인수인계: ver2 데이터 확장 (12/2)", "01_문서/1202_ver2_데이터확장_인수인계.md", "md", "ver1에 없던 2026 일별 이용, 시간대 검증, 서울 인구, 공단 승강기 정보와 새 스크립트 사용법."),
    Doc(G0, "인수인계: 비가동 데이터 현황 (11/26 이전)", "01_문서/1201_비가동데이터_현황_11월26일이전.md", "md", "ver1에 없던 분석. 비가동 횟수·장소는 믿을 만하고 지속 시간은 그렇지 않다는 결론."),
    Doc(G0, "인수인계: 12/2 작업 마무리, 12/3 시작용", "01_문서/1202_작업마무리_인수인계_12월3일시작용.md", "md", "ver1에 없던 문서. 12/3에 먼저 처리할 일과 남은 정리 (아직 커밋하지 않은 파일)."),
    Doc(G0, "12/3 팀 회의 안건", "01_문서/1202_팀회의_안건_12월3일회의.md", "md", "ver1에 없던 문서. ver2 방향 확정과 역할 분담, 스키마 동결 일정."),
    Doc(G0, "fetch_ridership_2026.py: 2026 이용 수집", "05_코드/fetch_ridership_2026.py", "code", "ver2 신규. OA-12914 일별, OA-12252 월별 시간대 승하차 원본 저장."),
    Doc(G0, "fetch_datagokr.py: 공공데이터포털 수집", "05_코드/fetch_datagokr.py", "code", "ver2 신규. 행정동별 연령별 인구(15108072), 공단 승강기정보(15151209) 원본 저장."),
    Doc(G0, "validate_profile_2026.py: 시간대 패턴 검증", "05_코드/validate_profile_2026.py", "code", "ver2 신규. 2025 시간대 모양을 2026에 빌려 써도 되는지 상관계수로 확인."),
    Doc(G0, "compare_outage_metrics.py: 고장 지표 비교", "05_코드/compare_outage_metrics.py", "code", "ver2 신규. 같은 비가동 이력을 여러 기준(시간·횟수·날 수·피크)으로 세면 순위가 어떻게 달라지는지 비교."),
    Doc(G0, "고장 지표 비교 결과", "04_결과/csv/회의자료/고장지표_비교.csv", "csv", "ver2 신규. compare_outage_metrics.py 출력, 12/3 회의 자료."),
    Doc(G0, "시간대 모양 월별 요약", "04_결과/csv/검증/시간대모양_월별요약.csv", "csv", "ver2 신규. validate_profile_2026.py 출력, 월별 상관·규모 비율."),
    Doc(G0, "고장 정제 규칙 (팀원)", "01_문서/1206_고장정제_규칙.md", "md", "12/6 반영. 고장 구간을 지우지 않고 표시만 하는 규칙 R1~R6과 outage_flagged.csv 열 설명."),
    Doc(G0, "고장 데이터 일괄 종료 분석", "01_문서/1206_고장데이터_일괄종료_분석.md", "md", "12/6. 일괄 종료는 원천 기록 방식이다(두 API 대조). 횟수·시작 시각은 쓰고 보수 시간은 상한으로만."),
    Doc(G0, "preprocess_outage.py: 고장 정제", "05_코드/preprocess_outage.py", "code", "12/6 신규. 팀원 노트북의 규칙을 정제 단계로 옮김 → 2_정제/outage_flagged.csv."),
    Doc(G0, "analyze_batch_end.py: 일괄 종료 분석", "05_코드/analyze_batch_end.py", "code", "12/6 신규. 시각별 상태 변화, 일괄 종료 목록, 두 API 시차 → 04_결과/csv/고장분석/."),
    Doc(G0, "일괄 종료 목록", "04_결과/csv/고장분석/일괄종료_목록.csv", "csv", "12/6 신규. analyze_batch_end.py 출력, 복구 40건 이상 회차의 구성."),
    Doc(G0, "기기 단위 구현 범위 결정 (12/7)", "01_문서/1207_기기단위_구현범위_결정.md", "md", "역사 단위에서 승강기 한 대 단위로 바꾼 범위. 공단 제원 연결, 등급 규칙(가중 점수 대신 CASE), 뷰 5개."),
    Doc(G0, "기기 단위 전환 변경 요약 (12/7)", "01_문서/1207_기기단위_전환_변경요약.md", "md", "테이블·뷰·코드별 바뀐 점. 수치 일부는 12/7 재적재 전 값이라 최신 수치는 대시보드.html을 본다."),
    Doc(G0, "대시보드 최종판 개편 결정 (12/7)", "01_문서/1207_대시보드_최종판_개편_결정.md", "md", "제출용 대시보드.html을 '서비스'와 'DB 구현' 두 노선 메뉴로 다시 짠 이유와 화면 구성."),
    # 1. 먼저 읽기
    Doc("1. 먼저 읽기", "현재 상태", "01_문서/현재_상태.md", "md", "지금 상태, 설계 규칙, 팀에서 정할 것. 가장 먼저 읽는다."),
    Doc("1. 먼저 읽기", "본 프로젝트 README", "README.md", "md", "0~5단계 할 일·담당·완료 여부, 실행 방법, 산출물 위치."),
    Doc("1. 먼저 읽기", "구현 정리: 파이프라인 단계별", "01_문서/1117_구현정리_파이프라인단계별.md", "md", "수집→정제→적재→분석→화면 ①~⑩ 단계의 구현 내용과 한계."),
    Doc("1. 먼저 읽기", "진행 기록", "01_문서/진행기록.md", "md", "날짜별 결정과 오류 해결. 설계를 바꾼 이유가 여기 있다."),
    # 2. 설계
    Doc("2. 설계 문서", "00 API 확인", "02_설계/00_API확인.md", "md", "수집 대상 API 3종의 필드·건수·키 확인 결과."),
    Doc("2. 설계 문서", "00 데이터 검사", "02_설계/00_데이터검사.md", "md", "파일 데이터의 행 수·결측·역명 표기 차이."),
    Doc("2. 설계 문서", "01 요구사항 명세서", "02_설계/01_요구사항명세서.md", "md", "세 질문(Q1~Q3)과 기능·데이터 요구."),
    Doc("2. 설계 문서", "02 E-R 다이어그램", "02_설계/02_ER다이어그램.md", "md", "개체·관계 설계."),
    Doc("2. 설계 문서", "03 릴레이션 스키마", "02_설계/03_릴레이션스키마.md", "md", "PK/FK와 E-R 변환 규칙."),
    Doc("2. 설계 문서", "04 정규화", "02_설계/04_정규화.md", "md", "이상현상 예시와 1NF→BCNF 검증."),
    Doc("2. 설계 문서", "05 물리 스키마", "02_설계/05_물리스키마.md", "md", "타입·CHECK·인덱스·테이블 명세서."),
    Doc("2. 설계 문서", "06 테스트", "02_설계/06_테스트.md", "md", "질의 손계산 대조, 제약 위반, 단위 테스트."),
    Doc("2. 설계 문서", "07 설계 근거 추적표", "02_설계/07_설계근거_추적표.md", "md", "설계 결정마다 강의 개념·쪽수와 우리 데이터 예. 발표 예상 질문 포함."),
    Doc("2. 설계 문서", "ERD 그림 (20개 테이블)", "02_설계/ERD.png", "image", "draw_erd.py가 DB 스키마에서 생성. 기기 단위 전환으로 승강기 일련번호·공단 제원·군집 결과 테이블을 더해 20개가 되었다."),
    Doc("2. 설계 문서", "개념적 E-R 그림 (첸 표기)", "02_설계/ER_개념_첸표기.png", "image", "draw_er_chen.py가 강의 표기로 생성."),
    # 3. SQL
    Doc("3. SQL", "01 스키마(DDL)", "03_sql/01_schema.sql", "sql", "실행하면 DB를 지우고 새로 만든다. 주의."),
    Doc("3. SQL", "02 무결성 점검", "03_sql/02_checks.sql", "sql", "모두 0이면 정상."),
    Doc("3. SQL", "03 질문별 질의", "03_sql/03_queries.sql", "sql", "기기 단위 Q1~Q3(Q3-1a 엘리베이터·Q3-1b 에스컬레이터 최우선 목록), 역사 단위 보조 질의 S-1~S-7, 부록 A-1(기기 군집 요약)."),
    Doc("3. SQL", "04 뷰", "03_sql/04_views.sql", "sql", "대시보드·질문 3용 뷰 21개(기기 단위 v_unit_priority·v_unit_outage·v_outage_flagged, 역 단위 v_ev_cut·v_priority 등)."),
    Doc("3. SQL", "05 제약조건 위반 테스트", "03_sql/05_constraint_tests.sql", "sql", "모두 ERROR여야 정상."),
    # 4. 코드 (데이터 흐름 순서)
    Doc("4. 프로그램", "collect.py: 수집", "05_코드/collect.py", "code", "API 원본을 매시 스냅샷으로 저장 (서버 수집 담당 세션 관리)."),
    Doc("4. 프로그램", "fetch_reference.py: 기준 정보", "05_코드/fetch_reference.py", "code", "기준·이력 API 1회 내려받기."),
    Doc("4. 프로그램", "preprocess.py: 정제", "05_코드/preprocess.py", "code", "원본 → 07_데이터/2_정제/*.csv, 역사 묶음, 비가동 구간 계산."),
    Doc("4. 프로그램", "load_db.py: 적재", "05_코드/load_db.py", "code", "CSV → MySQL, 시간대 프로필 계산."),
    Doc("4. 프로그램", "db.py: 질의 모듈", "05_코드/db.py", "code", "화면이 쓰는 매개변수 질의."),
    Doc("4. 프로그램", "analysis.py: 군집 분석 (부록)", "05_코드/analysis.py", "code", "기기 위험군 군집(연식·검사 지적·고장 횟수). 정비 우선순위는 SQL 뷰 v_unit_priority의 규칙 등급이 정하고, 군집은 위험군 설명용이다."),
    Doc("4. 프로그램", "visualize.py: 그림", "05_코드/visualize.py", "code", "04_결과/그림/*.png 생성 (Q1·Q2 그림과 부록 군집 그림)."),
    Doc("4. 프로그램", "app.py: 대시보드", "05_코드/app.py", "code", "Streamlit 3개 화면: 교통약자, 역 관리자, 데이터·수집 현황 (MySQL 필요). 수집 기간에 운영하던 화면이고, 제출용 화면은 대시보드.html이다."),
    Doc("4. 프로그램", "export_dashboard_html.py: 제출용 대시보드", "05_코드/export_dashboard_html.py", "code", "DB를 한 번 읽어 저장소 맨 위 대시보드.html(서버 없이 열리는 한 파일)을 만든다. 숫자는 모두 여기서 DB로 센다."),
    Doc("4. 프로그램", "dashboard_story.py: 대시보드 서술", "05_코드/dashboard_story.py", "code", "대시보드.html의 고정 서술(층 구성, 원천 데이터 13종, 연결 키, 정제 규칙, 한계). 숫자는 넣지 않는다."),
    Doc("4. 프로그램", "draw_erd.py: ERD", "05_코드/draw_erd.py", "code", "스키마 → ERD.png."),
    Doc("4. 프로그램", "draw_er_chen.py: 개념적 E-R", "05_코드/draw_er_chen.py", "code", "개체·관계표 → ER_개념_첸표기.png."),
    Doc("4. 프로그램", "run_collect.cmd", "run_collect.cmd", "code", "스케줄러가 매시 실행하는 배치 파일."),
    # 5. 결과
    Doc("5. 결과", "Q1 시간대별 고령 이용 비중", "04_결과/그림/q1_hourly_senior_pct.png", "image", "질문 1."),
    Doc("5. 결과", "Q1 고령 이용 상위 역사", "04_결과/그림/q1_top_complexes.png", "image", "질문 1."),
    Doc("5. 결과", "Q2 비가동 상위 역", "04_결과/그림/q2_outage_top.png", "image", "질문 2."),
    Doc("5. 결과", "부록 군집 지도", "04_결과/그림/q3_cluster_map.png", "image", "(ver1 본문 → ver2 부록) visualize.py가 그린 군집 그림."),
    Doc("5. 결과", "부록 군집 프로필", "04_결과/그림/q3_cluster_profile.png", "image", "(ver1 본문 → ver2 부록) visualize.py가 그린 군집 그림."),
    Doc("5. 결과", "부록 군집 산점도", "04_결과/그림/q3_cluster_scatter.png", "image", "(부록) 기기별 설치 후 경과 × 고장 횟수, 색은 군집."),
    Doc("5. 결과", "군집 요약", "04_결과/csv/군집/cluster_summary.csv", "csv", "(ver1 본문 → ver2 부록) 군집별 평균 지표."),
    Doc("5. 결과", "k 선정 근거", "04_결과/csv/군집/cluster_k_selection.csv", "csv", "(ver1 본문 → ver2 부록) k별 실루엣."),
    Doc("5. 결과", "군집 진단 (안정성·비교)", "04_결과/csv/군집/cluster_diagnostics.csv", "csv", "(ver1 본문 → ver2 부록) k별 실루엣, 시드·부분표본 ARI, Ward 비교."),
    Doc("5. 결과", "군집 지표 상관", "04_결과/csv/군집/cluster_feature_corr.csv", "csv", "(ver1 본문 → ver2 부록) 입력 지표 사이 상관 행렬."),
]

# (분류, 이름, URL, 설명). 서울 열린데이터광장·공공데이터포털은 데이터셋 ID 기준 주소다.
SEOUL = "https://data.seoul.go.kr/dataList/{}/S/1/datasetView.do"
LINKS: list[tuple[str, str, str, str]] = [
    ("팀", "팀 공유 노션", "https://app.notion.com/p/4081341ea0178159b937ee1954358343", "할 일·회의록·의사결정·데이터 출처"),
    ("실행", "대시보드 (로컬)", "http://localhost:8501", "uv run streamlit run 03_본프로젝트/05_코드/app.py"),
    ("실행", "읽기 가이드 (로컬)", "http://localhost:8502", "uv run streamlit run 03_본프로젝트/05_코드/guide_app.py --server.port 8502"),
    ("수집 API", "OA-15994 승강기 가동현황", SEOUL.format("OA-15994"), "SeoulMetroFaciInfo, 매시 수집"),
    ("수집 API", "OA-22740 엘리베이터 현황", SEOUL.format("OA-22740"), "getWksnElvtr, 매시 수집"),
    ("수집 API", "OA-22122 출입구 임시폐쇄", SEOUL.format("OA-22122"), "TbSubwayLineDetail, 매시 수집"),
    ("파일·기준", "OA-22483 노인 승하차 2025", SEOUL.format("OA-22483"), "Q1 고령 수요"),
    ("파일·기준", "OA-12921 전체 승하차", SEOUL.format("OA-12921"), "Q1 전체 이용"),
    ("파일·기준", "OA-13305 역사 심도", SEOUL.format("OA-13305"), "군집 지표(부록)·질문 3 깊이 지표"),
    ("파일·기준", "OA-15442", SEOUL.format("OA-15442"), "기준 정보"),
    ("파일·기준", "OA-22534", SEOUL.format("OA-22534"), "기준 정보"),
    ("파일·기준", "OA-12514 승강기 길이·높이", SEOUL.format("OA-12514"), "승강기 속성"),
    ("파일·기준", "OA-13290 환승 거리", SEOUL.format("OA-13290"), "군집 지표(부록)"),
    ("ver2 자료", "OA-12914 2026 일별 이용", SEOUL.format("OA-12914"), "CardSubwayStatsNew. 역 × 날짜 승하차, 비가동 기간의 실제 이용 규모 (ridership_daily)"),
    ("ver2 자료", "OA-12252 월별 시간대 이용", SEOUL.format("OA-12252"), "CardSubwayTime. 2025 시간대 패턴을 2026에 빌려 써도 되는지 검증"),
    ("ver2 자료", "행정동별 성/연령별 주민등록 인구 (15108072)", "https://www.data.go.kr/data/15108072/openapi.do", "서울 월별 연령대 인구, 고령화 보정 배율 (population_senior)"),
    ("ver2 자료", "승강기정보 (15151209)", "https://www.data.go.kr/data/15151209/openapi.do", "한국승강기안전공단 승강기정보 및 검사이력, 제원 정보(원본 저장만)"),
    ("공공데이터포털", "승하차 파일 (15048032)", "https://www.data.go.kr/data/15048032/fileData.do", "OA-12921 원본 파일"),
    ("공공데이터포털", "역사심도 파일 (15071319)", "https://www.data.go.kr/data/15071319/fileData.do", "OA-13305 원본 파일"),
    ("도구 문서", "Streamlit", "https://docs.streamlit.io/", "대시보드 프레임워크"),
    ("도구 문서", "uv", "https://docs.astral.sh/uv/", "패키지·가상환경 관리"),
    ("도구 문서", "MySQL 8.4 레퍼런스", "https://dev.mysql.com/doc/refman/8.4/en/", "DB"),
    ("도구 문서", "scikit-learn KMeans", "https://scikit-learn.org/stable/modules/clustering.html#k-means", "군집 분석"),
]

READING_ORDER = [
    "ver1(main 브랜치)만 보고 싶으면 main 브랜치에서 읽기 가이드를 만든다. 이 가이드는 ver2 기준이다.",
    "01_문서/1202_목적_재정의_고장의_무게_결정.md로 ver2의 목적(고장 1건의 무게)과 세 질문의 사슬을 파악한다.",
    "01_문서/현재_상태.md와 01_문서의 인수인계 문서로 현재 상태, 새 데이터, 남은 일을 확인한다.",
    "02_설계/01 → 03 → 05 순서로 질문, 릴레이션, 물리 스키마를 본다. ERD.png(20개 테이블)를 옆에 둔다. 왜 그렇게 설계했는지는 02_설계/07 추적표에서 강의 쪽수로 확인한다.",
    "03_sql/04_views.sql(v_unit_priority)과 03_queries.sql(Q3-1a·Q3-1b 기종별 최우선 목록)로 질문 3이 DB에서 무엇을 꺼내는지 본다. 군집은 부록 A-1이다.",
    "05_코드/preprocess.py → load_db.py → db.py → app.py 순서로 코드를 읽고, ver2 신규 스크립트(fetch_ridership_2026, fetch_datagokr, validate_profile_2026, compare_outage_metrics)를 본다.",
    "01_문서/진행기록.md에서 설계를 바꾼 이유를 확인한다.",
]
