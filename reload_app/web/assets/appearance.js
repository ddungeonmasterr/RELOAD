(() => {
  const storageKey = 'reload-color-scheme';
  const themes = new Set(['lime', 'ice', 'lilac']);
  const selector = 'input[name="reload-theme"]';
  let theme = 'lime';

  function apply(value) {
    theme = themes.has(value) ? value : 'lime';
    document.documentElement.dataset.reloadTheme = theme;
    for (const option of document.querySelectorAll(selector)) {
      option.checked = option.value === theme;
    }
  }

  try {
    theme = localStorage.getItem(storageKey) || theme;
  } catch {
    // Appearance still works when browser storage is disabled.
  }
  apply(theme);

  document.addEventListener('click', event => {
    if (event.target.closest('[popovertarget="reload-appearance"]')) apply(theme);
  });

  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    const panel = document.querySelector('#reload-appearance:popover-open');
    if (!panel) return;
    event.preventDefault();
    event.stopPropagation();
    panel.hidePopover();
    document.querySelector('.reload-theme-button')?.focus();
  }, true);

  document.addEventListener('change', event => {
    const option = event.target;
    if (!option.matches(selector) || !option.checked || !themes.has(option.value)) return;
    apply(option.value);
    try {
      localStorage.setItem(storageKey, theme);
    } catch {
      // Applying the color does not require storage.
    }
  });

  window.addEventListener('storage', event => {
    if (event.key === storageKey) apply(event.newValue);
  });
})();
