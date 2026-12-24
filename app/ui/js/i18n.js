/* =========================================================================
   i18n - bilingual UI (Italian default, English optional).

   Usage from any other JS file:
     - t("key", {param: value, ...})  -> returns translated string
     - applyI18nToDom()                -> walks the DOM and replaces all
                                          [data-i18n="key"] elements
     - getCurrentLang() / setLang(L)   -> read/write current language
     - LANG_STORAGE_KEY                -> localStorage key

   The current language is persisted in localStorage so it survives reloads.
   ========================================================================= */

const LANG_STORAGE_KEY = "chessreview.lang";
const DEFAULT_LANG = "it";

const TRANSLATIONS = {
  it: {
    // ----- common -----
    "common.back":              "← Indietro",
    "common.search":             "Cerca",
    "common.loading":            "Caricamento...",

    // ----- dashboard -----
    "dashboard.brand":           "Chess Review",
    "dashboard.title":           "Cerca giocatore",
    "dashboard.placeholder":     "es. GothamChess",
    "dashboard.intro":           "Inserisci uno username della piattaforma per scaricare le sue partite.",
    "dashboard.no_recent":       "Nessuna ricerca recente.",
    "dashboard.found_games":     "Trovate <strong>{count}</strong> partite per <strong>{username}</strong>.",
    "dashboard.fetching":        "Scarico le partite...",
    "dashboard.lang_label":      "Lingua",
    "dashboard.remove_recent":   "Rimuovi",

    "dashboard.site":            "Sito",
    "time.daily":                "Corrispondenza",
    "time.daily_days":           "Corrispondenza {days} g",
    "month.prev":                "Mese precedente",
    "month.next":                "Mese successivo",
    "month.empty":               "Nessuna partita in questo mese.",
    "notice.saved_copy":         "{reason} Mostro le partite già salvate.",
    "player.computer":           "Stockfish livello {level}",

    // ----- errors of the app's core -----
    "error.user_not_found":      "Utente non trovato.",
    "error.offline":             "Nessuna connessione, o il sito non risponde.",
    "error.too_many_requests":   "Troppe richieste: riprova fra {seconds} secondi.",
    "error.site":                "Il sito ha risposto con un errore ({status}).",
    "error.site_answer":         "Il sito ha dato una risposta che l'app non capisce. Riprova più tardi.",
    "error.game_not_found":      "Partita non trovata.",
    "error.storage":             "Errore nell'archivio dell'app: {detail}",
    "error.no_review":           "Nessuna analisi salvata per questa partita.",
    "error.unreadable_game":     "L'app non riesce a leggere questa partita: {detail}",
    "error.invalid_position":    "Questa posizione non si può giocare: controlla i re, i pedoni, chi muove e che non ci siano troppi pezzi.",
    "error.engine":              "Stockfish si è fermato con un errore: {detail}",
    "error.old_cpu":             "Il processore di questo telefono è troppo vecchio per Stockfish: qui l'app non può analizzare.",
    "error.cancelled":           "Analisi annullata.",

    // ----- engine settings panel -----
    "engine.btn":                "Motore",
    "engine.title":              "Impostazioni del motore",
    "engine.depth":              "Profondità",
    "engine.engines":            "Motori",
    "engine.engines_option":     "{n} (su {cores} core)",
    "engine.cache":              "Spazio per le analisi",
    "engine.cache_none":         "Nessun limite",
    "engine.cache_used":         "Usati {mb} MB",
    "engine.saving":             "Salvataggio...",
    "engine.close":              "Chiudi",

    // ----- credits -----
    "credits.title":             "Crediti e licenze",

    // ----- game card -----
    "game.win":                  "Vittoria",
    "game.loss":                 "Sconfitta",
    "game.draw":                 "Patta",
    "game.result_label":         "Risultato:",
    "game.analyze_btn":          "Analizza",
    "game.analyzed":             "Analizzata · profondità {depth}",
    "game.review_btn":           "Rivedi",
    "game.reanalyze_btn":        "Rianalizza",
    "game.depth_option":         "Profondità {depth}",

    // ----- review loading -----
    "review.loading_title":      "Analisi in corso con Stockfish",
    "review.waiting":            "Aspetto che Stockfish finisca la ricerca di prima...",
    "review.starting":           "Avvio di Stockfish...",
    "review.counter":            "Stockfish: {done} di {total} posizioni",
    "review.classifying":        "Calcolo classi e precisione...",
    "review.ready":              "Revisione pronta",
    "review.unsaved":            "La revisione è pronta ma non si è potuta salvare: quando esci, andrà rifatta.",
    "review.btn_open_review":    "Apri revisione",
    "review.btn_dismiss":        "Chiudi",

    // ----- puzzle card -----
    "puzzle.btn":                "Puzzle",
    "puzzle.title":              "🧩 Allenati con un puzzle mentre aspetti",
    "puzzle.start":              "Da che livello vuoi partire? Poi l'Elo si regola da solo.",
    "puzzle.level_beginner":     "Principiante (400)",
    "puzzle.level_easy":         "Facile (800)",
    "puzzle.level_intermediate": "Intermedio (1200)",
    "puzzle.level_advanced":     "Avanzato (1600)",
    "puzzle.level_expert":       "Esperto (2000)",
    "puzzle.level_master":       "Maestro (2400)",
    "puzzle.btn_start":          "Inizia",
    "puzzle.btn_new":            "⟳ Nuovo",
    "puzzle.btn_hint":           "💡 Suggerimento",
    "puzzle.btn_solution":       "Mostra soluzione",
    "puzzle.loading":            "Caricamento puzzle...",
    "puzzle.your_turn_white":    "Tocca a te (Bianco): trova la mossa migliore",
    "puzzle.your_turn_black":    "Tocca a te (Nero): trova la mossa migliore",
    "puzzle.wrong":              "Sbagliato! Riprova.",
    "puzzle.correct":            "Corretto! ✓",
    "puzzle.continue":           "Continua: trova la mossa successiva.",
    "puzzle.solved":             "Puzzle risolto! 🎉 Premi 'Nuovo' per un altro.",
    "puzzle.finished":           "Puzzle finito. Premi 'Nuovo' per un altro.",
    "puzzle.hint":               "Suggerimento: muovi il pezzo in {square}.",
    "puzzle.solution":           "Ecco la soluzione.",
    "puzzle.db_missing":         "Il database dei puzzle manca: reinstalla l'app.",
    "puzzle.error":              "Errore puzzle: {msg}",
    "puzzle.rating":             "Difficoltà del puzzle: {rating}",
    "puzzle.elo":                "Elo {elo}",

    // ----- summary -----
    "summary.title":             "★ Revisione partita",
    "summary.precision":         "Precisione",
    "summary.performance":       "Punteggio partita",
    "summary.performance_sub":   "(Performance Elo)",
    "summary.scale":             "Sulla scala di Chess.com",
    "summary.phases_title":      "Fasi della partita",
    "summary.phase_opening":     "Apertura",
    "summary.phase_middlegame":  "Mediogioco",
    "summary.phase_endgame":     "Finale",
    "summary.start_review":      "▶ Inizia revisione",
    "summary.vs":                "VS",

    // ----- review main -----
    "review.btn_start":          "⏮ Inizio",
    "review.btn_prev":           "◀ Precedente",
    "review.btn_next":           "Successiva ▶",
    "review.btn_end":            "Fine ⏭",
    "review.btn_flip":           "⇅ Ruota",
    "review.btn_summary":        "📊 Riepilogo",
    "review.moves_header":       "Mosse",
    "review.accuracy_short":     "Precisione: B {white}% / N {black}%",
    "review.color_white":        "BIANCO",
    "review.color_black":        "NERO",
    "review.initial_position":   "Posizione iniziale",
    "review.best_played":        "Mossa migliore secondo Stockfish.",
    "review.best_was":           "Mossa migliore: <strong>{san}</strong> · WP drop: {drop}%",
    "review.btn_show_cont":      "▶ Mostra la continuazione",
    "review.btn_stop_cont":      "◼ Torna alla mossa",
    "review.cont_playing":       "Linea di punizione: ecco come l'avversario sfrutta l'errore...",
    "review.cont_step":          "Mossa {n}/{total}: {san}",
    "review.cont_end":           "Fine della linea ({total} semimosse). Premi \"Torna alla mossa\" per uscire.",
    "review.cont_diverge":       "La PV diverge dalla posizione corrente, interrompo.",

    // ----- free board -----
    "board.btn":                 "Scacchiera libera",
    "board.eraser":              "Gomma",
    "board.start":               "Posizione iniziale",
    "board.clear":               "Svuota",
    "board.white_moves":         "Muove il Bianco",
    "board.black_moves":         "Muove il Nero",
    "board.white_view":          "Vista del Bianco",
    "board.black_view":          "Vista del Nero",
    "board.castling":            "Arrocchi possibili",
    "board.explore":             "Esplora",
    "board.name":                "Nome (facoltativo)",
    "board.save":                "Salva",
    "board.saved":               "Posizioni salvate",
    "board.delete":              "Elimina {name}",
    "board.btn_back":            "↩ Torna alla posizione",

    // ----- variation explorer -----
    "variation.title":           "📐 In variazione",
    "variation.depth":           "Profondità delle mosse provate",
    "variation.btn_back":        "↩ Torna alla partita",
    "variation.eval_loading":    "eval ...",
    "variation.eval_mate_w":     "Matto per il Bianco",
    "variation.eval_mate_b":     "Matto per il Nero",
    "variation.eval_value":      "eval {value}",
    "variation.best":            "best: {san}",
    "variation.error":           "errore: {msg}",

    // ----- move classification labels -----
    "tag.brilliant":             "Brillante",
    "tag.great":                 "Grande mossa",
    "tag.best":                  "Migliore",
    "tag.excellent":             "Eccellente",
    "tag.good":                  "Buona",
    "tag.book":                  "Teoria",
    "tag.inaccuracy":            "Imprecisione",
    "tag.mistake":               "Errore",
    "tag.miss":                  "Occasione persa",
    "tag.blunder":               "Grave errore",
    "tag.forced":                "Forzata",
    "tag.pending":               "In calcolo",

    // ----- piece names (for tactical comments) -----
    "piece.pawn":                "il pedone",
    "piece.knight":              "il cavallo",
    "piece.bishop":              "l'alfiere",
    "piece.rook":                "la torre",
    "piece.queen":               "la donna",
    "piece.king":                "il re",

    // ----- tactical comment templates (key from analyzer) -----
    "comment.miss_default":           "Avevi un'opportunità tattica importante e questa mossa non la sfrutta: l'avversario rientra in partita.",
    "comment.hanging_severe":         "Così lasci {piece} senza adeguata difesa: alla fine degli scambi perdi un pezzo importante.",
    "comment.exchanges_lose_piece":   "Le difese di {piece} non bastano: alla fine degli scambi sulla casa di destinazione perdi materiale.",
    "comment.exchanges_lose_minor":   "Negli scambi che seguono perdi una piccola quantità di materiale (qualità o pedone in più per l'avversario).",
    "comment.punishment_capture":     "L'avversario può ora catturare {piece} con una sequenza tattica: avevi lasciato quel pezzo senza difese sufficienti.",
    "comment.blunder_default":        "Permetti all'avversario una sequenza tattica concreta che gli dà un vantaggio decisivo (materiale o di posizione).",
    "comment.mistake_default":        "Concedi all'avversario un'iniziativa concreta e una posizione sensibilmente migliore.",
    "comment.inaccuracy_default":     "L'avversario può sfruttare questa mossa per migliorare un po' la sua posizione.",

    // ----- months (for the month above the list) -----
    "month.0":  "gennaio", "month.1":  "febbraio", "month.2":  "marzo",
    "month.3":  "aprile",  "month.4":  "maggio",   "month.5":  "giugno",
    "month.6":  "luglio",  "month.7":  "agosto",   "month.8":  "settembre",
    "month.9":  "ottobre", "month.10": "novembre", "month.11": "dicembre",
  },

  en: {
    // ----- common -----
    "common.back":              "← Back",
    "common.search":             "Search",
    "common.loading":            "Loading...",

    // ----- dashboard -----
    "dashboard.brand":           "Chess Review",
    "dashboard.title":           "Search player",
    "dashboard.placeholder":     "e.g. GothamChess",
    "dashboard.intro":           "Enter the username of the chess platform to download their games.",
    "dashboard.no_recent":       "No recent searches.",
    "dashboard.found_games":     "Found <strong>{count}</strong> games for <strong>{username}</strong>.",
    "dashboard.fetching":        "Downloading games...",
    "dashboard.lang_label":      "Language",
    "dashboard.remove_recent":   "Remove",

    "dashboard.site":            "Site",
    "time.daily":                "Daily",
    "time.daily_days":           "Daily {days}d",
    "month.prev":                "Previous month",
    "month.next":                "Next month",
    "month.empty":               "No games in this month.",
    "notice.saved_copy":         "{reason} Showing the saved games.",
    "player.computer":           "Stockfish level {level}",

    // ----- errors of the app's core -----
    "error.user_not_found":      "User not found.",
    "error.offline":             "No connection, or the site is not answering.",
    "error.too_many_requests":   "Too many requests: try again in {seconds} seconds.",
    "error.site":                "The site answered with an error ({status}).",
    "error.site_answer":         "The site gave an answer the app does not understand. Try again later.",
    "error.game_not_found":      "Game not found.",
    "error.storage":             "The app's library failed: {detail}",
    "error.no_review":           "No saved review for this game.",
    "error.unreadable_game":     "The app cannot read this game: {detail}",
    "error.invalid_position":    "This position cannot be played: check the kings, the pawns, the side to move and that there are not too many pieces.",
    "error.engine":              "Stockfish stopped with an error: {detail}",
    "error.old_cpu":             "This phone's processor is too old for Stockfish: the app cannot analyze here.",
    "error.cancelled":           "Analysis cancelled.",

    // ----- engine settings panel -----
    "engine.btn":                "Engine",
    "engine.title":              "Engine settings",
    "engine.depth":              "Depth",
    "engine.engines":            "Engines",
    "engine.engines_option":     "{n} (of {cores} cores)",
    "engine.cache":              "Space for the reviews",
    "engine.cache_none":         "No limit",
    "engine.cache_used":         "{mb} MB used",
    "engine.saving":             "Saving...",
    "engine.close":              "Close",

    // ----- credits -----
    "credits.title":             "Credits and licenses",

    // ----- game card -----
    "game.win":                  "Win",
    "game.loss":                 "Loss",
    "game.draw":                 "Draw",
    "game.result_label":         "Result:",
    "game.analyze_btn":          "Analyze",
    "game.analyzed":             "Analyzed · depth {depth}",
    "game.review_btn":           "Review",
    "game.reanalyze_btn":        "Analyze deeper",
    "game.depth_option":         "Depth {depth}",

    // ----- review loading -----
    "review.loading_title":      "Analysis in progress with Stockfish",
    "review.waiting":            "Waiting for Stockfish to finish the previous search...",
    "review.starting":           "Starting Stockfish...",
    "review.counter":            "Stockfish: {done} of {total} positions",
    "review.classifying":        "Computing classes and accuracy...",
    "review.ready":              "Review ready",
    "review.unsaved":            "The review is ready but could not be saved: once you leave, it has to be run again.",
    "review.btn_open_review":    "Open review",
    "review.btn_dismiss":        "Dismiss",

    // ----- puzzle card -----
    "puzzle.btn":                "Puzzles",
    "puzzle.title":              "🧩 Train with a puzzle while you wait",
    "puzzle.start":              "What level do you want to start from? Your Elo then adjusts by itself.",
    "puzzle.level_beginner":     "Beginner (400)",
    "puzzle.level_easy":         "Easy (800)",
    "puzzle.level_intermediate": "Intermediate (1200)",
    "puzzle.level_advanced":     "Advanced (1600)",
    "puzzle.level_expert":       "Expert (2000)",
    "puzzle.level_master":       "Master (2400)",
    "puzzle.btn_start":          "Start",
    "puzzle.btn_new":            "⟳ New",
    "puzzle.btn_hint":           "💡 Hint",
    "puzzle.btn_solution":       "Show solution",
    "puzzle.loading":            "Loading puzzle...",
    "puzzle.your_turn_white":    "Your turn (White): find the best move",
    "puzzle.your_turn_black":    "Your turn (Black): find the best move",
    "puzzle.wrong":              "Wrong! Try again.",
    "puzzle.correct":            "Correct! ✓",
    "puzzle.continue":           "Continue: find the next move.",
    "puzzle.solved":             "Puzzle solved! 🎉 Press 'New' for another.",
    "puzzle.finished":           "Puzzle finished. Press 'New' for another.",
    "puzzle.hint":               "Hint: move the piece on {square}.",
    "puzzle.solution":           "Here is the solution.",
    "puzzle.db_missing":         "The puzzle database is missing: reinstall the app.",
    "puzzle.error":              "Puzzle error: {msg}",
    "puzzle.rating":             "Puzzle difficulty: {rating}",
    "puzzle.elo":                "Elo {elo}",

    // ----- summary -----
    "summary.title":             "★ Game review",
    "summary.precision":         "Accuracy",
    "summary.performance":       "Game score",
    "summary.performance_sub":   "(Performance Elo)",
    "summary.scale":             "On the Chess.com scale",
    "summary.phases_title":      "Game phases",
    "summary.phase_opening":     "Opening",
    "summary.phase_middlegame":  "Middlegame",
    "summary.phase_endgame":     "Endgame",
    "summary.start_review":      "▶ Start review",
    "summary.vs":                "VS",

    // ----- review main -----
    "review.btn_start":          "⏮ Start",
    "review.btn_prev":           "◀ Previous",
    "review.btn_next":           "Next ▶",
    "review.btn_end":            "End ⏭",
    "review.btn_flip":           "⇅ Flip",
    "review.btn_summary":        "📊 Summary",
    "review.moves_header":       "Moves",
    "review.accuracy_short":     "Accuracy: W {white}% / B {black}%",
    "review.color_white":        "WHITE",
    "review.color_black":        "BLACK",
    "review.initial_position":   "Initial position",
    "review.best_played":        "Best move according to Stockfish.",
    "review.best_was":           "Best move: <strong>{san}</strong> · WP drop: {drop}%",
    "review.btn_show_cont":      "▶ Show continuation",
    "review.btn_stop_cont":      "◼ Back to move",
    "review.cont_playing":       "Punishment line: here's how the opponent exploits the mistake...",
    "review.cont_step":          "Move {n}/{total}: {san}",
    "review.cont_end":           "End of line ({total} half-moves). Press \"Back to move\" to exit.",
    "review.cont_diverge":       "PV diverges from current position, stopping.",

    // ----- free board -----
    "board.btn":                 "Free board",
    "board.eraser":              "Eraser",
    "board.start":               "Starting position",
    "board.clear":               "Clear",
    "board.white_moves":         "White to move",
    "board.black_moves":         "Black to move",
    "board.white_view":          "White's view",
    "board.black_view":          "Black's view",
    "board.castling":            "Castling rights",
    "board.explore":             "Explore",
    "board.name":                "Name (optional)",
    "board.save":                "Save",
    "board.saved":               "Saved positions",
    "board.delete":              "Delete {name}",
    "board.btn_back":            "↩ Back to position",

    // ----- variation explorer -----
    "variation.title":           "📐 In variation",
    "variation.depth":           "Depth of the moves you try",
    "variation.btn_back":        "↩ Back to game",
    "variation.eval_loading":    "eval ...",
    "variation.eval_mate_w":     "Mate for White",
    "variation.eval_mate_b":     "Mate for Black",
    "variation.eval_value":      "eval {value}",
    "variation.best":            "best: {san}",
    "variation.error":           "error: {msg}",

    // ----- move classification labels -----
    "tag.brilliant":             "Brilliant",
    "tag.great":                 "Great move",
    "tag.best":                  "Best",
    "tag.excellent":             "Excellent",
    "tag.good":                  "Good",
    "tag.book":                  "Book",
    "tag.inaccuracy":            "Inaccuracy",
    "tag.mistake":                "Mistake",
    "tag.miss":                  "Missed opportunity",
    "tag.blunder":               "Blunder",
    "tag.forced":                "Forced",
    "tag.pending":               "Calculating",

    // ----- piece names -----
    "piece.pawn":                "the pawn",
    "piece.knight":              "the knight",
    "piece.bishop":              "the bishop",
    "piece.rook":                "the rook",
    "piece.queen":               "the queen",
    "piece.king":                "the king",

    // ----- tactical comment templates -----
    "comment.miss_default":           "You had an important tactical opportunity and this move doesn't take it: your opponent gets back into the game.",
    "comment.hanging_severe":         "You leave {piece} without adequate defense: at the end of the exchanges you lose an important piece.",
    "comment.exchanges_lose_piece":   "The defenders of {piece} aren't enough: at the end of the exchanges on the destination square you lose material.",
    "comment.exchanges_lose_minor":   "In the exchanges that follow you lose a small amount of material (the exchange or an extra pawn for your opponent).",
    "comment.punishment_capture":     "Your opponent can now capture {piece} with a tactical sequence: you left that piece without enough defenders.",
    "comment.blunder_default":        "You allow your opponent a concrete tactical sequence that gives them a decisive advantage (material or positional).",
    "comment.mistake_default":        "You give your opponent concrete initiative and a significantly better position.",
    "comment.inaccuracy_default":     "Your opponent can use this move to slightly improve their position.",

    // ----- months -----
    "month.0":  "January",   "month.1":  "February", "month.2":  "March",
    "month.3":  "April",     "month.4":  "May",      "month.5":  "June",
    "month.6":  "July",      "month.7":  "August",   "month.8":  "September",
    "month.9":  "October",   "month.10": "November", "month.11": "December",
  },
};

