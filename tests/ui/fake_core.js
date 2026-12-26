// Stands in for window.__TAURI__: the commands go to the `fake` fixture in Python.
(() => {
  let onBack = null;
  // The panel of the first time stays away, unless a test asks for it: open_first_time in test_list_page.py.
  const firstTime = sessionStorage.getItem("test.first-time");
  if (firstTime === "next") {
    sessionStorage.setItem("test.first-time", "done");
    localStorage.removeItem("chessreview.welcomed");
  } else if (!firstTime) localStorage.setItem("chessreview.welcomed", "yes");
  window.fakeHeld = {};  // the answers a test gives later: fakeHeld[cmd][i].resolve(value)
  window.__TAURI__ = {
    core: {
      Channel: class { onmessage = () => {}; },  // the last one passed is window.fakeChannel
      async invoke(cmd, args = {}) {
        const { onProgress, ...rest } = args;
        if (onProgress) window.fakeChannel = onProgress;
        const { value, error, hold } = await window.fakeInvoke(cmd, rest);
        if (error) throw error;
        if (hold) return new Promise((resolve, reject) => (fakeHeld[cmd] ||= []).push({ resolve, reject }));
        return value;
      },
    },
    app: { onBackButtonPress: async (handler) => { onBack = handler; } },
    window: { getCurrentWindow: () => fakeWindow },
  };
  // The window of Windows: fakeWindow.calls has what the page asked, fakeWindow.resize(maximized) is Windows doing it.
  let maximized = false, onResize = () => {};
  const asked = (name) => async () => { fakeWindow.calls.push(name); };
  window.fakeWindow = {
    calls: [], minimize: asked("minimize"), toggleMaximize: asked("toggleMaximize"), close: asked("close"),
    isMaximized: async () => maximized,
    onResized: async (handler) => { onResize = handler; },
    resize(now) { maximized = now; onResize(); },
  };
  window.fakeBackButton = () => onBack({ canGoBack: false });
})();
