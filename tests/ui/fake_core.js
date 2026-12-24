// Stands in for window.__TAURI__: the commands go to the `fake` fixture in Python.
(() => {
  let onBack = null;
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
  };
  window.fakeBackButton = () => onBack({ canGoBack: false });
})();
