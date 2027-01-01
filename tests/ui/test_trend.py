"""js/trend.js: the key moments of a game and the chart of White's chance to win."""
import re

import pytest

from tests.ui.conftest import CSP, DESKTOP, PHONE

BLANK = """<!DOCTYPE html><html lang="it"><meta charset="utf-8">
<link rel="stylesheet" href="/css/app.css"><link rel="stylesheet" href="/css/summary.css">
<script src="/js/theme.js"></script><script defer src="/js/i18n.js"></script><script defer src="/js/lang/it.js"></script><script defer src="/js/lang/en.js"></script><script defer src="/js/core.js"></script><script defer src="/js/icons.js"></script>
<script defer src="/js/trend.js"></script><div id="chart"></div></html>"""

DRAW = """([analysis, cursor]) => {
  window.picked = [];
  drawTrend(document.getElementById("chart"), { analysis, cursor, onPick: (index) => picked.push(index) });
}"""
MARKS = """() => [...document.querySelectorAll("#chart .tag")].map((el) => {
  const r = el.getBoundingClientRect();
  return [r.left, r.top, r.right, r.bottom];
})"""


def game(series, classes=None):
    """An analysis with only what trend.js reads: White's percentages, and the class of some moves by index."""
    moves = [{"ply": i + 1, "move_number": i // 2 + 1, "color": "black" if i % 2 else "white", "san": "Qd6",
              "classification": (classes or {}).get(i, "good")} for i in range(len(series))]
    points = [{"ply": m["ply"], "wp_white": wp, "classification": m["classification"], "color": m["color"]}
              for m, wp in zip(moves, series)]
    return {"moves": moves, "wp_series": points}


def wave(plies):
    return [50 + (i * 7 % 40) - 20 + i % 2 * 5.5 for i in range(plies)]


@pytest.fixture
def chart(page, base_url):
    """Draws an analysis in a box of the given size and returns the page."""
    page.route("**/trend.html", lambda route: route.fulfill(
        body=BLANK, content_type="text/html", headers={"Content-Security-Policy": CSP}))
    page.goto(f"{base_url}/trend.html")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def draw(analysis, cursor=None, width=360, height=240):
        resize(page, width, height)
        page.evaluate(DRAW, [analysis, cursor])
        return page
    yield draw
    assert not errors


def resize(page, width, height):
    page.evaluate("([w, h]) => Object.assign(document.getElementById('chart').style, {width: w + 'px', height: h + 'px'})",
                  [width, height])


def plot(page):
    return page.locator("#chart .trend-plot").bounding_box()


def rects(page, selector):
    return page.evaluate("""(selector) => [...document.querySelectorAll(selector)].map((el) => {
      const r = el.getBoundingClientRect();
      return [r.left, r.top, r.right, r.bottom];
    })""", selector)


def overlapping(boxes):
    return [(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:]
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]]


def outside(boxes, box):
    return [b for b in boxes if b[0] < box["x"] or b[1] < box["y"]
            or b[2] > box["x"] + box["width"] or b[3] > box["y"] + box["height"]]


def key_moments(page, analysis):
    """The indexes of the key moments, which must be the very objects of `moves`."""
    return page.evaluate("(analysis) => keyMoments(analysis).map((move) => analysis.moves.indexOf(move))", analysis)


def test_the_key_moments_are_the_brilliant_ones_then_the_widest_jumps(chart):
    page = chart(game([]))
    series, classes = zip(
        (60.1, "mistake"),     # 10.1 from the 50 of the start, which floats make 10.100000000000001
        (60.2, "brilliant"),   # 0.1
        (62.2, "great"),       # 2.0, out
        (40.0, "good"),        # 22.2, but not a class that counts
        (70.0, "blunder"),     # 30.0
        (59.9, "miss"),        # 10.1
        (54.9, "mistake"),     # 5.0, out
        (44.9, "inaccuracy"),  # 10.0, does not count
        (56.9, "great"),       # 12.0
        (57.0, "brilliant"),   # 0.1
        (46.9, "blunder"),     # 10.1: ties with two earlier ones, out
        (66.9, "mistake"),     # 20.0
        (81.9, "miss"),        # 15.0
    )
    assert key_moments(page, game(series, dict(enumerate(classes)))) == [0, 1, 4, 5, 8, 9, 11, 12]


