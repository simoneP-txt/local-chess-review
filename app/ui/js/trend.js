/* The chart of a game, White's chance to win after each move, and the key moments it marks. */

const KEY_CLASSES = ["brilliant", "great", "mistake", "miss", "blunder"];

/* At most eight moves in game order: the brilliant ones first, then those with the widest jump on the chart. */
function keyMoments({ moves, wp_series: series }) {
  // in tenths, as the core rounds them: the noise of the floats would break a tie
  const jump = (i) => Math.round(10 * Math.abs(series[i].wp_white - (i ? series[i - 1].wp_white : 50)));
  const kept = moves.map((move, i) => ({ i, cls: move.classification }))
    .filter(({ cls }) => KEY_CLASSES.includes(cls))
    .sort((a, b) => (b.cls === "brilliant") - (a.cls === "brilliant") || jump(b.i) - jump(a.i))
    .slice(0, 8).map(({ i }) => i);
  return moves.filter((_, i) => kept.includes(i));
}

/* "14… ♛d6" */
function moveHtml({ move_number: number, color, san }) {
  return `${number}${color === "white" ? "." : "…"} ${sanHtml(san)}`;
}

const trends = new WeakMap();  // element -> what its chart shows

/* Draws the chart in `el`, as large as `el` is. cursor: the index of the current move, -1 for the start, or null.
   onPick(index): the move nearest to a click. */
function drawTrend(el, options) {
  const isNew = !trends.has(el);
  trends.set(el, options);
  el.classList.add("trend");
  paintTrend(el);
  if (!isNew) return;
  new ResizeObserver(() => paintTrend(el)).observe(el);
  el.addEventListener("click", (event) => {
    const index = trendIndex(el, event);
    if (index >= 0) trends.get(el).onPick(index);
  });
  el.addEventListener("pointermove", (event) => { if (event.pointerType !== "touch") showTrendTip(el, event); });
  el.addEventListener("pointerleave", () => { el.querySelector(".trend-tip").hidden = true; });
}

/* The move nearest to the pointer; -1 in a game with no moves. */
function trendIndex(el, event) {
  const mark = event.target.closest("[data-index]");  // a symbol may stand away from its move
  if (mark) return Number(mark.dataset.index);
  const plot = el.querySelector(".trend-plot"), last = trends.get(el).analysis.moves.length - 1;
  const x = (event.clientX - plot.getBoundingClientRect().left - plot.clientLeft) / plot.clientWidth;
  return Math.min(last, Math.max(0, Math.round(x * (last + 1)) - 1));
}

/* Point k is the position after k moves: 0 is the start, at 50%. */
function trendPoint({ moves, wp_series: series }, k, width, height) {
  return [k / (moves.length || 1) * width, (1 - (k ? series[k - 1].wp_white : 50) / 100) * height];
}

