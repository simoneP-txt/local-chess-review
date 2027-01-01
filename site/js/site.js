/* What the page does once it is there. start.js has run before, in the head. */

const byId = (id) => document.getElementById(id);
const all = (selector) => document.querySelectorAll(selector);
const versionFile = new URL("../version.json", document.currentScript.src);

/* ---------- the device: its button and its card come first, for the keyboard too ---------- */
for (const box of [byId("get"), byId("install")]) box.prepend(...box.querySelectorAll(`:scope > .${root.dataset.device}`));

/* ---------- the download on Android ---------- */
/* The page asks for the file from a frame. A tap on the link would go to the GitHub app, if there is one: it opens a small
   window of the browser, where Brave never finishes a download (brave/brave-browser#57530). */
if (root.dataset.device === "android") {
  for (const link of all("a[href$='.apk']")) link.addEventListener("click", (e) => {
    e.preventDefault();
    document.body.append(Object.assign(document.createElement("iframe"), { hidden: true, src: link.href }));
  });
}

/* ---------- the language ---------- */
for (const link of all("header nav a")) link.addEventListener("click", () => store("lang", link.hreflang));

const others = document.querySelector("header details");
addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || !others.open) return;
  others.open = false;
  others.firstElementChild.focus();
});
// pointerdown: iOS sends no click to the page from a touch on plain text
addEventListener("pointerdown", (e) => { if (!others.contains(e.target)) others.open = false; });
// without a relatedTarget Safari would close it before the click on a link
others.addEventListener("focusout", (e) => { if (e.relatedTarget && !others.contains(e.relatedTarget)) others.open = false; });
addEventListener("pagehide", () => { others.open = false; });  // "Back" would show it open

/* ---------- the theme ---------- */
const deviceDark = matchMedia("(prefers-color-scheme: dark)");
const isDark = () => (root.dataset.theme ? root.dataset.theme === "dark" : deviceDark.matches);

/* The pictures follow the device by themselves, a choice only from here. */
function paintPictures() {
  const { theme } = root.dataset;
  for (const source of all("source")) source.media = theme ? (theme === "dark" ? "all" : "not all") : deviceDark.media;
}
if (root.dataset.theme) paintPictures();

byId("theme").hidden = false;
byId("theme").addEventListener("click", () => {
  const next = isDark() ? "light" : "dark";
  const choice = (next === "dark") === deviceDark.matches ? "" : next;  // back to what the device says: nothing to remember
  if (choice) root.dataset.theme = choice;
  else delete root.dataset.theme;
  store("theme", choice);
  paintPictures();
});

/* ---------- the screens to try: five moves in a row, a picture for each ---------- */
const stage = byId("stage");
const moves = stage.dataset.moves.split("|");
let at = 0;
const pictureOf = (address, move) => address.replace(/\d\d(?=(-dark)?\.webp$)/, 50 + move);

function go(step) {
  at = (at + step + moves.length) % moves.length;
  for (const img of stage.querySelectorAll("img")) {
    const source = img.previousElementSibling;
    source.srcset = pictureOf(source.srcset, at);
    img.src = pictureOf(img.src, at);
    img.alt = img.alt.replace(/: .*/, `: ${moves[at]}`);
  }
  byId("said").textContent = moves[at];
}
for (const button of stage.querySelectorAll("button")) {
  button.hidden = false;
  button.addEventListener("click", () => go(button.className === "next" ? 1 : -1));
}
stage.querySelector(".try").hidden = false;

// the other pictures once the page is there, only of the screens and of the theme one sees
addEventListener("load", () => {
  for (const img of stage.querySelectorAll("img")) {
    if (!img.getClientRects().length) continue;
    const address = isDark() ? img.previousElementSibling.srcset : img.src;
    for (let move = 1; move < moves.length; move++) new Image().src = pictureOf(address, move);
  }
});

/* ---------- version.json: written when the site is published, may be missing ---------- */
async function readVersion() {
  const { version, ...files } = await (await fetch(versionFile)).json();
  const { windows, android } = files;
  const good = (file) => file?.size > 0 && file.downloads >= 0 && /^[0-9a-f]{64}$/.test(file.sha256);
  if (!/^\d+\.\d+\.\d+$/.test(version) || !good(windows) || !good(android)) return;
  for (const el of all("[data-size]")) el.textContent = `, ${(files[el.dataset.size].size / 1e6).toLocaleString(root.lang, { style: "unit", unit: "megabyte", maximumFractionDigits: 0 })}`;
  for (const el of all("[data-version]")) el.textContent = ` ${el.dataset.version}\u00a0${version}.`;
  for (const el of all("[data-hash]")) el.textContent = files[el.dataset.hash].sha256;
  byId("hashes").hidden = false;
  document.querySelector("#downloads b").textContent = (windows.downloads + android.downloads).toLocaleString(root.lang);
  byId("downloads").hidden = false;
}
readVersion().catch(() => {});  // without it only sizes, version, fingerprints and downloads are missing

/* ---------- a link to a closed part opens it ---------- */
const openPart = (hash) => { if (hash) document.querySelector(`details${hash}`)?.setAttribute("open", ""); };
if (/^#\w+$/.test(location.hash)) openPart(location.hash);
for (const link of all("a[href^='#']")) link.addEventListener("click", () => openPart(link.hash));

/* ---------- the sections appear when one gets there: hidden from here, so never without this script ---------- */
const appear = new IntersectionObserver((entries) => {
  for (const { isIntersecting, target } of entries) {
    if (!isIntersecting) continue;
    target.classList.add("in");
    appear.unobserve(target);
  }
}, { rootMargin: "0px 0px -8% 0px" });
for (const section of all(".reveal")) appear.observe(section);
root.classList.add("js");
