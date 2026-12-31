"""check() of layout.py on pages written here: a right one, one per defect, and the ones it must leave alone."""
import pytest

from tests.ui.layout import check

pytest.importorskip("playwright.sync_api")

STYLE = """
body { margin: 0; font: 16px/1.5 sans-serif; }
main { padding: 16px; }
p { margin: 0 0 16px; }
button, input, select { font: inherit; min-width: 48px; height: 48px; box-sizing: border-box; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; white-space: nowrap; clip-path: inset(50%); }
"""
LONG = "Abcdefghijklmnopqrstuvwxyzabcd " * 8


def problems(page, body, size=(390, 844), **options):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.set_content(f"<!DOCTYPE html><style>{STYLE}</style>{body}")
    return check(page, **options)


def assert_one(found, *words):
    assert len(found) == 1, found
    assert all(word in found[0] for word in words), found


def test_a_right_page_has_no_problems(page):
    assert problems(page, """<main><h1>Title</h1><p>Some text.</p>
        <label>Name <input></label> <select><option>One</option></select>
        <p><button>One</button> <button>Two</button></p></main>""") == []


@pytest.mark.parametrize("body, words", [
    ('<div style="position:absolute; left:350px; top:0; width:80px">out</div>', ["40px past the right"]),
    ('<div style="position:fixed; left:0; bottom:-20px">below</div>', ["'below'", "20px past the bottom"]),
    ('<div style="position:absolute; left:-30px; top:0">gone</div>', ["30px past the left"]),
], ids=["right", "bottom", "left"])
def test_an_element_out_of_the_window(page, body, words):
    found = problems(page, body, scrolls=True)
    assert any(all(word in line for word in words) for line in found), found


def test_a_page_that_scrolls_sideways(page):
    found = problems(page, '<div style="width:500px; height:20px"></div>')
    assert any("110px wider than the window" in line for line in found), found


def test_a_page_that_scrolls_down(page):
    body = '<div style="height:1000px"></div><p>end</p>'
    assert any("taller than the window" in line for line in problems(page, body))
    assert problems(page, body, scrolls=True) == []


def test_text_over_text(page):
    assert_one(problems(page, '<main><p>first line</p><p style="margin-top:-36px">second line</p></main>'),
               "'first line'", "overlaps", "'second line'")


def test_a_control_over_a_control(page):
    assert_one(problems(page, """<main style="display:flex"><button aria-label="a" id="a"></button>
        <button aria-label="b" id="b" style="margin-left:-20px"></button></main>"""), "#a", "overlaps", "#b")


def test_text_over_the_board(page):
    assert_one(problems(page, """<div class="board" style="width:300px; height:300px"></div>
        <p style="margin-top:-20px">under the board</p>"""), "'under the board'", "overlaps")


@pytest.mark.parametrize("style", [
    "width:100px; overflow:hidden; white-space:nowrap",
    "width:100px; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; display:flex",  # no dots in a flex box
    "height:30px; overflow:hidden",
    "width:20px; overflow:hidden; white-space:nowrap; text-overflow:ellipsis",  # not even the dots fit
], ids=["width", "flex", "height", "squeezed"])
def test_cut_text(page, style):
    assert_one(problems(page, f'<main><div id="box" style="{style}">{LONG}</div></main>'), "cut off by", "#box")


def test_the_tail_of_a_letter_is_cut_by_a_tight_line(page):
    body = '<main><h1 style="margin:0; font-size:40px; line-height:{}; overflow:hidden">{}</h1></main>'
    assert_one(problems(page, body.format(1, "Happy")), "'Happy'", "cut off by")
    assert problems(page, body.format(1.2, "Happy")) == []
    assert problems(page, body.format(1, "+1.3")) == []


def test_a_control_pushed_out_of_a_box_that_hides_it(page):
    assert_one(problems(page, """<div id="box" style="height:40px; overflow:hidden"><div style="height:60px"></div>
        <button>lost</button></div>""", size=(390, 844)), "'lost'", "cut off by", "#box")


def test_the_choice_of_a_select_is_cut(page):
    body = '<main><select id="month" style="width:{}px"><option>One</option><option selected>September 2026</option></select></main>'
    assert_one(problems(page, body.format(100)), "'September 2026'", "is cut", "#month")
    assert problems(page, body.format(200)) == []


def test_a_small_control(page):
    assert_one(problems(page, """<main style="display:flex; gap:2px"><button>a</button>
        <button id="next" style="min-width:0; width:31px; height:44px; padding:0">x</button><button>b</button></main>"""),
               "button 'x' (#next) is 31x44, 48 wanted")


