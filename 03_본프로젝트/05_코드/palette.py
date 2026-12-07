"""범주 색 팔레트(streamlit에 의존하지 않는 순수 상수). theme.py(대시보드)와 visualize.py(정적 그림)가 같이 쓴다.

dataviz 기준 범주 팔레트의 고정 순서(순환 금지, 8색 이내). 밝은·어두운 화면은 같은 색상 계열의 단계를 따로 둔다.
"""

SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
SERIES_DARK = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767"]

# 서울 지하철 1~8호선 노선 색(대시보드.html의 호선 배지·노선도 메뉴 전용, 데이터 색으로 쓰지 않는다).
LINE_COLORS = {1: "#0052a4", 2: "#00a84d", 3: "#ef7c1c", 4: "#00a5de", 5: "#996cac", 6: "#cd7c2f", 7: "#747f00", 8: "#e6186c"}
# 대시보드.html 메뉴의 두 노선. 데이터 강조색(노인 파랑·강조 주황)과 겹치지 않게 2호선 녹색·5호선 보라를 빌린다.
ROUTE_COLORS = {"db": "#00a84d", "service": "#996cac"}


def badge_ink(bg: str) -> str:
    """배지 바탕색 위 글자색: 흰색과 검정 중 대비가 큰 쪽(theme.contrast_ratio와 같은 WCAG 식)."""
    def lum(h: str) -> float:
        c = [int(h.lstrip("#")[i: i + 2], 16) / 255 for i in (0, 2, 4)]
        c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    lb = lum(bg)
    return "#ffffff" if (1.05 / (lb + 0.05)) >= ((lb + 0.05) / 0.05) else "#0b0b0b"
