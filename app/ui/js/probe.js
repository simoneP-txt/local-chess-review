/* Temporary: the checks of section 12 of the app spec, shown by ?probe or by five taps on the
   brand. Task 11 removes this file, its two <script> tags and src-tauri/src/probe.rs. */
(() => {
  const violations = () => JSON.parse(sessionStorage.getItem("probe_violations") || "[]");
  const rows = {};
  let table = null;

  function render() {
    if (!table) return;
    rows.violations = violations().join("\n") || "none";
    table.replaceChildren(...Object.entries(rows).map(([name, text]) => {
      const row = document.createElement("tr");
      for (const value of [name, text]) row.insertCell().textContent = value;
      return row;
    }));
  }

  // First script of the page, so it hears the violations of everything after it.
  document.addEventListener("securitypolicyviolation", (e) => {
    const seen = [...violations(), `${location.pathname}: ${e.violatedDirective} ${e.blockedURI}`];
    sessionStorage.setItem("probe_violations", JSON.stringify(seen));
    render();
  });

  /* What this page finds in a storage, which then keeps this page and this launch for the next one. */
  function checkStorage(storage, process) {
    const found = JSON.parse(storage.getItem("probe") || "null");
    storage.setItem("probe", JSON.stringify({ page: location.pathname, process }));
    if (!found) return "empty";
    return `kept from ${found.page}${found.process === process ? "" : ", of an earlier launch"}`;
  }

  async function open() {
    if (table) return;
    document.querySelector("nav").insertAdjacentHTML("afterend", `
      <section id="probe" class="container py-2 small">
        <table class="table table-dark table-sm" style="white-space: pre-wrap; word-break: break-word"></table>
        <button class="btn btn-outline-light">Other page</button>
      </section>`);
    table = document.querySelector("#probe table");
    rows["inline styles"] = getComputedStyle(table).whiteSpace === "pre-wrap" ? "ok" : "FAILED: ignored";
    rows.core = "asking";
    render();

    const other = document.getElementById("loading") ? "index.html" : "review.html";
    document.querySelector("#probe button").addEventListener("click", () => {
      sessionStorage.setItem("review_username", "probe");  // or the review page goes back to the list
      sessionStorage.setItem("review_game_id", "0");
      location.href = `${other}?probe`;
    });

    let backs = 0;
    rows["back button"] = "not received";
    window.__TAURI__.app.onBackButtonPress(() => { rows["back button"] = `received ${++backs}`; render(); })
      .catch((err) => { rows["back button"] = `no listener: ${err}`; render(); });

    try {
      const { process, ...checks } = await window.__TAURI__.core.invoke("probe");
      delete rows.core;
      Object.assign(rows, checks);
      rows.sessionStorage = checkStorage(sessionStorage, process);
      rows.localStorage = checkStorage(localStorage, process);
    } catch (err) {
      rows.core = `FAILED: ${err}`;
    }
    render();
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (new URLSearchParams(location.search).has("probe")) open();
    let taps = 0;
    document.querySelector("span.navbar-brand")?.addEventListener("click", () => { if (++taps === 5) open(); });
  });
})();
