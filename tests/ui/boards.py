"""What a test does and sees on a board of js/board.js: squares have no element of their own, only a place."""
from collections import Counter

BOARD = "#puzzle-board"


def turned(page, board=BOARD):
    return "orientation-black" in page.locator(board).get_attribute("class")


def center(page, square, board=BOARD):
    """Where the middle of a square is, worked out from the board and its side alone."""
    box = page.locator(f"{board} cg-board").bounding_box()
    col, row = ord(square[0]) - 97, 8 - int(square[1])
    if turned(page, board):
        col, row = 7 - col, 7 - row
    return box["x"] + (col + .5) * box["width"] / 8, box["y"] + (row + .5) * box["width"] / 8


def settle(page):
    """Two frames, as Chessground draws in the next one, and the end of the slide of a piece."""
    page.evaluate("""async () => {
      const frame = () => new Promise(requestAnimationFrame);
      await frame();
      do await frame(); while (document.querySelector("piece.anim"));
    }""")


def watch_effects(page, board=BOARD):
    """From here on `effects` tells what flies over the board."""
    page.evaluate("""board => {
      window.flown = [];
      new MutationObserver((list) => {
        for (const { addedNodes } of list) for (const el of addedNodes) if (el.matches?.(".board-effects i")) flown.push(el.className);
      }).observe(document.querySelector(board), { childList: true, subtree: true });
    }""", board)


def effects(page):
    """{class: how many} since the last call."""
    return dict(Counter(page.evaluate("flown.splice(0)")))


def king(page, color, board=BOARD):
    """How a king is: "up", or "lying" where it stood, "falling" while it gets there."""
    return page.evaluate("""([board, color]) => {
      const el = document.querySelector(`${board} piece.king.${color}`);
      if (el.getAnimations().some((animation) => animation.animationName === "king-falls")) return "falling";
      return getComputedStyle(el).rotate === "none" ? "up" : "lying";
    }""", [board, color])


def tap(page, square, board=BOARD):
    page.mouse.click(*center(page, square, board))


def drag(page, start, end, board=BOARD):
    page.mouse.move(*center(page, start, board))
    page.mouse.down()
    page.mouse.move(*center(page, end, board), steps=5)
    page.evaluate("() => new Promise(requestAnimationFrame)")  # Chessground starts a drag at the next frame
    page.mouse.up()


def drawn(page, tag, board=BOARD):
    """[class, square] of the `piece` or `square` elements, by where they are."""
    return page.evaluate("""([board, tag, turned]) => {
      const box = document.querySelector(`${board} cg-board`).getBoundingClientRect(), side = box.width / 8;
      return [...document.querySelectorAll(`${board} cg-board ${tag}`)].map((el) => {
        const r = el.getBoundingClientRect(), x = (r.x - box.x) / side, y = (r.y - box.y) / side;
        const off = getComputedStyle(el).rotate === "none" ? .02 : .15;  // a mated king lies a little lower
        if (Math.abs(x - Math.round(x)) > .02 || Math.abs(y - Math.round(y)) > off) return [el.className, `${x} ${y}`];
        const col = turned ? 7 - Math.round(x) : Math.round(x), row = turned ? 7 - Math.round(y) : Math.round(y);
        return [el.className, "abcdefgh"[col] + (8 - row)];
      });
    }""", [board, tag, turned(page, board)])


def squares(page, name, board=BOARD):
    """The squares drawn with a class."""
    return {square for classes, square in drawn(page, "square", board) if name in classes.split()}


def pieces(page, board=BOARD):
    """{square: "white knight", ...} as drawn."""
    found = drawn(page, "piece", board)
    assert len({square for _, square in found}) == len(found), f"two pieces on a square: {found}"
    return {square: name for name, square in found}


def click_last_move(page, plot):
    """At the right edge of a chart. The chart is drawn again when it shows, and a locator would lose it."""
    x, y = page.evaluate("""plot => {
        const el = document.querySelector(plot);
        el.scrollIntoView({ block: "center" });
        const { right, top, height } = el.getBoundingClientRect();
        return [right - 6 + el.clientLeft, top + height / 2];
    }""", plot)
    page.mouse.click(x, y)
