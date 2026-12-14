(() => {
  const system = matchMedia("(prefers-color-scheme: dark)");
  let mode = "auto";

  function apply() {
    document.documentElement.dataset.theme =
      mode === "auto" ? (system.matches ? "dark" : "light") : mode;
    document.querySelectorAll("[data-theme-mode]").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.themeMode === mode));
    });
  }

  function restore() {
    try {
      const saved = localStorage.getItem("theme");
      mode = ["dark", "light"].includes(saved) ? saved : "auto";
    } catch {}
    apply();
  }

  restore();
  system.addEventListener("change", apply);
  window.addEventListener("pageshow", restore);
  window.addEventListener("storage", event => {
    if (!event.key || event.key === "theme") restore();
  });
  document.addEventListener("DOMContentLoaded", () => {
    apply();
    document.querySelectorAll("[data-theme-mode]").forEach(button => {
      button.addEventListener("click", () => {
        mode = button.dataset.themeMode;
        apply();
        try { localStorage.setItem("theme", mode); } catch {}
      });
    });
  });
})();
