// Chooses the light or the dark paint before the first frame is drawn, so the page never flashes the wrong one.
// The visitor's own choice wins; without one the page follows the system.

(() => {
  let saved = null;
  try {
    saved = localStorage.getItem("tamirhane-theme");
  } catch { /* storage is closed to the page: follow the system */ }
  const dark = saved === "dark" || (saved !== "light" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
})();
