/* Before the scripts of the pages. An old browser has to read this file: no recent syntax here. */
(function () {
  // Safari 17.4, Chrome 119, Firefox 121
  if (!window.Promise || !Promise.withResolvers || !navigator.locks || !window.FileSystemFileHandle) {
    location.replace("old.html");
    return;
  }
  // Until somebody chooses. The website has the same two keys: a choice made there is not touched.
  try {
    if (!localStorage.getItem("chessreview.theme")) localStorage.setItem("chessreview.theme", "system");
    if (!localStorage.getItem("chessreview.lang")) localStorage.setItem("chessreview.lang", /^it\b/i.test(navigator.language) ? "it" : "en");
  } catch (err) { /* nothing can be kept: the core says so */ }
})();
