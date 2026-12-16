// Runs before the first paint (a classic script in popup.html's head): the system's theme, so a light system never
// shows a dark popup while popup.js loads. popup.ts then applies the stored choice. Kept free of imports.
document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: light)").matches ? "daylight" : "midnight";
