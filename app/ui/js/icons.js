/* The icons and the tags of the moves. An icon is hidden from the screen reader: its button has the name. */

const ICONS = {
  menu: "M4 7h16M4 12h16M4 17h16", back: "M15 6l-6 6 6 6", next: "M9 6l6 6-6 6", down: "M6 9l6 6 6-6",
  gear: "M12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6zM12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1",
  moon: "M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z",
  min: "M5 12h14", max: "M5 5h14v14H5z", restore: "M4 8h12v12H4zM8 8V4h12v12h-4", close: "M6 6l12 12M18 6L6 18",
  search: "M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 1 0 0-13zM15.5 15.5L20 20", more: "M5 12h.01M12 12h.01M19 12h.01",
  first: "M6 5v14M18 6l-8 6 8 6z", last: "M18 5v14M6 6l8 6-8 6z", flip: "M7 4v14M4 15l3 3 3-3M17 20V6M14 9l3-3 3 3",
  arrow: "M5 19L19 5M10 5h9v9", list: "M4 6h16M4 12h16M4 18h16", board: "M4 4h16v16H4zM12 4v16M4 12h16",
  puzzle: "M9 5a2 2 0 1 1 4 0h5v5a2 2 0 1 1 0 4v5H4V5z",
  lang: "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  info: "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM12 11v5M12 8h.01",
  bulb: "M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.8.8 1 1.5 1 2.5h6c0-1 .2-1.7 1-2.5A6 6 0 0 0 12 3z",
  play: "M8 5l11 7-11 7z", erase: "M8 20h12M5 14l9-9 6 6-8 8H9z", save: "M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6",
  check: "M5 12.5l4.5 4.5 9.5-10", copy: "M9 9h11v11H9zM5 15H4V4h11v1",
};

function icon(name, size = 20) {
  const side = `${size / 16}rem`;
  return `<svg class="icon icon-${name}" width="${side}" height="${side}" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[name]}"/></svg>`;
}

/* The classes of a move in the order they are listed. The symbol is `text` or, where a letter does not do, `path`. */
const CLASSES = [
  { cls: "brilliant", text: "!!" },
  { cls: "great", text: "!" },
  { cls: "best", path: "M8 1.8l1.9 3.9 4.2.6-3.05 3 .72 4.2L8 11.5l-3.77 2 .72-4.2-3.05-3 4.2-.6z" },
  { cls: "excellent", path: "M3.5 8.4l3 3 6-6.8" },
  { cls: "good", path: "M8 4.2a3.8 3.8 0 1 1 0 7.6a3.8 3.8 0 1 1 0-7.6z" },
  { cls: "book", path: "M8 4.6C6.4 3.5 4.4 3.3 2.4 3.9v8.3c2-.6 4-.4 5.6.7 1.6-1.1 3.6-1.3 5.6-.7V3.9c-2-.6-4-.4-5.6.7zM8 4.6v8.3" },
  { cls: "forced", path: "M4.5 4.5h7v7h-7z" },
  { cls: "inaccuracy", text: "?!" },
  { cls: "mistake", text: "?" },
  { cls: "miss", path: "M4.6 4.6l6.8 6.8M11.4 4.6l-6.8 6.8" },
  { cls: "blunder", text: "??" },
].map((entry) => ({ ...entry, color: `var(--tag-${entry.cls})` }));

function tagLabel(cls) { return t(`tag.${cls}`); }

/* The round tag of a class, or of "pending": a tried move still being searched. */
function tagHtml(cls, size = 28) {
  const { text, path, color } = CLASSES.find((entry) => entry.cls === cls) ?? { text: "?", color: "transparent" };
  const symbol = text ?? `<svg viewBox="0 0 16 16"><path d="${path}"/></svg>`;
  return `<span class="tag" role="img" data-cls="${cls}" aria-label="${tagLabel(cls)}" title="${tagLabel(cls)}"
    style="--size:${size / 16}rem;background:${color}">${symbol}</span>`;
}