def test_the_label_of_a_hidden_field_is_what_one_touches(page):
    assert_one(problems(page, """<main><button style="display:block">a</button><input type="radio" id="r" class="sr-only">
        <label for="r" style="display:block; height:20px">White</label><button style="display:block">b</button></main>"""),
               "label 'White'", "48 wanted")


def test_the_empty_space_around_a_control_counts(page):
    drawn = '<button style="height:44px; display:block; margin-top:{}px">{}</button>'
    row = f'<main style="display:flex; gap:8px">{drawn.format(0, "a")}{drawn.format(0, "b")}</main>'
    assert problems(page, row) == []
    stack = "<main>" + drawn.format(0, "a") + drawn + "</main>"
    assert problems(page, stack.format(4, "b")) == []
    assert problems(page, stack.format(0, "b")) == []  # 16px above the first and below the last
    button = '<button style="height:44px; display:block">{}</button>'
    tight = f"<main>{button.format('a')}{button.format('b')}{button.format('c')}</main>"
    assert_one(problems(page, tight), "'b'", "48x44, 48 wanted")  # 'a' and 'c' have the space around the list


@pytest.mark.parametrize("size", [(390, 844), (390, 699)], ids=["phone", "low"])
def test_room_around_a_control_does_not_make_up_for_less_than_24px(page, size):
    body = '<main style="padding:60px"><button aria-label="a" style="min-width:0; width:{}px; height:24px"></button></main>'
    assert_one(problems(page, body.format(23), size=size), "23x24, 24 wanted")
    assert problems(page, body.format(24), size=size) == []


def test_a_symbol_may_be_smaller_than_text(page):
    symbol = '<span role="img" aria-label="Blunder" style="font-size:10px">??</span>'
    assert problems(page, f"<main>{symbol}</main>") == []
    assert_one(problems(page, f'<main><p>{symbol}</p><p style="margin-top:-36px">text</p></main>'), "overlaps")


def test_text_that_spills_out_of_its_button(page):
    assert_one(problems(page, """<main style="padding:60px">
        <button style="width:60px; white-space:nowrap">Continuazione</button></main>"""),
               "text of button 'Continuazione'", "past its box")


@pytest.mark.parametrize("card, inside", [
    ("border:1px solid black", '<p style="white-space:nowrap">a line too long for it</p>'),
    ("background:white", '<button style="width:140px">go</button>'),
], ids=["text", "control"])
def test_what_spills_out_of_its_card(page, card, inside):
    assert_one(problems(page, f'<main><div id="card" style="width:100px; {card}">{inside}</div></main>'), "leaves", "#card")


@pytest.mark.parametrize("size, wanted", [
    ((390, 844), 48), ((390, 699), 36), ((899, 700), 36), ((900, 700), 48), ((800, 800), 48),
], ids=["phone", "low", "narrow", "wide", "square"])
def test_low_and_narrow_windows_want_less(page, size, wanted):
    found = problems(page, """<main style="display:flex"><button>b</button>
        <button style="width:40px; min-width:0; height:40px">a</button><button>c</button></main>""", size=size)
    if wanted == 48:
        assert_one(found, "48 wanted")
    else:
        assert found == []


@pytest.mark.parametrize("body, words", [
    ('<p style="font-size:13px">small</p>', ["'small'", "13px, 14 wanted"]),
    ('<p style="zoom:.75">zoomed</p>', ["12px, 14 wanted"]),
    ('<select style="font-size:13px"><option>One</option></select>', ["13px, 14 wanted"]),
    ('<div data-overlay style="font-size:11px">tiny</div>', ["11px, 12 wanted"]),
    ('<svg width="100" height="50" viewBox="0 0 200 100"><text x="10" y="50" font-size="16">chart</text></svg>',
     ["8px, 14 wanted"]),
], ids=["plain", "zoom", "field", "overlay", "svg"])
def test_small_text(page, body, words):
    if "zoom" in body and not page.evaluate("'currentCSSZoom' in document.body"):
        pytest.skip("this browser does not tell the zoom of an element")
    assert_one(problems(page, f"<main>{body}</main>"), *words)


def test_coordinates_and_overlays_may_be_12px(page):
    assert problems(page, """<main><cg-container style="display:block; position:relative; width:320px; height:320px">
        <cg-board style="display:block; width:320px; height:320px"></cg-board>
        <coords style="position:absolute; left:2px; top:2px; font-size:12px">8</coords></cg-container>
        <div data-overlay style="font-size:12px">!!</div></main>""") == []


def test_an_open_modal_is_all_that_counts(page):
    page.set_content("""<!DOCTYPE html><style>button { font: inherit }</style>
        <p style="font-size:10px">behind</p><div style="height:3000px"></div>
        <dialog><button style="width:100px; height:48px">Close</button><p style="font-size:13px">inside</p></dialog>""")
    page.evaluate("document.querySelector('dialog').showModal()")
    assert_one(check(page), "'inside'", "13px")