def test_more_than_eight_brilliant_moves_and_no_moves(chart):
    page = chart(game([]))
    series = [51, 53, 56, 60, 65, 71, 78, 86, 95]
    assert key_moments(page, game(series, dict.fromkeys(range(9), "brilliant"))) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert key_moments(page, game([])) == []
    assert key_moments(page, game([50, 20], {1: "blunder"})) == [1]


@pytest.mark.parametrize("plies", [0, 1, 300])
def test_any_length_of_game_is_one_curve(chart, plies):
    page = chart(game(wave(plies)), cursor=plies - 1, width=300)
    assert page.locator("#chart svg").get_attribute("role") == "img"
    assert page.locator("#chart svg").get_attribute("aria-label")
    assert page.locator("#chart .trend-area").count() == page.locator("#chart .trend-half").count() == 1
    assert "NaN" not in page.locator("#chart").inner_html()
    assert page.locator("#chart *").count() < 40
    assert page.locator("#chart [tabindex], #chart button").count() == 0


def test_an_empty_chart_answers_no_click(chart):
    page = chart(game([]), cursor=-1)
    page.locator("#chart").click()
    page.locator("#chart").hover()
    assert page.evaluate("picked") == []
    assert page.locator("#chart .trend-tip").is_hidden()


def test_a_click_gives_the_nearest_move(chart):
    page = chart(game(wave(10)), width=364)
    box = plot(page)

    def click(x, y=20):
        page.mouse.click(box["x"] + x, box["y"] + y)
        return page.evaluate("picked.pop()")
    assert click(3) == 0  # the start position is no move
    assert click(box["width"] - 3, box["height"] - 3) == 9
    assert click(2 + 36 * 4 + 15) == 3
    assert click(2 + 36 * 4 + 22) == 4
    page.mouse.click(box["x"] + 2 + 36 * 7, box["y"] + box["height"] + 12)  # on the numbers
    assert page.evaluate("picked") == [6]


@pytest.mark.parametrize("at", [[4], [30, 31, 32], [73, 75], [0, 1], [27, 28, 29, 30, 31]])
def test_a_symbol_stands_for_its_move_wherever_it_is(chart, at):
    page = chart(game(wave(76), dict.fromkeys(at, "blunder")), width=314)
    for index, (left, top, right, bottom) in zip(at, page.evaluate(MARKS), strict=True):
        page.mouse.click((left + right) / 2, (top + bottom) / 2)
        assert page.evaluate("picked.pop()") == index
        number = f"{index // 2 + 1}{'…' if index % 2 else '.'} "
        assert page.locator("#chart .trend-tip").text_content().startswith(number)


@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True)
@pytest.mark.parametrize("width, height", [(320, 200), (1100, 270)])
@pytest.mark.parametrize("plies, at", [
    (76, [28, 37, 43, 53, 62]),
    (80, range(30, 38)),         # eight in a row
    (300, range(292, 300)),      # eight in four points, at the edge
    (8, range(8)),
])
def test_the_symbols_stay_apart_and_inside(chart, width, height, plies, at):
    for series in (wave(plies), [100] * plies, [0] * plies):
        page = chart(game(series, dict.fromkeys(at, "mistake")), width=width, height=height)
        marks = page.evaluate(MARKS)
        assert len(marks) == len(at)
        assert overlapping(marks) == []
        assert outside(marks, plot(page)) == []


