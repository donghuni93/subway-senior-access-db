"""정적 대시보드(대시보드.html) 원본 점검. DB 없이 돈다.

템플릿 자리표시자, 노선·호선 배지 색 대비, dashboard_story의 층 구성과 화면 이름을 확인한다.
숫자 대조는 export_dashboard_html.py가 DB로 세므로 여기서 하지 않는다.
"""

import re
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "05_코드"
sys.path.insert(0, str(SRC))
import dashboard_story as story
from palette import LINE_COLORS, ROUTE_COLORS, badge_ink
from theme import contrast_ratio

TEMPLATE = (SRC / "dashboard_template.html").read_text(encoding="utf-8")
PLACEHOLDER = "/*__DATA__*/null"  # export_dashboard_html.PLACEHOLDER와 같아야 한다


def test_template_has_one_placeholder():
    assert TEMPLATE.count(PLACEHOLDER) == 1


def test_template_needs_no_network():
    """CDN·웹폰트 없이 열려야 한다(제출 파일 한 개로 동작)."""
    assert not re.search(r"""(src|href)\s*=\s*["']https?://""", TEMPLATE)
    assert "@import" not in TEMPLATE and "@font-face" not in TEMPLATE


@pytest.mark.parametrize("bg", list(LINE_COLORS.values()) + list(ROUTE_COLORS.values()))
def test_badge_ink_contrast(bg):
    """호선 배지·노선 이름표는 큰 굵은 글자라 WCAG 큰 글자 기준 3:1 이상이어야 한다."""
    assert contrast_ratio(bg, badge_ink(bg)) >= 3.0


def test_route_colors_differ_from_data_colors():
    """노선 색은 데이터 강조색(노인 파랑·강조 주황)과 겹치지 않는다."""
    assert not {"#1c5cab", "#d95926", "#8a8984"} & set(ROUTE_COLORS.values())


def test_layers_cover_20_tables_once():
    tables = [t for _, _, ts in story.LAYERS for t in ts]
    assert len(story.LAYERS) == 5
    assert len(tables) == 20 and len(set(tables)) == 20


def test_every_table_has_a_role():
    tables = {t for _, _, ts in story.LAYERS for t in ts}
    assert tables <= set(story.TABLE_ROLE)


def test_menu_lists_every_screen_once():
    """노선도 메뉴(ROUTES)의 역과 화면 함수(PAGES)가 일대일로 맞아야 한다."""
    stations = re.findall(r'stations:\s*\[([^\]]*)\]', TEMPLATE)
    ids = [s for block in stations for s in re.findall(r'"(\w+)"', block)]
    pages = set(re.findall(r"PAGES\.(\w+)\s*=", TEMPLATE))
    assert len(ids) == len(set(ids))
    assert set(ids) | {"overview"} == pages


def test_template_has_one_font_placeholder():
    """글꼴(@font-face)은 export가 이 자리에 넣는다. 템플릿 자체에는 글꼴 파일이 없다."""
    assert TEMPLATE.count("/*__FONT__*/") == 1
