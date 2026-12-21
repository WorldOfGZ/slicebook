// Apply the saved theme before the first paint. A separate file, because the content security
// policy forbids inline scripts. The key is shared with src/stores/preferences.ts.
try {
  const theme = localStorage.getItem('slicebook.theme');
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme;
} catch {
  // Storage blocked by the browser: follow the system theme.
}
