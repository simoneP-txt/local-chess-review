"""What a user would see broken in a page at its present size: cut, covered, out of the window, too small."""

# sizes of the drawings, a common phone with the text at 110%, a Full HD laptop at 150% and a window just wider than tall
SIZES = [(320, 402), (320, 545), (341, 708), (344, 810), (360, 616), (390, 800), (480, 456), (673, 780), (800, 1230),
         (853, 1019), (1000, 420), (1280, 672), (1280, 752), (1399, 1398), (1440, 900)]

SCRIPT = r"""async ({scrolls, touch}) => {
  // The board takes a new size from its own observer. On a busy PC that may come after two frames: this one comes after it.
  await new Promise((done) => new ResizeObserver((_, observer) => { observer.disconnect(); done(); }).observe(document.body));
  await document.fonts.ready;
  // A panel halfway through sliding in is not a defect; one that never ends is not waited for.
  await Promise.all(document.getAnimations().filter((a) => a.effect.getComputedTiming().endTime < Infinity)
    .map((a) => a.finished.catch(() => {})));

  const CONTROLS = 'button, a[href], input, select, textarea, summary, [role=button], [role=tab], [tabindex="0"]';
  const FIELDS = 'select, textarea, '
    + 'input:not([type=checkbox], [type=radio], [type=range], [type=color], [type=file], [type=image])';
  const BOARDS = 'cg-board, .board';  // what is inside them is the game, not controls
  const html = document.documentElement, doc = document.scrollingElement;
  const modal = [...document.querySelectorAll('dialog:modal')].pop();
  const root = modal || document.body;
  const problems = new Set();
  const style = (el) => getComputedStyle(el);
  const zoom = (el) => el.currentCSSZoom ?? 1;
  const scrolling = (overflow) => overflow === 'auto' || overflow === 'scroll';

  const name = (el) => {
    const label = (el.getAttribute('aria-label') || el.labels?.[0]?.textContent || el.textContent || el.placeholder
      || el.title || el.alt || '').trim().replace(/\s+/g, ' ').slice(0, 30);
    const where = el.id ? `#${el.id}` : el.classList.length ? `.${el.classList[0]}` : '';
    return `${el.getAttribute('role') || el.localName}${label ? ` '${label}'` : ''}${where ? ` (${where})` : ''}`;
  };

  const boxed = (el) => { while (el && style(el).display === 'contents') el = el.parentElement; return el; };
  const shown = (el) => {
    el = boxed(el);
    return !!el && !el.closest('.sr-only') && el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  };
  const sized = (el) => { const r = el.getBoundingClientRect(); return r.width > 1 && r.height > 1; };

  // The boxes that can clip or move an element, from itself outwards: its containing blocks, not only its parents.
  const holds = (el, position) => {
    const s = style(el);
    return s.transform !== 'none' || s.filter !== 'none' || /paint|layout|strict|content/.test(s.contain)
      || (position === 'absolute' && s.position !== 'static');
  };
  const above = (el) => {
    if (el.matches(':modal, :popover-open')) return null;  // the top layer
    const {position} = style(el);
    let parent = el.parentElement;
    if (position === 'absolute' || position === 'fixed') while (parent && !holds(parent, position)) parent = parent.parentElement;
    return parent;
  };
  const chain = (el) => { const boxes = []; for (; el; el = above(el)) boxes.push(el); return boxes; };
  const pin = (el) => chain(el).find((box) => ['fixed', 'sticky'].includes(style(box).position)) || null;

  // What of `rect` shows through `from` and the boxes around it, and the box that cuts it for good, if one does.
  // `text` is the element of a line of text: it may end in dots, and its box is a little taller than what is drawn.
  // `foot` is where its lowest letters end.
  const clip = (rect, from, text, foot = rect.bottom) => {
    let {left, top, right, bottom} = rect, cut = null;
    let line = text;
    while (line && /^(inline|contents)$/.test(style(line).display)) line = line.parentElement;
    for (const box of chain(from)) {
      // the overflow of html, and of body when html has none, is the window's: checked against the window
      if (box === html || (box === document.body && style(html).overflow === 'visible')) continue;
      const s = style(box);
      if (s.display === 'contents' || (s.display === 'inline' && !(box instanceof SVGSVGElement))) continue;
      if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
      const r = box.getBoundingClientRect(), z = zoom(box);
      const inner = {
        left: r.left + parseFloat(s.borderLeftWidth) * z, top: r.top + parseFloat(s.borderTopWidth) * z,
        right: r.right - parseFloat(s.borderRightWidth) * z, bottom: r.bottom - parseFloat(s.borderBottomWidth) * z,
      };
      // Dots are only drawn for the text of the box itself, not for that of a flex or grid item inside it.
      const dots = line === box && s.textOverflow !== 'clip' && !/flex|grid/.test(s.display);
      if (!dots && (r.width <= 1 || r.height <= 1)) return { seen: null, cut };  // folded away on purpose
      if (s.overflowX !== 'visible') {
        const squeezed = dots && r.width < 2 * parseFloat(s.fontSize) * z;  // not even a letter and the dots
        const over = left < inner.left - 1 || right > inner.right + 1;
        if (over && !scrolling(s.overflowX) && (!dots || squeezed)) cut = box;
        left = Math.max(left, inner.left);
        right = Math.min(right, inner.right);
      }
      if (s.overflowY !== 'visible') {
        const slack = text ? (rect.bottom - rect.top) / 5 : 1;
        if ((top < inner.top - slack || foot > inner.bottom + (text ? .5 : 1)) && !scrolling(s.overflowY)
          && s.webkitLineClamp === 'none') cut = box;
        top = Math.max(top, inner.top);
        bottom = Math.min(bottom, inner.bottom);
        foot = Math.min(foot, inner.bottom);
      }
      if (right - left <= 1 || bottom - top <= 1) return { seen: null, cut };
    }
    return { seen: {left, top, right, bottom}, cut };
  };

  const items = [];  // one per box drawn: a line of text, a control, a board
  const add = (el, kind, rect, from, text, foot) => {
    const {seen, cut} = clip(rect, from, text, foot);
    if (cut) problems.add(`${name(el)} is cut off by ${name(cut)}`);
    if (seen) items.push({ el, kind, full: rect, seen });
    return !!seen;
  };
  const small = (el, size) => {
    if (el.closest('[role=img]')) return;  // a symbol, not something to read
    const least = el.closest('coords, cg-board, [data-overlay]') ? 12 : 14;
    if (size < least - 0.05) problems.add(`text of ${name(el)} is ${Math.round(size * 10) / 10}px, ${least} wanted`);
  };
  const fontSize = (el) => {
    const matrix = el instanceof SVGElement && el.getScreenCTM();  // a viewBox scales the letters too
    return parseFloat(style(el).fontSize) * (matrix ? Math.hypot(matrix.a, matrix.b) : zoom(el));
  };

  const pen = document.createElement('canvas').getContext('2d');
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  for (let node; (node = walker.nextNode());) {
    const el = node.parentElement, words = node.data.trim();
    if (!words || el.closest('select') || !shown(el)) continue;
    const start = node.data.indexOf(words);
    range.setStart(node, start);
    range.setEnd(node, start + words.length);
    const size = fontSize(el);
    const height = parseFloat(style(el).lineHeight) * zoom(el);  // NaN when "normal"
    // The lowest letters the text could have, or its own when it is a number. Ten times larger: the sizes come rounded.
    const { font } = style(el);
    pen.font = font;
    const below = pen.measureText('').fontBoundingBoxDescent;
    pen.font = font.replace(/[\d.]+(?=px)/, (px) => px * 10);
    const tail = pen.measureText(/\p{Ll}/u.test(words) ? 'gjpqy' : words).actualBoundingBoxDescent / 10;
    let seen = false;
    for (let rect of range.getClientRects()) {
      if (rect.width <= 1 || rect.height <= 1) continue;
      const foot = rect.bottom - (below - tail) * zoom(el);
      const drawn = Math.max(height, size * 0.9);
      // With tight lines the boxes of the letters reach into the next line, though the letters do not.
      if (rect.height > drawn) rect = new DOMRect(rect.x, rect.y + (rect.height - drawn) / 2, rect.width, drawn);
      seen = add(el, 'text', rect, el, el, foot) || seen;
    }
    if (seen) small(el, size);
  }

  const controls = new Map();  // what is touched, and the box it covers
  for (const el of root.querySelectorAll(CONTROLS)) {
    if (el.parentElement.closest(BOARDS)) continue;
    let target = el;
    const label = el.labels?.[0];  // a label that wraps the field, or stands in for a hidden one, is what one touches
    if (label && (label.contains(el) || !shown(el) || !sized(el))) target = label;
    if (!shown(target) || !sized(target) || controls.has(target)) continue;
    // A field taller than the line of the label around it takes the touch too.
    const parts = target !== el && target.contains(el) && shown(el) && sized(el) ? [target, el] : [target];
    const rects = parts.flatMap((part) => [...part.getClientRects()]);
    let seen = false;
    for (const rect of rects) seen = add(target, 'control', rect, above(target)) || seen;
    if (!seen) continue;
    const left = Math.min(...rects.map((r) => r.left)), top = Math.min(...rects.map((r) => r.top));
    controls.set(target, new DOMRect(left, top,
      Math.max(...rects.map((r) => r.right)) - left, Math.max(...rects.map((r) => r.bottom)) - top));
    if (el.matches(FIELDS) && shown(el) && sized(el)) small(el, fontSize(el));
  }

  for (const el of root.querySelectorAll(BOARDS)) {
    if (!el.parentElement.closest(BOARDS) && shown(el) && sized(el)) add(el, 'board', el.getBoundingClientRect(), above(el));
  }

  // Text spilling out of its button. What is scrolled off or ends in dots is already out of `seen`.
  for (const {el, kind, seen} of items) {
    if (kind !== 'text' || el.closest('[data-overlay]')) continue;
    let control = el;
    while (control && !controls.has(control)) control = control.parentElement;
    if (!control || style(control).display === 'inline') continue;  // an inline box is its text
    const r = controls.get(control);
    if (Math.max(r.left - seen.left, seen.right - r.right, r.top - seen.top, seen.bottom - r.bottom) > 2) {
      problems.add(`text of ${name(control)} goes past its box`);
    }
  }

  // What spills sideways out of the box drawn around it, even onto nothing. The text of a button is checked above.
  const clear = (color) => /^rgba\(.*, 0\)$/.test(color);
  const drawn = (el) => {
    const s = style(el);
    return !/^(inline|contents)$/.test(s.display)
      && ((parseFloat(s.borderRightWidth) > 0 && !clear(s.borderRightColor)) || !clear(s.backgroundColor));
  };
  for (const {el, kind, seen} of items) {
    if (el.closest('[data-overlay]')) continue;
    const box = chain(kind === 'text' ? el : above(el)).find((b) => b !== html && b !== document.body && drawn(b));
    if (!box || (kind === 'text' && controls.has(box))) continue;
    const r = box.getBoundingClientRect();
    if (Math.max(r.left - seen.left, seen.right - r.right) > 2) problems.add(`${name(el)} leaves ${name(box)}`);
  }

  // Touch: each side of a control grows into the empty space, up to half way to the next control or to the edge.
  const edge = modal ? modal.getBoundingClientRect()
    : { left: 0, top: -scrollY, right: doc.clientWidth, bottom: scrolls ? doc.scrollHeight - scrollY : innerHeight };
  const layer = new Map([...controls.keys()].map((el) => [el, [el.closest('[data-overlay]'), pin(el)]]));
  for (const [el, r] of controls) {
    const inSentence = style(el).display === 'inline'
      && [...el.parentElement.childNodes].some((n) => n.nodeType === Node.TEXT_NODE && n.data.trim());
    if (inSentence) continue;
    const others = [...controls.keys()].filter((o) => !o.contains(el) && !el.contains(o)
      && layer.get(o).every((part, i) => part === layer.get(el)[i])).map((o) => controls.get(o));
    const reach = (start, end, from, to) => {
      let before = r[start] - edge[start], after = edge[end] - r[end];
      for (const o of others) {
        if (Math.min(r[to], o[to]) - Math.max(r[from], o[from]) <= 0.5) continue;
        if (o[start] + o[end] < r[start] + r[end]) before = Math.min(before, (r[start] - o[end]) / 2);
        else after = Math.min(after, (o[start] - r[end]) / 2);
      }
      return r[end] - r[start] + Math.max(before, 0) + Math.max(after, 0);
    };
    const short = reach('left', 'right', 'top', 'bottom') < touch - 0.5 || reach('top', 'bottom', 'left', 'right') < touch - 0.5;
    // WCAG 2.5.8: whatever is around it, 24px are drawn, since the space does not take the touch.
    const wanted = short ? touch : Math.min(r.width, r.height) < 23.5 && 24;
    if (wanted) problems.add(`${name(el)} is ${Math.round(r.width)}x${Math.round(r.height)}, ${wanted} wanted`);
  }

  // The choice a select shows has no box of its own: it is measured.
  for (const el of root.querySelectorAll('select:not([multiple])')) {
    if (!shown(el) || !sized(el) || !el.selectedOptions[0]) continue;
    const s = style(el), {text} = el.selectedOptions[0];
    pen.font = s.font;
    if (pen.measureText(text).width > el.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) + 1) {
      problems.add(`'${text}' is cut in ${name(el)}`);
    }
  }

  // A fixed or sticky bar may cover what can still be scrolled out from under it.
  const scrollsClear = (bar, item) => {
    const pinned = pin(bar.el);
    if (!pinned || pin(item.el) === pinned) return false;
    const scrollers = chain(item.el.parentElement).filter((box) => box !== html && box !== document.body
      && scrolling(style(box).overflowY) && box.scrollHeight > box.clientHeight + 1);
    if (scrolls && !modal) scrollers.push(doc);
    return scrollers.some((box) => {
      // a bar inside a scroller stays put only if it sticks within it
      if (box !== doc && box.contains(bar.el) && !(box !== pinned && box.contains(pinned))) return false;
      const view = box === doc ? { top: 0, bottom: innerHeight } : box.getBoundingClientRect();
      const a = bar.seen, b = item.full;
      // how far down the item can be moved: from `low` (negative: up) to `high`
      const low = Math.max(box.scrollTop - (box.scrollHeight - box.clientHeight), view.top - b.top);
      const high = Math.min(box.scrollTop, view.bottom - b.bottom);
      return low <= Math.min(high, a.top - b.bottom + 2) || Math.max(low, a.bottom - b.top - 2) <= high;
    });
  };

  for (let i = 0; i < items.length; i++) {
    const a = items[i];
    for (let j = i + 1; j < items.length; j++) {
      const b = items[j];
      if (Math.min(a.seen.right, b.seen.right) - Math.max(a.seen.left, b.seen.left) <= 2
        || Math.min(a.seen.bottom, b.seen.bottom) - Math.max(a.seen.top, b.seen.top) <= 2) continue;
      if (a.el.contains(b.el) || b.el.contains(a.el)) continue;
      if (a.el.closest('[data-overlay]') || b.el.closest('[data-overlay]')) continue;
      if ((a.kind === 'board' && b.el.closest('coords')) || (b.kind === 'board' && a.el.closest('coords'))) continue;
      if (!scrollsClear(a, b) && !scrollsClear(b, a)) problems.add(`${name(a.el)} overlaps ${name(b.el)}`);
    }
  }

  // Out of the window. What a scrolling box holds may be outside, as long as the box itself is inside.
  const past = [];  // only the outermost element that goes out is named
  for (const el of [...(modal ? [modal] : []), ...root.querySelectorAll('*')]) {
    if (el.ownerSVGElement || past.some((box) => box.contains(el)) || !shown(el) || !sized(el)) continue;
    const {seen} = clip(el.getBoundingClientRect(), above(el));
    if (!seen) continue;
    const pinned = pin(el);
    const held = modal || !scrolls || (pinned && style(pinned).position === 'fixed');  // cannot be scrolled to
    const sides = {
      left: -seen.left - (modal ? 0 : scrollX), right: seen.right - doc.clientWidth,
      top: -seen.top - (held ? 0 : scrollY), bottom: held ? seen.bottom - innerHeight : 0,
    };
    const [side, by] = Object.entries(sides).sort((x, y) => y[1] - x[1])[0];
    if (by > 1) {
      problems.add(`${name(el)} goes ${Math.round(by)}px past the ${side} of the window`);
      past.push(el);
    }
  }

  const overflow = style(style(html).overflow === 'visible' ? document.body : html);
  if (!modal) {
    const wider = doc.scrollWidth - doc.clientWidth, taller = doc.scrollHeight - doc.clientHeight;
    if (wider > 1 && !/hidden|clip/.test(overflow.overflowX)) problems.add(`the page is ${wider}px wider than the window`);
    if (!scrolls && taller > 1 && !/hidden|clip/.test(overflow.overflowY)) {
      problems.add(`the page is ${taller}px taller than the window and should not scroll`);
    }
  }
  return [...problems];
}"""


def check(page, scrolls=False, touch=48):
    """The problems of the page as it is now, one sentence each; [] when there is none.

    `scrolls`: the page may scroll down. `touch`: the smallest target, 36 in the low and in the narrow windows.
    """
    width, height = page.viewport_size["width"], page.viewport_size["height"]
    if height < 700 or height < width < 900:
        touch = min(touch, 36)
    options = {"scrolls": scrolls, "touch": touch}
    problems = page.evaluate(SCRIPT, options)
    if scrolls:  # again at the end, where a fixed bar would hide what cannot be scrolled out from under it
        scroller = page.evaluate_handle("""() => {
            const main = document.querySelector('body:has(.window-button) > main');  // on Windows
            return main ?? document.scrollingElement;
        }""")
        top = scroller.evaluate("(el) => el.scrollTop")
        scroller.evaluate("(el) => el.scrollTo({top: el.scrollHeight, behavior: 'instant'})")
        problems = list(dict.fromkeys(problems + page.evaluate(SCRIPT, options)))
        scroller.evaluate("(el, top) => el.scrollTo({top, behavior: 'instant'})", top)
    return problems
