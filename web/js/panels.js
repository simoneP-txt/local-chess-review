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
  es: {
    "web.other_page_title": "Ya está abierta",
    "web.other_page": "Chess Review está abierta en otra pestaña y solo funciona en una a la vez. Cierra la otra y vuelve a intentarlo.",
    "web.storage_title": "No se pueden guardar los datos",
    "web.storage": "El navegador no lo permite: pasa en la navegación privada. Abre Chess Review en una ventana normal.",
    "web.files_title": "Falta una pieza",
    "web.files": "Chess Review no se ha descargado por completo. Revisa la conexión y vuelve a intentarlo.",
    "web.retry": "Reintentar",
    "install.phone_title": "Ponla en la pantalla de inicio",
    "install.phone_1": "Toca Compartir: en Safari puede estar en el menú ⋯.",
    "install.phone_2": "Elige «Añadir a pantalla de inicio» o «Agregar a Inicio».",
    "install.mac_title": "Ponla en el Dock",
    "install.mac_1": "Abre el menú Archivo de Safari.",
    "install.mac_2": "Elige «Añadir al Dock» o «Agregar al Dock».",
    "install.why": "Así se abre como una app y los datos se conservan. Aquí en el navegador pueden borrarse si pasas 7 días sin abrirla.",
    "install.now": "Hazlo ahora: lo que hagas aquí no pasa al icono.",
    "install.stay": "Seguir aquí",
  },
  fr: {
    "web.other_page_title": "L'application est déjà ouverte",
    "web.other_page": "Chess Review est ouverte dans un autre onglet, et elle ne fonctionne que dans un seul à la fois. Fermez l'autre et réessayez.",
    "web.storage_title": "Impossible d'enregistrer les données",
    "web.storage": "Le navigateur ne le permet pas\u00a0: c'est le cas en navigation privée. Ouvrez Chess Review dans une fenêtre normale.",
    "web.files_title": "Il manque une pièce",
    "web.files": "Chess Review n'a pas été entièrement téléchargée. Vérifiez la connexion et réessayez.",
    "web.retry": "Réessayer",
    "install.phone_title": "Ajoutez Chess Review à l'écran d'accueil",
    "install.phone_1": "Touchez Partager\u00a0: dans Safari, il peut se trouver dans le menu ⋯.",
    "install.phone_2": "Choisissez «\u00a0Sur l'écran d'accueil\u00a0».",
    "install.mac_title": "Ajoutez Chess Review au Dock",
    "install.mac_1": "Ouvrez le menu Fichier de Safari.",
    "install.mac_2": "Choisissez «\u00a0Ajouter au Dock\u00a0».",
    "install.why": "Ainsi, elle s'ouvre comme une application et les données restent. Ici, dans le navigateur, elles peuvent disparaître si vous ne l'ouvrez pas pendant 7 jours.",
    "install.now": "Faites-le maintenant\u00a0: ce que vous faites ici ne sera pas transféré à l'icône.",
    "install.stay": "Continuer ici",
  },
  de: {
    "web.other_page_title": "Schon geöffnet",
    "web.other_page": "Chess Review ist in einem anderen Tab geöffnet und läuft immer nur in einem. Schließ den anderen und versuch es noch mal.",
    "web.storage_title": "Speichern nicht möglich",
    "web.storage": "Der Browser erlaubt es nicht: Das passiert beim privaten Surfen. Öffne Chess Review in einem normalen Fenster.",
    "web.files_title": "Etwas fehlt",
    "web.files": "Chess Review wurde nicht vollständig geladen. Prüfe die Verbindung und versuch es noch mal.",
    "web.retry": "Noch mal",
    "install.phone_title": "Leg die App auf den Home-Bildschirm",
    "install.phone_1": "Tippe auf „Teilen“. In Safari steckt das eventuell im Menü ⋯.",
    "install.phone_2": "Wähle „Zu Home-Bildschirm hinzufügen“ oder „Zum Home-Bildschirm“.",
    "install.mac_title": "Leg die App ins Dock",
    "install.mac_1": "Öffne in Safari das Menü „Ablage“.",
    "install.mac_2": "Wähle „Zum Dock hinzufügen“.",
    "install.why": "So öffnet sich Chess Review wie eine App und die Daten bleiben erhalten. Hier im Browser können sie verloren gehen, wenn du die Seite 7 Tage lang nicht öffnest.",
    "install.now": "Mach es jetzt: Was du hier tust, wird später nicht übernommen.",
    "install.stay": "Hierbleiben",
  },
};

/* The scripts of the pages run between this one and the event. */
const ready = new Promise((done) => {
  addEventListener("DOMContentLoaded", () => {
    for (const lang in TEXTS) Object.assign(TRANSLATIONS[lang], TEXTS[lang]);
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