function paintTrend(el) {
  const { analysis, cursor } = trends.get(el), { moves } = analysis;
  el.innerHTML = `<div class="trend-plot"><svg role="img" aria-label="${t("trend.name")}"></svg>
    <div class="trend-marks" aria-hidden="true"></div><div class="trend-tip" data-overlay aria-hidden="true" hidden></div></div>
    <div class="trend-numbers mono" aria-hidden="true"></div>`;
  const plot = el.querySelector(".trend-plot"), width = plot.clientWidth, height = plot.clientHeight;
  if (!width || !height) return;  // hidden: the observer paints it when it shows
  const scale = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16;

  const point = (k) => trendPoint(analysis, k, width, height);
  const text = ([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`;
  const points = [0, ...moves.keys()].map((_, k) => point(k));
  const marks = placeMarks(keyMoments(analysis).map((move) => {
    const index = moves.indexOf(move);
    return { index, cls: move.classification, at: point(index + 1) };
  }), width, height, 28 * scale);
  const path = (name, d) => `<path class="trend-${name}" d="${d}"/>`;
  const half = `M0 ${height / 2}H${width}`;
  let lines = path("under dashed", half) + path("half", half);
  if (cursor !== null) {
    const line = `M${Math.min(width - 2.5, Math.max(2.5, point(cursor + 1)[0]))} 0V${height}`;
    lines += path("under", line) + path("cursor", line);
  }
  plot.querySelector("svg").innerHTML = path("area", `M0,${height}L${points.map(text).join("L")}H${width}V${height}Z`)
    + lines + path("stems", marks.map(({ at, to }) => `M${text(at)}L${text(to)}`).join(""));
  plot.querySelector(".trend-marks").innerHTML = marks.map(({ index, cls, to: [x, y] }) =>
    `<span data-index="${index}" style="left:${x}px;top:${y}px">${tagHtml(cls, 28)}</span>`).join("");
  el.querySelector(".trend-numbers").innerHTML = numberSpots(moves, width, scale).map(({ number, x }) =>
    `<span style="left:${x}px">${number}</span>`).join("");
}

/* A free place for the symbol of each moment, near its point: a mark is {index, cls, at, to}, `to` the centre of the symbol. */
function placeMarks(moments, width, height, size) {
  const step = 4, edge = size / 2 + 2, apart = size + 4, off = size / 2 + 10;
  /* The places along a side, every 4 px, from the nearest to `value`. */
  const near = (value, length) => {
    const spots = [];
    for (let spot = Math.min(length - edge, Math.max(edge, value)) % step; spot <= length - edge; spot += step) {
      if (spot >= edge) spots.push(spot);
    }
    return spots.sort((a, b) => Math.abs(a - value) - Math.abs(b - value));
  };
  const placed = [];
  for (const { index, cls, at } of moments) {
    const [px, py] = at, side = py < height / 2 ? 1 : -1;  // towards the middle, where there is room
    const rows = near(py, height);
    let best = null, least = Infinity;
    for (const x of near(px, width)) {
      if (2 * Math.abs(x - px) >= least) break;
      for (const y of rows) {
        if (Math.hypot(x - px, y - py) < off) continue;
        let cost = 2 * Math.abs(x - px) + Math.abs(y - py) + (side * (y - py) < 0 ? 20 : 0);
        if (cost >= least || placed.some(({ to }) => Math.abs(to[0] - x) < apart && Math.abs(to[1] - y) < apart)) continue;
        // no symbol on the point of another moment or on its stem, unless there is no other place
        for (const other of moments) if (other.at !== at && Math.hypot(other.at[0] - x, other.at[1] - y) < size / 2) cost += 60;
        for (const { at: from, to } of placed) {
          if (distanceToSegment(to, at, [x, y]) < size / 2 || distanceToSegment([x, y], from, to) < size / 2) cost += 200;
        }
        if (cost < least) [best, least] = [[x, y], cost];
      }
    }
    // shortcut: a symbol with no free place is left out, add a smaller mark if a chart ever gets under 300 x 100 px
    if (best) placed.push({ index, cls, at, to: best });
  }
  return placed;
}

function distanceToSegment([x, y], [ax, ay], [bx, by]) {
  const dx = bx - ax, dy = by - ay;
  const along = Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)));
  return Math.hypot(ax + along * dx - x, ay + along * dy - y);
}

/* The move numbers under the chart: the first, the last, and the multiples of the smallest step that leaves them apart;
   the step is 1 only in a short game. */
function numberSpots(moves, width, scale) {
  if (!moves.length) return [];
  const spots = new Map();  // number -> where it goes; a number stands under the first move that has it
  moves.forEach(({ move_number: number }, i) => {
    const room = String(number).length * 8.5 * scale;
    if (!spots.has(number)) {
      spots.set(number, { number, room, x: Math.min(width - room / 2, Math.max(room / 2, (i + 1) / moves.length * width)) });
    }
  });
  const all = [...spots.values()], first = all[0], last = all.at(-1);
  const clear = (a, b) => b.x - a.x >= (a.room + b.room) / 2 + 14 * scale;
  if (first === last) return [first];
  for (const step of all.length <= 12 ? [1, 2, 5, 10] : [5, 10, 20, 50, 100]) {
    const middle = all.slice(1, -1).filter((spot) => spot.number % step === 0);
    if (middle.every((spot, i) => !i || clear(middle[i - 1], spot))) {
      return [first, ...middle.filter((spot) => clear(first, spot) && clear(spot, last)), last];
    }
  }
  return [first, last];
}

function showTrendTip(el, event) {
  const { analysis } = trends.get(el), index = trendIndex(el, event);
  if (index < 0) return;
  const plot = el.querySelector(".trend-plot"), tip = el.querySelector(".trend-tip"), move = analysis.moves[index];
  tip.innerHTML = `${moveHtml(move)}, ${tagLabel(move.classification)}, ${formatNumber(analysis.wp_series[index].wp_white, 0)}%`;
  tip.hidden = false;
  const [x, y] = trendPoint(analysis, index + 1, plot.clientWidth, plot.clientHeight);
  const above = y - tip.offsetHeight - 12;
  tip.style.left = `${Math.max(4, Math.min(plot.clientWidth - tip.offsetWidth - 4, x - tip.offsetWidth / 2))}px`;
  tip.style.top = `${above >= 4 ? above : y + 12}px`;
}
