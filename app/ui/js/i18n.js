/* =========================================================================
   i18n - bilingual UI (Italian default, English optional).

   Keys are grouped by screen, in the same order in the two languages.

   Usage from any other JS file:
     - t("key", {param: value, ...})  -> returns translated string
     - say(el, () => t("key"))         -> a text that follows the language
     - formatNumber(value, digits)     -> "2,6" in Italian, "2.6" in English
     - applyI18nToDom()                -> walks the DOM and translates
                                          [data-i18n], [data-i18n-placeholder]
                                          and [data-i18n-label] (aria-label)
     - getCurrentLang() / setLang(L)   -> read/write current language; setLang
                                          translates the page where it is, then
                                          sends "langchange" on document
     - LANG_STORAGE_KEY                -> localStorage key

   The current language is persisted in localStorage so it survives reloads.
   ========================================================================= */

const LANG_STORAGE_KEY = "chessreview.lang";
const DEFAULT_LANG = "it";

const TRANSLATIONS = {
  it: {
    // ----- shared: bar, panels, engine, names of classes and pieces -----
    "common.back": "Indietro",
    "common.close": "Chiudi",
    "common.loading": "Caricamento...",
    "menu.title": "Menu",
    "menu.games": "Partite",
    "menu.puzzles": "Puzzle",
    "menu.board": "Scacchiera libera",
    "menu.board_short": "Scacchiera",
    "menu.settings": "Impostazioni",
    "menu.more": "Altro",
    "menu.flip": "Gira la scacchiera",
    "window.min": "Riduci",
    "window.max": "Ingrandisci",
    "window.restore": "Ripristina",
    "window.close": "Chiudi",
    "theme.title": "Tema",
    "theme.system": "Sistema",
    "theme.light": "Chiaro",
    "theme.dark": "Scuro",
    "lang.title": "Lingua",
    "credits.title": "Crediti e licenze",
    "engine.title": "Motore",
    "engine.ready": "Pronto",
    "engine.busy": "In analisi · {percent}%",
    "engine.down": "Non parte",
    "engine.depth": "Profondità dell'analisi",
    "engine.explore_depth": "Profondità delle mosse provate",
    "engine.engines": "Motori insieme",
    "engine.engines_option": "{n} su {cores} core",
    "engine.cache": "Spazio per le analisi",
    "engine.cache_none": "Nessun limite",
    "engine.cache_used": "Usati {mb} MB",
    "engine.saving": "Salvataggio...",
    "game.against": "contro {name}",
    "game.versus": "{white} contro {black}",
    "tag.great": "Ottima",
    "tag.miss": "Occasione mancata",
    "tag.blunder": "Svista",
    "san.K": "re",
    "san.Q": "donna",
    "san.R": "torre",
    "san.B": "alfiere",
    "san.N": "cavallo",
    "time.daily": "Corrispondenza",
    "time.daily_days": "Corrispondenza {days} g",
    "player.computer": "Stockfish livello {level}",
    "tag.brilliant": "Brillante",
    "tag.best": "Migliore",
    "tag.excellent": "Eccellente",
    "tag.good": "Buona",
    "tag.book": "Teoria",
    "tag.inaccuracy": "Imprecisione",
    "tag.mistake": "Errore",
    "tag.forced": "Forzata",
    "tag.pending": "In calcolo",
    "piece.pawn": "il pedone",
    "piece.knight": "il cavallo",
    "piece.bishop": "l'alfiere",
    "piece.rook": "la torre",
    "piece.queen": "la donna",
    "piece.king": "il re",

    // ----- games: the list -----
    "dashboard.search": "Cerca",
    "dashboard.title": "Cerca giocatore",
    "dashboard.placeholder": "es. GothamChess",
    "dashboard.intro": "Inserisci uno username della piattaforma per scaricare le sue partite.",
    "dashboard.no_recent": "Nessuna ricerca recente.",
    "dashboard.found_games": "Trovate <strong>{count}</strong> partite per <strong>{username}</strong>.",
    "dashboard.fetching": "Scarico le partite...",
    "dashboard.remove_recent": "Rimuovi",
    "dashboard.site": "Sito",
    "month.prev": "Mese precedente",
    "month.next": "Mese successivo",
    "month.empty": "Nessuna partita in questo mese.",
    "notice.saved_copy": "{reason} Mostro le partite già salvate.",
    "game.win": "Vittoria",
    "game.loss": "Sconfitta",
    "game.draw": "Patta",
    "game.result_label": "Risultato:",
    "game.analyze_btn": "Analizza",
    "game.analyzed": "Analizzata · profondità {depth}",
    "game.review_btn": "Rivedi",
    "game.reanalyze_btn": "Rianalizza",
    "game.depth_option": "Profondità {depth}",
    "month.0": "gennaio",
    "month.1": "febbraio",
    "month.2": "marzo",
    "month.3": "aprile",
    "month.4": "maggio",
    "month.5": "giugno",
    "month.6": "luglio",
    "month.7": "agosto",
    "month.8": "settembre",
    "month.9": "ottobre",
    "month.10": "novembre",
    "month.11": "dicembre",

    // ----- puzzle -----
    "puzzle.title": "🧩 Allenati con un puzzle mentre aspetti",
    "puzzle.start": "Da che livello vuoi partire? Poi l'Elo si regola da solo.",
    "puzzle.level_beginner": "Principiante (400)",
    "puzzle.level_easy": "Facile (800)",
    "puzzle.level_intermediate": "Intermedio (1200)",
    "puzzle.level_advanced": "Avanzato (1600)",
    "puzzle.level_expert": "Esperto (2000)",
    "puzzle.level_master": "Maestro (2400)",
    "puzzle.btn_start": "Inizia",
    "puzzle.btn_new": "⟳ Nuovo",
    "puzzle.btn_hint": "💡 Suggerimento",
    "puzzle.btn_solution": "Mostra soluzione",
    "puzzle.loading": "Caricamento puzzle...",
    "puzzle.your_turn_white": "Tocca a te (Bianco): trova la mossa migliore",
    "puzzle.your_turn_black": "Tocca a te (Nero): trova la mossa migliore",
    "puzzle.wrong": "Sbagliato! Riprova.",
    "puzzle.correct": "Corretto! ✓",
    "puzzle.continue": "Continua: trova la mossa successiva.",
    "puzzle.solved": "Puzzle risolto! 🎉 Premi 'Nuovo' per un altro.",
    "puzzle.finished": "Puzzle finito. Premi 'Nuovo' per un altro.",
    "puzzle.hint": "Suggerimento: muovi il pezzo in {square}.",
    "puzzle.solution": "Ecco la soluzione.",
    "puzzle.db_missing": "Il database dei puzzle manca: reinstalla l'app.",
    "puzzle.error": "Errore puzzle: {msg}",
    "puzzle.rating": "Difficoltà del puzzle: {rating}",
    "puzzle.elo": "Elo {elo}",

    // ----- waiting: the analysis under way -----
    "waiting.bar": "Analisi in corso",
    "waiting.bar_done": "Analisi finita",
    "review.loading_title": "Analisi in corso con Stockfish",
    "review.waiting": "Aspetto che Stockfish finisca la ricerca di prima...",
    "review.starting": "Avvio di Stockfish...",
    "review.counter": "Stockfish: {done} di {total} posizioni",
    "review.classifying": "Calcolo classi e precisione...",
    "review.ready": "Revisione pronta",
    "review.unsaved": "La revisione è pronta ma non si è potuta salvare: quando esci, andrà rifatta.",
    "review.btn_open_review": "Apri revisione",
    "review.btn_dismiss": "Chiudi",

    // ----- summary -----
    "summary.bar": "Riepilogo",
    "summary.screens": "Schermate della partita",
    "summary.start_review": "Inizia revisione",
    "summary.copy": "Copia PGN",
    "summary.copied": "Copiato",
    "summary.copy_failed": "Copia non riuscita",
    "summary.again": "Rianalizza",
    "summary.again_depth": "Analizzata a profondità {depth}.",
    "summary.again_new": "Nuova profondità",
    "summary.one_move": "1 mossa",
    "summary.moves": "{count} mosse",
    "summary.unfinished": "Non finita",
    "summary.white": "Bianco",
    "summary.black": "Nero",
    "summary.precision": "Precisione",
    "summary.performance": "Elo performance",
    "summary.about_performance": "Che cos'è l'Elo performance",
    "summary.performance_note": "Una stima di quanto hai giocato bene in questa partita. Parte dal tuo Elo e conta la precisione.",
    "summary.scale": "È sulla scala di Chess.com.",
    "summary.counts": "Mosse per categoria",
    "summary.phases": "Come sono andate le fasi",
    "summary.phase_opening": "Apertura",
    "summary.phase_middlegame": "Mediogioco",
    "summary.phase_endgame": "Finale",
    "summary.phase_move": "mossa {from}",
    "summary.phase_moves": "mosse {from}–{to}",
    "summary.phase_none": "Non giocata",
    "summary.chart": "Probabilità di vittoria",
    "summary.chart_note": "Chiaro = Bianco, scuro = Nero",
    "summary.moments": "Momenti chiave",
    "trend.name": "Probabilità di vittoria del Bianco, mossa per mossa",

    // ----- moves: the review, move by move, and the moves tried -----
    "moves.bar": "Revisione",
    "review.btn_start": "⏮ Inizio",
    "review.btn_prev": "◀ Precedente",
    "review.btn_next": "Successiva ▶",
    "review.btn_end": "Fine ⏭",
    "review.btn_flip": "⇅ Ruota",
    "review.btn_summary": "📊 Riepilogo",
    "review.moves_header": "Mosse",
    "review.accuracy_short": "Precisione: B {white}% / N {black}%",
    "review.color_white": "BIANCO",
    "review.color_black": "NERO",
    "review.initial_position": "Posizione iniziale",
    "review.best_played": "Mossa migliore secondo Stockfish.",
    "review.best_was": "Mossa migliore: <strong>{san}</strong> · WP drop: {drop}%",
    "review.btn_show_cont": "▶ Mostra la continuazione",
    "review.btn_stop_cont": "◼ Torna alla mossa",
    "review.cont_playing": "Linea di punizione: ecco come l'avversario sfrutta l'errore...",
    "review.cont_step": "Mossa {n}/{total}: {san}",
    "review.cont_end": "Fine della linea ({total} semimosse). Premi \"Torna alla mossa\" per uscire.",
    "review.cont_diverge": "La PV diverge dalla posizione corrente, interrompo.",
    "variation.title": "📐 In variazione",
    "variation.btn_back": "↩ Torna alla partita",
    "variation.eval_loading": "eval ...",
    "variation.eval_mate_w": "Matto per il Bianco",
    "variation.eval_mate_b": "Matto per il Nero",
    "variation.eval_value": "eval {value}",
    "variation.best": "best: {san}",
    "variation.error": "errore: {msg}",
    "comment.miss_default": "Avevi un'opportunità tattica importante e questa mossa non la sfrutta: l'avversario rientra in partita.",
    "comment.hanging_severe": "Così lasci {piece} senza adeguata difesa: alla fine degli scambi perdi un pezzo importante.",
    "comment.exchanges_lose_piece": "Le difese di {piece} non bastano: alla fine degli scambi sulla casa di destinazione perdi materiale.",
    "comment.exchanges_lose_minor": "Negli scambi che seguono perdi una piccola quantità di materiale (qualità o pedone in più per l'avversario).",
    "comment.punishment_capture": "L'avversario può ora catturare {piece} con una sequenza tattica: avevi lasciato quel pezzo senza difese sufficienti.",
    "comment.blunder_default": "Permetti all'avversario una sequenza tattica concreta che gli dà un vantaggio decisivo (materiale o di posizione).",
    "comment.mistake_default": "Concedi all'avversario un'iniziativa concreta e una posizione sensibilmente migliore.",
    "comment.inaccuracy_default": "L'avversario può sfruttare questa mossa per migliorare un po' la sua posizione.",

    // ----- editor: the free board -----
    "board.edit": "Modifica posizione",
    "board.eraser": "Gomma",
    "board.start": "Posizione iniziale",
    "board.clear": "Svuota",
    "board.white_moves": "Muove il Bianco",
    "board.black_moves": "Muove il Nero",
    "board.white_view": "Vista del Bianco",
    "board.black_view": "Vista del Nero",
    "board.castling": "Arrocchi possibili",
    "board.explore": "Esplora",
    "board.name": "Nome (facoltativo)",
    "board.save": "Salva",
    "board.saved": "Posizioni salvate",
    "board.delete": "Elimina {name}",
    "board.btn_back": "↩ Torna alla posizione",

    // ----- errors of the core -----
    "error.user_not_found": "Utente non trovato.",
    "error.offline": "Nessuna connessione, o il sito non risponde.",
    "error.too_many_requests": "Troppe richieste: riprova fra {seconds} secondi.",
    "error.site": "Il sito ha risposto con un errore ({status}).",
    "error.site_answer": "Il sito ha dato una risposta che l'app non capisce. Riprova più tardi.",
    "error.game_not_found": "Partita non trovata.",
    "error.storage": "Errore nell'archivio dell'app: {detail}",
    "error.no_review": "Nessuna analisi salvata per questa partita.",
    "error.unreadable_game": "L'app non riesce a leggere questa partita: {detail}",
    "error.invalid_position": "Questa posizione non si può giocare: controlla i re, i pedoni, chi muove e che non ci siano troppi pezzi.",
    "error.engine": "Stockfish si è fermato con un errore: {detail}",
    "error.old_cpu": "Il processore di questo telefono è troppo vecchio per Stockfish: qui l'app non può analizzare.",
    "error.cancelled": "Analisi annullata.",
  },

  en: {
    // ----- shared: bar, panels, engine, names of classes and pieces -----
    "common.back": "Back",
    "common.close": "Close",
    "common.loading": "Loading...",
    "menu.title": "Menu",
    "menu.games": "Games",
    "menu.puzzles": "Puzzles",
    "menu.board": "Free board",
    "menu.board_short": "Board",
    "menu.settings": "Settings",
    "menu.more": "More",
    "menu.flip": "Flip the board",
    "window.min": "Minimize",
    "window.max": "Maximize",
    "window.restore": "Restore",
    "window.close": "Close",
    "theme.title": "Theme",
    "theme.system": "System",
    "theme.light": "Light",
    "theme.dark": "Dark",
    "lang.title": "Language",
    "credits.title": "Credits and licenses",
    "engine.title": "Engine",
    "engine.ready": "Ready",
    "engine.busy": "Analyzing · {percent}%",
    "engine.down": "Not starting",
    "engine.depth": "Analysis depth",
    "engine.explore_depth": "Depth of the moves you try",
    "engine.engines": "Engines at once",
    "engine.engines_option": "{n} of {cores} cores",
    "engine.cache": "Space for the reviews",
    "engine.cache_none": "No limit",
    "engine.cache_used": "{mb} MB used",
    "engine.saving": "Saving...",
    "game.against": "vs {name}",
    "game.versus": "{white} vs {black}",
    "tag.great": "Great",
    "tag.miss": "Miss",
    "tag.blunder": "Blunder",
    "san.K": "king",
    "san.Q": "queen",
    "san.R": "rook",
    "san.B": "bishop",
    "san.N": "knight",
    "time.daily": "Daily",
    "time.daily_days": "Daily {days}d",
    "player.computer": "Stockfish level {level}",
    "tag.brilliant": "Brilliant",
    "tag.best": "Best",
    "tag.excellent": "Excellent",
    "tag.good": "Good",
    "tag.book": "Book",
    "tag.inaccuracy": "Inaccuracy",
    "tag.mistake": "Mistake",
    "tag.forced": "Forced",
    "tag.pending": "Calculating",
    "piece.pawn": "the pawn",
    "piece.knight": "the knight",
    "piece.bishop": "the bishop",
    "piece.rook": "the rook",
    "piece.queen": "the queen",
    "piece.king": "the king",

    // ----- games: the list -----
    "dashboard.search": "Search",
    "dashboard.title": "Search player",
    "dashboard.placeholder": "e.g. GothamChess",
    "dashboard.intro": "Enter the username of the chess platform to download their games.",
    "dashboard.no_recent": "No recent searches.",
    "dashboard.found_games": "Found <strong>{count}</strong> games for <strong>{username}</strong>.",
    "dashboard.fetching": "Downloading games...",
    "dashboard.remove_recent": "Remove",
    "dashboard.site": "Site",
    "month.prev": "Previous month",
    "month.next": "Next month",
    "month.empty": "No games in this month.",
    "notice.saved_copy": "{reason} Showing the saved games.",
    "game.win": "Win",
    "game.loss": "Loss",
    "game.draw": "Draw",
    "game.result_label": "Result:",
    "game.analyze_btn": "Analyze",
    "game.analyzed": "Analyzed · depth {depth}",
    "game.review_btn": "Review",
    "game.reanalyze_btn": "Analyze deeper",
    "game.depth_option": "Depth {depth}",
    "month.0": "January",
    "month.1": "February",
    "month.2": "March",
    "month.3": "April",
    "month.4": "May",
    "month.5": "June",
    "month.6": "July",
    "month.7": "August",
    "month.8": "September",
    "month.9": "October",
    "month.10": "November",
    "month.11": "December",

    // ----- puzzle -----
    "puzzle.title": "🧩 Train with a puzzle while you wait",
    "puzzle.start": "What level do you want to start from? Your Elo then adjusts by itself.",
    "puzzle.level_beginner": "Beginner (400)",
    "puzzle.level_easy": "Easy (800)",
    "puzzle.level_intermediate": "Intermediate (1200)",
    "puzzle.level_advanced": "Advanced (1600)",
    "puzzle.level_expert": "Expert (2000)",
    "puzzle.level_master": "Master (2400)",
    "puzzle.btn_start": "Start",
    "puzzle.btn_new": "⟳ New",
    "puzzle.btn_hint": "💡 Hint",
    "puzzle.btn_solution": "Show solution",
    "puzzle.loading": "Loading puzzle...",
    "puzzle.your_turn_white": "Your turn (White): find the best move",
    "puzzle.your_turn_black": "Your turn (Black): find the best move",
    "puzzle.wrong": "Wrong! Try again.",
    "puzzle.correct": "Correct! ✓",
    "puzzle.continue": "Continue: find the next move.",
    "puzzle.solved": "Puzzle solved! 🎉 Press 'New' for another.",
    "puzzle.finished": "Puzzle finished. Press 'New' for another.",
    "puzzle.hint": "Hint: move the piece on {square}.",
    "puzzle.solution": "Here is the solution.",
    "puzzle.db_missing": "The puzzle database is missing: reinstall the app.",
    "puzzle.error": "Puzzle error: {msg}",
    "puzzle.rating": "Puzzle difficulty: {rating}",
    "puzzle.elo": "Elo {elo}",

    // ----- waiting: the analysis under way -----
    "waiting.bar": "Analysis in progress",
    "waiting.bar_done": "Analysis done",
    "review.loading_title": "Analysis in progress with Stockfish",
    "review.waiting": "Waiting for Stockfish to finish the previous search...",
    "review.starting": "Starting Stockfish...",
    "review.counter": "Stockfish: {done} of {total} positions",
    "review.classifying": "Computing classes and accuracy...",
    "review.ready": "Review ready",
    "review.unsaved": "The review is ready but could not be saved: once you leave, it has to be run again.",
    "review.btn_open_review": "Open review",
    "review.btn_dismiss": "Dismiss",

    // ----- summary -----
    "summary.bar": "Summary",
    "summary.screens": "Screens of the game",
    "summary.start_review": "Start review",
    "summary.copy": "Copy PGN",
    "summary.copied": "Copied",
    "summary.copy_failed": "Copy failed",
    "summary.again": "Analyze deeper",
    "summary.again_depth": "Analyzed at depth {depth}.",
    "summary.again_new": "New depth",
    "summary.one_move": "1 move",
    "summary.moves": "{count} moves",
    "summary.unfinished": "Not finished",
    "summary.white": "White",
    "summary.black": "Black",
    "summary.precision": "Accuracy",
    "summary.performance": "Performance Elo",
    "summary.about_performance": "What the performance Elo is",
    "summary.performance_note": "An estimate of how well you played in this game. It starts from your Elo and counts the accuracy.",
    "summary.scale": "It is on the Chess.com scale.",
    "summary.counts": "Moves by class",
    "summary.phases": "How the phases went",
    "summary.phase_opening": "Opening",
    "summary.phase_middlegame": "Middlegame",
    "summary.phase_endgame": "Endgame",
    "summary.phase_move": "move {from}",
    "summary.phase_moves": "moves {from}–{to}",
    "summary.phase_none": "Not played",
    "summary.chart": "Chance to win",
    "summary.chart_note": "Light = White, dark = Black",
    "summary.moments": "Key moments",
    "trend.name": "White's chance to win, move by move",

    // ----- moves: the review, move by move, and the moves tried -----
    "moves.bar": "Review",
    "review.btn_start": "⏮ Start",
    "review.btn_prev": "◀ Previous",
    "review.btn_next": "Next ▶",
    "review.btn_end": "End ⏭",
    "review.btn_flip": "⇅ Flip",
    "review.btn_summary": "📊 Summary",
    "review.moves_header": "Moves",
    "review.accuracy_short": "Accuracy: W {white}% / B {black}%",
    "review.color_white": "WHITE",
    "review.color_black": "BLACK",
    "review.initial_position": "Initial position",
    "review.best_played": "Best move according to Stockfish.",
    "review.best_was": "Best move: <strong>{san}</strong> · WP drop: {drop}%",
    "review.btn_show_cont": "▶ Show continuation",
    "review.btn_stop_cont": "◼ Back to move",
    "review.cont_playing": "Punishment line: here's how the opponent exploits the mistake...",
    "review.cont_step": "Move {n}/{total}: {san}",
    "review.cont_end": "End of line ({total} half-moves). Press \"Back to move\" to exit.",
    "review.cont_diverge": "PV diverges from current position, stopping.",
    "variation.title": "📐 In variation",
    "variation.btn_back": "↩ Back to game",
    "variation.eval_loading": "eval ...",
    "variation.eval_mate_w": "Mate for White",
    "variation.eval_mate_b": "Mate for Black",
    "variation.eval_value": "eval {value}",
    "variation.best": "best: {san}",
    "variation.error": "error: {msg}",
    "comment.miss_default": "You had an important tactical opportunity and this move doesn't take it: your opponent gets back into the game.",
    "comment.hanging_severe": "You leave {piece} without adequate defense: at the end of the exchanges you lose an important piece.",
    "comment.exchanges_lose_piece": "The defenders of {piece} aren't enough: at the end of the exchanges on the destination square you lose material.",
    "comment.exchanges_lose_minor": "In the exchanges that follow you lose a small amount of material (the exchange or an extra pawn for your opponent).",
    "comment.punishment_capture": "Your opponent can now capture {piece} with a tactical sequence: you left that piece without enough defenders.",
    "comment.blunder_default": "You allow your opponent a concrete tactical sequence that gives them a decisive advantage (material or positional).",
    "comment.mistake_default": "You give your opponent concrete initiative and a significantly better position.",
    "comment.inaccuracy_default": "Your opponent can use this move to slightly improve their position.",

    // ----- editor: the free board -----
    "board.edit": "Edit position",
    "board.eraser": "Eraser",
    "board.start": "Starting position",
    "board.clear": "Clear",
    "board.white_moves": "White to move",
    "board.black_moves": "Black to move",
    "board.white_view": "White's view",
    "board.black_view": "Black's view",
    "board.castling": "Castling rights",
    "board.explore": "Explore",
    "board.name": "Name (optional)",
    "board.save": "Save",
    "board.saved": "Saved positions",
    "board.delete": "Delete {name}",
    "board.btn_back": "↩ Back to position",

    // ----- errors of the core -----
    "error.user_not_found": "User not found.",
    "error.offline": "No connection, or the site is not answering.",
    "error.too_many_requests": "Too many requests: try again in {seconds} seconds.",
    "error.site": "The site answered with an error ({status}).",
    "error.site_answer": "The site gave an answer the app does not understand. Try again later.",
    "error.game_not_found": "Game not found.",
    "error.storage": "The app's library failed: {detail}",
    "error.no_review": "No saved review for this game.",
    "error.unreadable_game": "The app cannot read this game: {detail}",
    "error.invalid_position": "This position cannot be played: check the kings, the pawns, the side to move and that there are not too many pieces.",
    "error.engine": "Stockfish stopped with an error: {detail}",
    "error.old_cpu": "This phone's processor is too old for Stockfish: the app cannot analyze here.",
    "error.cancelled": "Analysis cancelled.",
  },
};

