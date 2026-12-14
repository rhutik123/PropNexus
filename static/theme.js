(() => {
  const system = matchMedia("(prefers-color-scheme: dark)");
  let mode = "auto";
  try { mode = localStorage.getItem("theme") || mode; } catch {}
  function apply() {
    document.documentElement.dataset.theme = mode === "auto" ? (system.matches ? "dark" : "light") : mode;
  }
  apply();
  system.addEventListener("change", apply);
  document.addEventListener("DOMContentLoaded", () => {
    const picker = document.querySelector(".theme-picker");
    if (!picker) return;
    picker.value = mode;
    picker.onchange = () => {
      mode = picker.value;
      apply();
      try { localStorage.setItem("theme", mode); } catch {}
    };
  });
})();