@pytest.mark.parametrize("plies, width", [(1, 300), (5, 320), (76, 311), (76, 1100), (300, 300), (300, 1100)])
def test_the_move_numbers_do_not_touch(chart, plies, width):
    page = chart(game(wave(plies)), width=width)
    numbers = page.locator("#chart .trend-numbers span").all_inner_texts()
    assert numbers[0] == "1" and numbers[-1] == str((plies + 1) // 2)
    assert numbers == sorted(set(numbers), key=int)
    boxes = rects(page, "#chart .trend-numbers span")
    assert overlapping([[a - 4, b, c + 4, d] for a, b, c, d in boxes]) == []
    assert outside(boxes, page.locator("#chart").bounding_box()) == []
    assert page.evaluate("getComputedStyle(document.querySelector('.trend-numbers')).fontSize") == "14px"


def test_the_numbers_are_sparse_but_in_a_short_game(chart):
    def numbers(plies):
        return chart(game(wave(plies)), width=1100).locator("#chart .trend-numbers span").all_inner_texts()
    assert numbers(24) == [str(n) for n in range(1, 13)]
    assert numbers(26) == ["1", "5", "10", "13"]
    assert numbers(76) == ["1", "5", "10", "15", "20", "25", "30", "35", "38"]


@pytest.mark.parametrize("page", [DESKTOP], indirect=True)
def test_the_label_under_the_mouse(chart):
    page = chart(game([50] * 27 + [32.4] + [50] * 12, {27: "mistake"}), width=364)
    box = plot(page)
    tip = page.locator("#chart .trend-tip[data-overlay]")
    assert tip.is_hidden()
    page.mouse.move(box["x"] + 2 + 252, box["y"] + 30)
    assert tip.text_content() == "14… ♛donna d6, Errore, 32%"  # the name of the piece is for the screen reader
    for x in (3, box["width"] - 3):
        page.mouse.move(box["x"] + x, box["y"] + 30)
        assert outside(rects(page, ".trend-tip"), box) == []
    assert tip.inner_text().startswith("20… ")
    page.mouse.move(box["x"] + 200, box["y"] + box["height"] + 200)
    assert tip.is_hidden()


def test_the_chart_follows_its_box_with_one_observer(chart, page):
    page.add_init_script("""const Real = ResizeObserver; window.observers = 0;
      window.ResizeObserver = class extends Real { constructor(run) { super(run); window.observers += 1; } };""")
    page.reload()
    for cursor in (0, 1, 2):
        chart(game(wave(40), {20: "blunder"}), cursor=cursor)
    assert page.evaluate("observers") == 1
    for width, height in ((700, 300), (250, 180)):
        resize(page, width, height)
        page.wait_for_function("(w) => document.querySelector('.trend-half').getAttribute('d').endsWith(`H${w}`)",
                               arg=width - 4)
        assert plot(page)["width"] == width
        assert page.locator("#chart").bounding_box()["height"] == height
        assert outside(page.evaluate(MARKS), plot(page)) == []
    x = plot(page)["x"] + plot(page)["width"] - 3
    page.mouse.click(x, plot(page)["y"] + 5)
    assert page.evaluate("picked") == [39]  # one listener too


def test_a_chart_drawn_while_hidden_appears_when_shown(chart, page):
    page.evaluate("document.getElementById('chart').hidden = true")
    chart(game(wave(40)))
    page.evaluate("document.getElementById('chart').hidden = false")
    page.wait_for_selector("#chart .trend-area")


@pytest.mark.parametrize("cursor, x", [(None, None), (-1, 2.5), (0, 36), (9, 357.5)])
def test_the_current_move_has_its_line(chart, cursor, x):
    page = chart(game(wave(10)), cursor=cursor, width=364)
    lines = page.locator("#chart .trend-cursor")
    assert lines.count() == (0 if cursor is None else 1)
    if cursor is not None:
        assert float(re.match(r"M([\d.]+)", lines.get_attribute("d"))[1]) == x
