"""The contrast of the colours the pages use, in both themes: 4.5:1 for text, 3:1 for what else has to be seen.

Left out: the borders of boxes, decoration, as a box differs from its ground.
"""
import pytest

from tests.ui.conftest import DESKTOP, HOLD, PHONE
from tests.ui.test_list_page import open_list
from tests.ui.test_moves import open_drawn, play, tagged
from tests.ui.test_review_page import explored, reject

pytest.importorskip("playwright.sync_api")

GROUNDS = ["bg", "card", "s2", "input", "sel"]
PETROL = ["petrol", "petrol-hover", "petrol-press"]
AMBER = ["amber", "amber-hover", "amber-press"]

# A name is a variable of app.css, of board.css or of puzzle.css; "bar:ring" is --ring as it is inside the bar.
TEXT = [(ink, ground) for ink in ("text", "text2", "title", "link") for ground in GROUNDS] + [
    *[("on-petrol", ground) for ground in PETROL],
    ("on-petrol2", "petrol"), ("on-petrol2", "petrol-press"),  # no light text on the hover colour
    *[("on-amber", ground) for ground in AMBER],
    ("petrol:title", "petrol"), ("amber:title", "amber"), ("dis-text", "dis"),
    ("coord-light", "square-light"), ("coord-dark", "square-dark"), ("coord-light", "square-from"), ("coord-light", "square-to"),
    ("coord-dark", "square-mate"),
    *[(points, ground) for points in ("up", "down") for ground in ("bg", "card")],
]
EDGES = [
    *[(line, ground) for line in ("ctrl", "link", "amber-line") for ground in ("bg", "card", "input")],
    ("petrol-line", "bg"), ("petrol-line", "card"), ("petrol:ctrl", "petrol"), ("on-petrol2", "petrol"),
    # the focus ring, which is also the edge of the tags and of the dots
    *[("ring", ground) for ground in GROUNDS], ("petrol:ring", "petrol"), ("amber:ring", "amber"),
    *[(place, ground) for place in ("bar:ring", "drawer:ring") for ground in (*PETROL, "amber")],
    # the engine's dot: in the bar and the drawer, and in the panels
    *[(dot, ground) for dot in ("ok", "amber", "tag-blunder") for ground in ("petrol", "card")],
    # the chart, on Black's side: the stems of the symbols, the half line and the line of the current move
    ("ctrl", "ev-b"), ("amber", "ev-b"),
    # the mated king, that has the edge of the pieces: Black's is filled with nearly the same ink
    ("coord-light", "square-mate"),
]

# The pairs that fall short and are accepted, each for its reason, with their ratio: any other one fails the test.
# The cream ring of the current destination, drawn inside its amber pill (its outer side still meets the petrol).
RING_ON_AMBER = [("bar:ring", "amber"), ("drawer:ring", "amber")]
ACCEPTED = {
    "light": {
        **{pair: 2.03 for pair in RING_ON_AMBER},
        # The dots: each has a ring that does stand out, and the state is written beside it.
        ("ok", "card"): 2.77, ("amber", "card"): 2.03, ("tag-blunder", "petrol"): 1.61,
    },
    "dark": {
        **{pair: 1.84 for pair in RING_ON_AMBER},
        ("ctrl", "input"): 2.74,  # the border of a field against its own inside; against the box it is 3.42
        ("tag-blunder", "card"): 2.25, ("tag-blunder", "petrol"): 1.61,
    },
}

# The eleven tags, in the order they are listed: their colour and that of their symbol.
INK, CREAM = "#14262B", "#FBF8F0"
TAGS = {
    "brilliant": ("#0F4C57", "#F0B04F"), "great": ("#3C707B", CREAM), "best": ("#5FA83B", INK),
    "excellent": ("#A3CF86", INK), "good": ("#DBE6CB", INK), "book": (INK, CREAM), "forced": ("#A8AFA8", INK),
    "inaccuracy": ("#F1C06E", INK), "mistake": ("#E07A26", INK), "miss": (CREAM, "#BF271C"), "blunder": ("#BF271C", CREAM),
}

themes = pytest.mark.parametrize("theme", ["light", "dark"])


def rgb(colour):
    """(r, g, b) of "#RRGGBB" or of "rgb(r, g, b)"."""
    if colour.startswith("#"):
        return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))
    assert colour.startswith("rgb("), colour  # a missing variable, or a transparent colour
    return tuple(int(part) for part in colour[4:-1].split(","))


