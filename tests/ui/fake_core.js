// Stands in for window.__TAURI__: the commands go to the `fake` fixture in Python.
(() => {
  let onBack = null;
  window.__TAURI__ = {
    core: {
      async invoke(cmd, args = {}) {
        const { value, error } = await window.fakeInvoke(cmd, args);
        if (error) throw error;
        return value;
      },
    },
    app: { onBackButtonPress: async (handler) => { onBack = handler; } },
  };
  window.fakeBackButton = () => onBack({ canGoBack: false });
})();
