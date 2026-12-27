"""The review move by move at the sizes of the drawings, in the two themes: nothing cut, covered, out of the window or small."""
import pytest

from tests.ui.conftest import HOLD
from tests.ui.layout import SIZES, check
from tests.ui.test_moves import MISTAKE, open_drawn, play
from tests.ui.test_review_page import explored, held

# The comment has one height on a phone. In the lowest windows beside the board it scrolls, and there it is let off.
OUT_OF_THE_COMMENT = """() => {
    const box = byId("coach").getBoundingClientRect();
    if (getComputedStyle(byId("coach")).overflowY === "auto") return [];
    return ["coach-title", "coach-note", "btn-why"].filter((id) => {
        const inner = byId(id).getBoundingClientRect();
        return inner.width > 1 && (inner.top < box.top || inner.bottom > box.bottom || inner.right > box.right);
    }).map((id) => `${id} leaves the comment`);
}"""
PANELS = {"why": ["#btn-why"], "all": ["#btn-all", "#btn-list"]}


def trying(page, fake):
    """Two tried moves: the first has its class, the second waits for it."""
    page.evaluate(f"goToPly({MISTAKE - 1})")
    fake.answers["explore"] = explored("best")
    play(page, "d8", "d6")
    page.wait_for_function("() => now.tried[0].answer")
    fake.answers["explore"] = HOLD
    play(page, "f3", "h4")
    held(page, "explore")


def many(page, fake):
    """Sixteen tried moves of pieces: each has the name of its piece for the screen reader, out of sight."""
    fake.answers["explore"] = explored("best")
    page.evaluate("""() => {
        goToPly(0);
        for (let i = 0; i < 4; i++) for (const uci of ["g1f3", "g8f6", "f3g1", "f6g8"]) playOnBoard(uci);
    }""")
    page.wait_for_function("() => now.tried.length === 16 && now.tried.every((move) => move.answer)")


STATES = {
    "mistake": lambda page, fake: None,
    "long names": lambda page, fake: None,
    "start": lambda page, fake: page.evaluate("goToPly(0)"),
    "long comment": lambda page, fake: page.evaluate("""() => {
        Object.assign(analysis.moves[27], { san: "Qfxe7+", move_number: 114, classification: "miss", best_move_san: "Qfxe8=Q+" });
        renderMovesList(); renderMoves();
    }"""),
    "best": lambda page, fake: page.evaluate(f"goToPly({MISTAKE + 1})"),
    "trying": trying,
    "many tried": many,
    "continuation": lambda page, fake: page.evaluate("startContinuation(); clearTimeout(lineTimer); now.step = 2; renderMoves()"),
    "retry": lambda page, fake: page.evaluate("startRetry()"),
    "why": lambda page, fake: page.evaluate("byId('engine-line').open = true"),
    "all": lambda page, fake: None,
}


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("state", STATES)
def test_the_review_fits_every_window(page, base_url, fake, state, theme):
    page.add_init_script(f"localStorage.setItem('chessreview.theme', '{theme}')")
    page.set_viewport_size({"width": 1440, "height": 900})
    open_drawn(page, base_url, fake, **({"white": "a" * 30, "black": "W" * 30} if state == "long names" else {}))
    STATES[state](page, fake)
    problems = {}
    # the narrowest windows with the list, then the lowest with the commands, beside the board
    for width, height in [*SIZES, (740, 540), (900, 720), (940, 660), (1000, 700)]:
        page.set_viewport_size({"width": width, "height": height})
        page.evaluate("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")
        for opener in PANELS.get(state, []):
            if page.is_visible(opener):
                page.click(opener)
                break
        problems[width, height] = check(page, touch=40 if width == 1000 else 48) + page.evaluate(OUT_OF_THE_COMMENT)
        page.keyboard.press("Escape")  # the panel, if one opened
    assert not any(problems.values()), "\n".join(f"{size}: {found}" for size, found in problems.items() if found)