def ratio(one, other):
    """WCAG's contrast ratio."""
    def light(colour):
        parts = [c / 255 for c in rgb(colour)]
        return sum(k * (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
                   for k, c in zip((0.2126, 0.7152, 0.0722), parts))
    high, low = sorted((light(one), light(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def open_in(page, base_url, fake, theme):
    page.add_init_script(f'localStorage.setItem("chessreview.theme", "{theme}");')
    open_list(page, base_url, fake)
    assert page.evaluate("document.documentElement.dataset.theme") == theme


def variables(page, names):
    """Each name's value where it is read: the page, a petrol box, an amber one, the bar, the drawer."""
    return page.evaluate("""names => {
        const box = (kind) => Object.assign(document.body.appendChild(document.createElement('div')),
                                            { className: `box ${kind}` });
        const places = { '': document.documentElement, 'petrol:': box('petrol'), 'amber:': box('amber'),
                         'bar:': document.querySelector('.bar'), 'drawer:': document.querySelector('.drawer') };
        return Object.fromEntries(names.map((name) => {
            const [variable, place = ''] = name.split(':').reverse();
            const style = getComputedStyle(places[place && `${place}:`]);
            return [name, style.getPropertyValue(`--${variable}`).trim()];
        }));
    }""", names)


@themes
def test_text_and_edges_stand_out(page, base_url, fake, theme):
    open_in(page, base_url, fake, theme)
    for sheet in ("board", "puzzle"):  # of the other page
        page.add_style_tag(url=f"{base_url}/css/{sheet}.css")
    colours = variables(page, sorted({name for pair in TEXT + EDGES for name in pair}))
    short = {}
    for pairs, least in ((TEXT, 4.5), (EDGES, 3)):
        for ink, ground in pairs:
            found = ratio(colours[ink], colours[ground])
            if found < least:
                short[ink, ground] = round(found, 2)
    assert short == ACCEPTED[theme]


@themes
def test_the_symbol_of_each_tag_stands_out_on_the_colour_of_the_design(page, base_url, fake, theme):
    open_in(page, base_url, fake, theme)
    assert page.evaluate("CLASSES.map((entry) => entry.cls)") == list(TAGS)
    drawn = page.evaluate("""classes => classes.map((cls) => {
        document.body.insertAdjacentHTML('beforeend', tagHtml(cls));
        const style = getComputedStyle(document.body.lastElementChild);
        return [style.backgroundColor, style.color, style.borderTopColor];
    })""", list(TAGS))
    for (cls, (colour, ink)), (background, symbol, _) in zip(TAGS.items(), drawn):
        assert (rgb(background), rgb(symbol)) == (rgb(colour), rgb(ink)), cls
        assert ratio(background, symbol) >= 4.5, cls
    assert drawn[0][2] == drawn[0][1]  # brilliant is of the petrol of the comment: it has an edge of its own


@themes
def test_the_ring_of_a_pending_move_stands_out(page, base_url, fake, theme):
    open_in(page, base_url, fake, theme)
    grounds = variables(page, [*GROUNDS, "petrol", "amber"])
    for box, on in (("", GROUNDS), ("box petrol", ["petrol"]), ("box amber", ["amber"])):
        line, colour = page.evaluate("""box => {
            const parent = Object.assign(document.body.appendChild(document.createElement('div')), { className: box });
            parent.innerHTML = tagHtml('pending');
            const style = getComputedStyle(parent.firstElementChild);
            return [style.borderTopStyle, style.borderTopColor];
        }""", box)
        assert line == "dashed"  # a full one would pass for a mistake
        for ground in on:
            assert ratio(colour, grounds[ground]) >= 3, (box, ground)


READ = """selectors => {
    const behind = (el) => getComputedStyle(el).backgroundColor === "rgba(0, 0, 0, 0)" ? behind(el.parentElement)
        : getComputedStyle(el).backgroundColor;
    return selectors.flatMap((selector) => [...document.querySelectorAll(selector)].filter((el) => el.offsetParent && el.textContent)
        .map((el) => [`${selector} ${el.textContent}`, getComputedStyle(el).color, behind(el)]));
}"""


@themes
@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
def test_the_review_is_readable_in_each_state(page, base_url, fake, theme):
    """4.5:1 for every text of the comment, of the evaluation bar, of the clocks and of the marked move."""
    page.add_init_script(f'localStorage.setItem("chessreview.theme", "{theme}");')
    page.emulate_media(reduced_motion="reduce")
    fake.answers["explore"] = explored()
    open_drawn(page, base_url, fake)
    places = ["#coach *", "#eval i", ".who-clock", ".who-material", ".who-elo", ".move-row[aria-current] *", "#strip .mono",
              ".moves-nav .button"]
    low = []

    def read(state):
        found = page.evaluate(READ, places)
        assert len(found) >= 8, state
        low.extend((state, text, round(ratio(ink, ground), 2)) for text, ink, ground in found if ratio(ink, ground) < 4.5)
    read("move")
    page.evaluate("startContinuation()")
    read("line")
    page.evaluate("goToPly(27)")
    play(page, "d8", "d6")
    assert tagged(page) == ("d6", "good")
    read("trying")
    fake.answers["explore"] = HOLD
    play(page, "a2", "a4")
    read("pending")
    reject(page, "explore", "error.engine", detail="boom")
    read("failed")
    page.evaluate("goToPly(0)")
    read("start")
    assert low == []
