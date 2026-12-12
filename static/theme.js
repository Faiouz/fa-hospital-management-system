/* Light / dark theme.

   Load it in the <head> of every page:  <script src="static/theme.js"></script>
   It does two things:
     1. at once (before the page is drawn, so there is no white flash) it sets  data-theme="dark" or "light"  on <html>;
        theme.css turns that into colours. Bootstrap's own dark mode is switched with data-bs-theme.
     2. when the page is ready it adds the round moon / sun button at the bottom left.

   Which theme? The person's own choice if they made one, otherwise the device's setting (prefers-color-scheme).
   The choice is kept in this browser under the key "hms_theme". The key must NOT start with "fa_":
   auth.js removes every "fa_" key from the browser on each page load. */
(function () {
    var KEY = 'hms_theme';
    var root = document.documentElement;
    var media = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

    function saved() {
        try { var v = localStorage.getItem(KEY); return v === 'dark' || v === 'light' ? v : null; } catch (e) { return null; }
    }
    function wanted() { return saved() || (media && media.matches ? 'dark' : 'light'); }
    function apply(theme) {
        root.setAttribute('data-theme', theme);
        root.setAttribute('data-bs-theme', theme);
        var b = document.getElementById('themeToggle');
        if (b) {
            b.setAttribute('aria-pressed', theme === 'dark' ? 'true' : 'false');
            b.title = theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode';
            b.innerHTML = theme === 'dark' ? SUN : MOON;
        }
    }

    var MOON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';
    var SUN = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/>' +
              '<path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/></svg>';

    apply(wanted());                                        /* before the first paint */

    if (media && media.addEventListener) {                  /* the device switches (for example at sunset) and nobody chose yet */
        media.addEventListener('change', function () { if (!saved()) apply(wanted()); });
    }
    window.addEventListener('storage', function (e) {       /* another tab of this site changed the theme */
        if (e.key === KEY) apply(wanted());
    });

    function addButton() {
        if (document.getElementById('themeToggle')) return;
        var b = document.createElement('button');
        b.type = 'button'; b.id = 'themeToggle'; b.className = 'theme-toggle';
        b.setAttribute('aria-label', 'Dark mode');           /* the name stays the same; aria-pressed tells the state */
        b.addEventListener('click', function () {
            var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
            try { localStorage.setItem(KEY, next); } catch (e) { /* private mode: the choice lasts until the page closes */ }
            apply(next);
        });
        document.body.appendChild(b);
        apply(root.getAttribute('data-theme') || wanted());
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', addButton); else addButton();
})();