function getCurrentLang() {
  const stored = readStored(LANG_STORAGE_KEY);
  return (stored === "it" || stored === "en") ? stored : DEFAULT_LANG;
}

function setLang(lang) {
  if (lang !== "it" && lang !== "en") return;
  writeStored(LANG_STORAGE_KEY, lang);
  applyI18nToDom();
  document.dispatchEvent(new CustomEvent("langchange"));
}

function formatNumber(value, digits) {
  return value.toLocaleString(getCurrentLang(),
    { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: false });
}

const said = new Map();  // element -> the function that gives its text

/* The text of an element, given by a function: a change of language calls it again. */
function say(el, text) {
  said.set(el, text);
  el.textContent = text();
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
   placeholders, [data-i18n-placeholder] is supported, for aria-label [data-i18n-label]. */
function applyI18nToDom() {
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    el.innerHTML = t(key);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.setAttribute("placeholder", t(el.getAttribute("data-i18n-placeholder")));
  });
  document.querySelectorAll("[data-i18n-label]").forEach((el) => {
    el.setAttribute("aria-label", t(el.dataset.i18nLabel));
  });
  for (const [el, text] of said) {
    if (el.isConnected) el.textContent = text();
    else said.delete(el);
  }
  // <html lang="..."> is updated for accessibility / SEO.
  document.documentElement.setAttribute("lang", getCurrentLang());
}

/* Apply on initial load. */
document.addEventListener("DOMContentLoaded", applyI18nToDom);