def test_a_fixed_bar_that_hides_the_end_of_the_page(page):
    body = """<main style="padding-bottom:{}px"><p>a</p><div style="height:900px"></div><p>the last line</p></main>
        <div style="position:fixed; bottom:0; width:100%; background:white"><button>Start</button></div>"""
    assert problems(page, body.format(60), scrolls=True) == []
    assert_one(problems(page, body.format(0), scrolls=True), "'the last line'", "overlaps")


FINE = {
    "nested scrolling list": f"""<main><div style="height:200px; overflow:auto"><ul>{'<li>row</li>' * 60}</ul>
        <div style="height:60px; overflow:auto">{'<p><button>go</button></p>' * 9}</div></div></main>""",
    "scrolled strip": f"""<main><div style="overflow-x:auto; white-space:nowrap">
        {'<button>move</button> ' * 30}</div></main>""",
    "ellipsis": f"""<main style="display:flex">
        <b style="min-width:0; overflow:hidden; white-space:nowrap; text-overflow:ellipsis"><span>{LONG}</span></b>
        <i>1500</i></main>""",
    "line clamp": f"""<main>
        <p style="display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden">{LONG}</p>
        </main>""",
    "tight lines": """<main><h1 style="font-size:40px; line-height:1; margin:0; padding-bottom:.25em; overflow:hidden">
        <span>Agjpq</span><br><span>Agjpq</span></h1></main>""",
    "inline link": """<main><p>Read the <a href="#x">full text</a> of the license, and
        <a href="#y">a second one that is long enough to go on to the next line</a> too.</p></main>""",
    "icon button": """<main><button aria-label="Flip the board">
        <svg width="20" height="20"><path d="M0 0h900v900z"/></svg></button></main>""",
    "closed dialog and details": """<main>
        <dialog><p style="font-size:9px">x</p><button style="height:9px">x</button></dialog>
        <details><summary style="height:48px">More</summary>
        <p style="font-size:9px">x</p><button style="height:9px">x</button></details></main>""",
    "hidden in other ways": """<main><p style="visibility:hidden; font-size:9px">a</p>
        <div style="opacity:0"><p style="font-size:9px">b</p></div><span class="sr-only" style="font-size:9px">spoken</span>
        <div style="height:0; overflow:hidden"><button>c</button></div></main>""",
    "float": f'<main><div style="float:left; width:80px; height:40px"><button>go</button></div><p>{LONG}</p></main>',
    "overlay": """<main><button style="width:100px">square</button>
        <span data-overlay style="position:relative; top:-20px; left:-20px">!!</span></main>""",
    "text kept in by its button": f"""<main>
        <button style="width:120px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis">{LONG}</button>
        <button style="width:120px; display:flex">
        <span style="min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis">{LONG}</span></button>
        <div tabindex="0" style="width:200px; height:60px; overflow:auto">{LONG * 4}</div></main>""",
    "wider than a box one does not see": """<main><div style="width:100px; border:1px solid transparent">
        <p style="white-space:nowrap">a line too long for it</p></div></main>""",
    "scrolled inside a card": f"""<main><div style="width:200px; border:1px solid black; overflow-x:auto">
        <p style="white-space:nowrap">{LONG}</p></div></main>""",
    "display contents": '<main><div style="display:contents"><p>kept</p></div></main>',
    "labels": """<main><button style="display:block">a</button>
        <label style="display:block; height:48px"><input type="checkbox" style="height:13px; min-width:0"> Yes</label>
        <button style="display:block">b</button></main>""",
    "board": """<main><div class="board" style="display:grid; grid-template-columns:repeat(8, 40px)">"""
             + '<button style="min-width:0; height:40px" aria-label="e4"></button>' * 16 + "</div></main>",
}


@pytest.mark.parametrize("body", FINE.values(), ids=FINE.keys())
def test_no_false_alarm(page, body):
    assert problems(page, body) == []


def test_a_sticky_bar_over_what_was_scrolled_under_it(page):
    rows = "<p>row of text</p>" * 60
    body = f'<div style="position:sticky; top:0; background:white"><button>Back</button></div><main>{rows}</main>'
    assert problems(page, body, scrolls=True) == []
    page.evaluate("scrollTo(0, 300)")
    assert check(page, scrolls=True) == []
    inner = f"""<div style="height:600px; overflow:auto" id="list">
        <div style="position:sticky; top:0; background:white">Head</div>{rows}</div>"""
    assert problems(page, inner) == []
    page.evaluate("document.getElementById('list').scrollTop = 300")
    assert check(page) == []