function getCurrentLang() {
  const stored = localStorage.getItem(LANG_STORAGE_KEY);
  return (stored === "it" || stored === "en") ? stored : DEFAULT_LANG;
}

function setLang(lang) {
  if (lang !== "it" && lang !== "en") return;
  localStorage.setItem(LANG_STORAGE_KEY, lang);
}

/* Translate a key, optionally interpolating {param} placeholders. */
function t(key, params) {
  const lang = getCurrentLang();
  const dict = TRANSLATIONS[lang] || TRANSLATIONS[DEFAULT_LANG];
  let str = dict[key];
  if (str === undefined) {
    // fallback to default lang, then to the key itself for visibility
    str = TRANSLATIONS[DEFAULT_LANG][key] || key;
  }
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      str = str.replace(new RegExp(`\\{${k}\\}`, "g"), () => String(v));
    }
  }
  return str;
}

/* Walk the DOM and translate every element with [data-i18n]. The element's
   innerHTML is replaced with the translated string (HTML allowed). For
   placeholders, [data-i18n-placeholder] is supported. */
function applyI18nToDom() {
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    el.innerHTML = t(key);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.setAttribute("placeholder", t(el.getAttribute("data-i18n-placeholder")));
  });
  // <html lang="..."> is updated for accessibility / SEO.
  document.documentElement.setAttribute("lang", getCurrentLang());
}

/* Apply on initial load. */
document.addEventListener("DOMContentLoaded", applyI18nToDom);
