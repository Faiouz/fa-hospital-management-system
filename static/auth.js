/* Who is signed in, for the pages in this browser.
   The REAL login lives on the server (Flask session cookie + the database table user_account).
   This file only keeps a small copy of the account (name and role) so menus and page guards can
   work quickly. The copy lives in sessionStorage: it disappears when the tab is closed and is
   checked against the server (/api/me) every time a page opens. No passwords and no demo accounts. */
/* CSRF token: every request that changes data carries a secret token that only our own pages can read
   from the server (see csrf_guard in main.py). This wraps fetch once, so no other page needs to change. */
(function () {
    var realFetch = window.fetch.bind(window), token = null;
    var NO_TOKEN = ['/api/login', '/api/signup', '/api/logout', '/api/password/forgot', '/api/password/reset'];
    function getToken() {
        if (token) return Promise.resolve(token);
        return realFetch('/api/csrf', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (d) { token = d.token || null; return token || ''; })
            .catch(function () { return ''; });
    }
    window.fetch = function (input, init) {
        init = init || {};
        var method = String(init.method || (input && input.method) || 'GET').toUpperCase();
        var u;
        try { u = new URL(typeof input === 'string' ? input : input.url, location.href); } catch (e) { u = null; }
        if (method === 'GET' || method === 'HEAD' || !u || u.origin !== location.origin || NO_TOKEN.indexOf(u.pathname) >= 0) {
            return realFetch(input, init);
        }
        return getToken().then(function (t) {
            var h = new Headers(init.headers || (input && input.headers) || {});
            if (t) h.set('X-CSRF-Token', t);
            var next = {};
            for (var k in init) next[k] = init[k];
            next.headers = h;
            return realFetch(input, next).then(function (r) {
                if (r.status !== 403) return r;
                return r.clone().json().then(function (d) {
                    if (!d || d.code !== 'csrf') return r;
                    token = null;                                     /* the session changed: ask for a new token and try once more */
                    return getToken().then(function (t2) { h.set('X-CSRF-Token', t2); return realFetch(input, next); });
                }).catch(function () { return r; });
            });
        });
    };
})();

(function () {
    var A = window.Auth = {};
    var PUBLIC = ['', 'index.html', 'intro.html', 'news.html', 'contact.html', 'departments.html',
                  'doctors.html', 'doctor-details.html', 'login.html', 'signup.html', 'forgot-password.html', 'reset-password.html'];

    function read(store, k) { try { return store.getItem(k); } catch (e) { return null; } }
    function write(store, k, v) { try { v == null ? store.removeItem(k) : store.setItem(k, v); } catch (e) {} }

    /* Remove every copy this site keeps in the browser (cached records, chat history, old versions). */
    function wipe(store) {
        try {
            var keys = [];
            for (var i = 0; i < store.length; i++) keys.push(store.key(i));
            keys.forEach(function (k) { if (k.indexOf('fa_') === 0) store.removeItem(k); });
        } catch (e) {}
    }

    /* Older versions of the prototype left patient records and demo accounts in localStorage. Remove them. */
    wipe(window.localStorage);

    A.user = function () {
        try { return JSON.parse(read(sessionStorage, 'fa_user')); } catch (e) { return null; }
    };
    A.signIn = function (u) {
        write(sessionStorage, 'fa_user', JSON.stringify({
            id: u.id, role: u.role, first: u.first, last: u.last, email: u.email || '', phone: u.phone || ''
        }));
    };
    A.signOut = function () {
        wipe(sessionStorage);                   /* the account, the cached records, the chat history */
        try { fetch('/api/logout', { method: 'POST', keepalive: true }); } catch (e) {}   /* also end the server login */
    };

    /* Kept for the pages that rename a patient: they update the signed-in account if it is that patient. */
    A.users = function () { var u = A.user(); return u ? [u] : []; };
    A.saveUsers = function (list) {
        var u = A.user();
        var m = u && (list || []).filter(function (x) { return x.id === u.id; })[0];
        if (m) A.signIn(m);
    };

    A.phone = function (p) { return p.replace(/[^\d+]/g, ''); };

    /* Header links change when someone is signed in. */
    A.nav = function () {
        var el = document.getElementById('nav');
        if (!el) return;
        var page = location.pathname.split('/').pop() || 'index.html';
        function link(href, text) {
            return '<a class="lnk" href="' + href + '"' + (page === href ? ' aria-current="page"' : '') + '>' + text + '</a>';
        }
        var u = A.user();
        el.innerHTML = link('news.html', 'News') + link('departments.html', 'Departments') + link('contact.html', 'Contact') +
            (u ? '<a class="btn" href="dashboard.html">My account</a><a class="btn ghost" href="index.html" data-signout>Log out</a>'
               : '<a class="btn ghost" href="login.html">Log in</a><a class="btn" href="signup.html">Sign up</a>');
        [].forEach.call(el.querySelectorAll('[data-signout]'), function (a) { a.addEventListener('click', A.signOut); });
    };
    document.addEventListener('DOMContentLoaded', A.nav);

    /* A "Change password" link next to every Log out button of the workspace pages (not in the public menu). */
    document.addEventListener('DOMContentLoaded', function () {
        [].forEach.call(document.querySelectorAll('[data-signout]'), function (a) {
            if (a.closest('#nav') || !a.parentNode || a.parentNode.querySelector('[data-changepw]')) return;
            var c = document.createElement('a');
            c.className = a.className; c.href = 'change-password.html'; c.setAttribute('data-changepw', '');
            c.textContent = 'Change password'; c.style.marginRight = '10px';
            a.parentNode.insertBefore(c, a);
        });
    });

    /* Ask the server whether the login is still valid. If the browser copy was edited, or the session
       ended (server restarted, account disabled, 8 hours...), the copy is thrown away. If the server
       answers, its name and role replace whatever the browser kept. */
    if (A.user()) {
        fetch('/api/me', { credentials: 'same-origin' }).then(function (r) {
            if (r.status === 401) {
                wipe(sessionStorage);
                var page = location.pathname.split('/').pop();
                if (PUBLIC.indexOf(page) < 0) location.replace('login.html');
                else A.nav();
                return null;
            }
            return r.ok ? r.json() : null;
        }).then(function (d) {
            if (d && d.ok && d.user) {
                var mine = A.user();
                if (mine && (mine.role !== d.user.role || mine.id !== d.user.id)) { A.signIn(d.user); location.reload(); }
                else A.signIn(d.user);
            }
        }).catch(function () { /* server not reachable: keep the page as it is */ });
    }
})();
