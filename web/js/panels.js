/* The panels that only the web-app has, with their texts. They use the scripts of the pages: i18n.js and shell.js. */

const TEXTS = {
  it: {
    "web.other_page_title": "È già aperta",
    "web.other_page": "Chess Review è aperta in un'altra scheda, e funziona in una alla volta. Chiudi l'altra e riprova.",
    "web.storage_title": "Non posso salvare i dati",
    "web.storage": "Il browser non lo permette: succede nella navigazione privata. Apri Chess Review in una finestra normale.",
    "web.files_title": "Manca un pezzo",
    "web.files": "Chess Review non si è scaricata tutta. Controlla la connessione e riprova.",
    "web.retry": "Riprova",
    "install.phone_title": "Aggiungila alla schermata Home",
    "install.phone_1": "Tocca Condividi: in Safari può essere nel menu ⋯.",
    "install.phone_2": "Scegli “Aggiungi alla schermata Home”.",
    "install.mac_title": "Aggiungila al Dock",
    "install.mac_1": "Apri il menu File di Safari.",
    "install.mac_2": "Scegli “Aggiungi al Dock”.",
    "install.why": "Così si apre come un'app e i dati restano. Qui nel browser possono sparire, se non la apri per 7 giorni.",
    "install.now": "Fallo adesso: quello che fai qui non passa all'icona.",
    "install.stay": "Continua qui",
  },
  en: {
    "web.other_page_title": "It is already open",
    "web.other_page": "Chess Review is open in another tab, and it works in one at a time. Close the other one and try again.",
    "web.storage_title": "Nothing can be saved",
    "web.storage": "The browser does not allow it, as in a private window. Open Chess Review in a normal one.",
    "web.files_title": "Something is missing",
    "web.files": "Chess Review did not download completely. Check your connection and try again.",
    "web.retry": "Try again",
    "install.phone_title": "Add it to your Home Screen",
    "install.phone_1": "Tap Share: in Safari it may be in the ⋯ menu.",
    "install.phone_2": "Choose “Add to Home Screen”.",
    "install.mac_title": "Add it to your Dock",
    "install.mac_1": "Open the File menu of Safari.",
    "install.mac_2": "Choose “Add to Dock”.",
    "install.why": "It opens like an app and your data stay. Here in the browser they may go, if you do not open it for 7 days.",
    "install.now": "Do it now: what you do here does not move to the icon.",
    "install.stay": "Stay here",
  },
};

/* The scripts of the pages run between this one and the event. */
const ready = new Promise((done) => {
  addEventListener("DOMContentLoaded", () => {
    for (const lang of ["it", "en"]) Object.assign(TRANSLATIONS[lang], TEXTS[lang]);
    done();
  });
});

function addDialog(html, label) {
  document.body.insertAdjacentHTML("beforeend",
    `<dialog class="sheet narrow web-panel" data-i18n-label="${label}" tabindex="-1" autofocus>${html}</dialog>`);
  applyI18nToDom();
  return document.body.lastElementChild;
}

const open = (dialog) => openPanel(dialog, byId(fullBar.matches ? "btn-engine" : "btn-menu"));

/** Nothing works without the core: the page only offers to load again. `key` is the error. */
export async function stopPage(key) {
  await ready;
  const dialog = addDialog(`<h2 class="heading" data-i18n="${key}_title"></h2><p data-i18n="${key}"></p>
    <button type="button" class="button petrol" data-i18n="web.retry"></button>`, `${key}_title`);
  dialog.id = "stop-dialog";
  dialog.addEventListener("close", () => dialog.showModal());  // Escape does not take it away
  dialog.querySelector("button").addEventListener("click", () => location.reload());
  open(dialog);
}

/** Once, and never inside the icon: how to have one, on a "phone" or a "mac". Ends when the panel closes. */
export async function askToInstall(device) {
  if (!device || readStored("chessreview.install-asked")) return;
  writeStored("chessreview.install-asked", "yes");
  await ready;
  const dialog = addDialog(`${sheetHead(heading(`install.${device}_title`))}
    <p data-i18n="install.why"></p>
    <ol><li data-i18n="install.${device}_1"></li><li data-i18n="install.${device}_2"></li></ol>
    <p data-i18n="install.now"></p>
    <form method="dialog"><button class="button petrol" data-i18n="install.stay"></button></form>`, `install.${device}_title`);
  dialog.id = "install-dialog";
  open(dialog);
  await new Promise((closed) => dialog.addEventListener("close", closed));
}
