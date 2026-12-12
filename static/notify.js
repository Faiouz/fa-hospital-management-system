/* The bell icon for the staff desks (doctor, pharmacist ...).

   Add to a page:  <link href="static/notify.css" rel="stylesheet">  and  <script src="static/notify.js"></script>
   (after auth.js). The page needs an element with class "dr-top-right" (the green band) or "topbar" (inner pages); the bell is put in it.
   The server decides who gets which notification (notification_routes.py); this file only shows them.
   Every 20 seconds (and when the tab is opened again) it asks the server for news. */
(function () {
    if (!window.Auth || !Auth.user()) return;
    var host = document.querySelector('.dr-top-right');            /* the green band of the desks */
    var light = false;
    if (!host) { host = document.querySelector('.topbar'); light = true; }     /* the plain top bar of inner pages */
    if (!host) return;

    var EVERY = 20000;
    var BELL = '<path d="M8 16a2 2 0 0 0 2-2H6a2 2 0 0 0 2 2m.995-14.901a1 1 0 1 0-1.99 0A5 5 0 0 0 3 6c0 1.098-.5 6-2 7h14c-1.5-1-2-5.902-2-7 0-2.42-1.72-4.44-4.005-4.901"/>';
    var items = [], unread = 0, seen = null, timer = null;

    /* ---- the button ---- */
    var bell = document.createElement('button');
    bell.type = 'button'; bell.className = 'nf-bell' + (light ? ' nf-light' : '');
    bell.setAttribute('aria-haspopup', 'true'); bell.setAttribute('aria-expanded', 'false'); bell.setAttribute('aria-controls', 'nfPanel');
    bell.innerHTML = '<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">' + BELL + '</svg><span class="nf-count" hidden></span>';
    if (light) host.appendChild(bell); else host.insertBefore(bell, host.firstChild);
    var badge = bell.querySelector('.nf-count');

    /* ---- the list (on <body>, so the header cannot cut it off) ---- */
    var panel = document.createElement('div');
    panel.id = 'nfPanel'; panel.className = 'nf-panel'; panel.hidden = true;
    panel.setAttribute('role', 'region'); panel.setAttribute('aria-label', 'Notifications');
    panel.innerHTML = '<div class="nf-head"><strong>Notifications</strong><button type="button" class="nf-all">Mark all as read</button></div>' +
                      '<ul class="nf-list"></ul>';
    document.body.appendChild(panel);
    var list = panel.querySelector('.nf-list'), allBtn = panel.querySelector('.nf-all');

    var live = document.createElement('div');                     /* screen readers hear a new notification */
    live.className = 'nf-live'; live.setAttribute('aria-live', 'polite');
    document.body.appendChild(live);

    function ago(iso) {
        var s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
        if (s < 60) return 'Just now';
        if (s < 3600) return Math.floor(s / 60) + ' min ago';
        if (s < 86400) return Math.floor(s / 3600) + ' h ago';
        return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
    }

    function draw() {
        badge.hidden = unread < 1;
        badge.textContent = unread > 9 ? '9+' : String(unread);
        bell.setAttribute('aria-label', unread ? 'Notifications, ' + unread + ' unread' : 'Notifications, none unread');
        allBtn.disabled = unread < 1;
        list.innerHTML = '';
        if (!items.length) {
            var e = document.createElement('li'); e.className = 'nf-empty'; e.textContent = 'No notifications yet.';
            list.appendChild(e); return;
        }
        items.forEach(function (n) {
            var li = document.createElement('li'), b = document.createElement('button');
            b.type = 'button'; b.className = 'nf-item' + (n.read ? '' : ' unread');
            var m = document.createElement('span'), t = document.createElement('span');
            m.className = 'nf-msg'; m.textContent = n.message;                   /* textContent: nothing is read as HTML */
            t.className = 'nf-time'; t.textContent = ago(n.at);
            b.appendChild(m); b.appendChild(t);
            b.addEventListener('click', function () { open(n); });
            li.appendChild(b); list.appendChild(li);
        });
    }

    function place() {
        var r = bell.getBoundingClientRect(), w = panel.offsetWidth, vw = document.documentElement.clientWidth;
        var left = Math.min(r.right - w, vw - w - 12);              /* line up with the bell, but never leave the screen */
        panel.style.top = (r.bottom + 10) + 'px';
        panel.style.left = Math.max(12, left) + 'px';
    }

    function load() {
        if (document.hidden) return;
        fetch('/api/notifications', { credentials: 'same-origin' })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (d) {
                if (!d || !d.ok) return;
                var fresh = seen !== null && d.unread > unread;
                var newest = d.items.filter(function (n) { return !n.read; })[0];
                items = d.items; unread = d.unread; seen = true;
                draw();
                if (fresh && newest) {
                    live.textContent = ''; live.textContent = 'New notification: ' + newest.message;
                    bell.classList.remove('nf-ring'); void bell.offsetWidth; bell.classList.add('nf-ring');
                }
            }).catch(function () { /* server not reachable: keep what is shown */ });
    }

    function mark(body) {
        return fetch('/api/notifications/read', {
            method: 'POST', credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {})
        }).catch(function () {});
    }

    function open(n) {
        if (!n.read) {
            n.read = true; unread = Math.max(0, unread - 1); draw();
            mark({ id: n.id }).then(go); return;
        }
        go();
        function go() { if (n.link && /^[A-Za-z0-9_-]+\.html$/.test(n.link)) location.href = n.link; else close(); }
    }

    function toggle(show) {
        if (show === undefined) show = panel.hidden;
        panel.hidden = !show;
        bell.setAttribute('aria-expanded', show ? 'true' : 'false');
        if (show) { place(); load(); }
    }
    function close() { if (!panel.hidden) { toggle(false); bell.focus(); } }

    bell.addEventListener('click', function () { toggle(); });
    allBtn.addEventListener('click', function () {
        items.forEach(function (n) { n.read = true; }); unread = 0; draw(); mark({});
    });
    document.addEventListener('click', function (e) {
        if (!panel.hidden && !panel.contains(e.target) && !bell.contains(e.target)) toggle(false);
    });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
    window.addEventListener('resize', function () { if (!panel.hidden) place(); });
    document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });

    draw();
    load();
    timer = setInterval(load, EVERY);
})();
