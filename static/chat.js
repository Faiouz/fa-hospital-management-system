/* FA Assistant: floating mascot button in the bottom-right corner.
   - Anyone can see the button, but chatting needs a login (the same demo login the rest of the prototype uses).
   - While the assistant is thinking it shows the "thinking" pose; while it talks it bounces and glows.
   - The conversation is saved on the server (table chat_message), so it follows you from page to page and from device to device.
   - When the assistant prepares a booking / cancel / move it shows a Confirm button; nothing changes until you press it. */
(function () {
    if (window.__faChat) return;
    window.__faChat = true;

    var IMG = 'static/photos/mascot/';
    var KEY_OPEN = 'fa_chat_open', KEY_TIP = 'fa_chat_tip', KEY_VOICE = 'fa_chat_voice';

    function store(k, v) { try { if (v === undefined) return sessionStorage.getItem(k); v === null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, v); } catch (e) { return null; } }
    function user() {
        return (window.Auth && Auth.user) ? Auth.user() : null;
    }
    function loadHist() {
        return fetch('/api/chat/history', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); }).then(function (j) { return j.messages || []; }).catch(function () { return []; });
    }

    function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }

    /* ---------- build ---------- */
    var root = el('div'); root.id = 'fa-chat';
    root.innerHTML =
        '<div class="fa-tip" id="fa-tip" hidden>Need help? Ask me!</div>' +
        '<button class="fa-fab" id="fa-fab" type="button" aria-label="Open FA Assistant chat">' +
            '<img class="fab-main" src="' + IMG + 'happy.png" alt="">' +
            '<img class="fab-alt" src="' + IMG + 'think.png" alt="">' +
        '</button>' +
        '<section class="fa-win" id="fa-win" role="dialog" aria-label="FA Assistant chat">' +
            '<div class="fa-peek" aria-hidden="true">' +
                '<img class="main" src="' + IMG + 'happy.png" alt="">' +
                '<img class="alt" src="' + IMG + 'think.png" alt="">' +
                '<span class="bars"><i></i><i></i><i></i></span>' +
            '</div>' +
            '<div class="fa-head">' +
                '<button class="fa-x" id="fa-voice" type="button" aria-pressed="false" title="Read answers aloud" aria-label="Read answers aloud">&#128266;</button>' +
                '<button class="fa-x" id="fa-min" type="button" aria-label="Minimise chat">&minus;</button>' +
                '<button class="fa-x" id="fa-close" type="button" title="End chat and clear it" aria-label="Close chat and clear it">&#10005;</button>' +
            '</div>' +
            '<div id="fa-main" style="display:contents"></div>' +
        '</section>';
    document.body.appendChild(root);

    var fab = root.querySelector('#fa-fab'), win = root.querySelector('#fa-win'), tip = root.querySelector('#fa-tip');
    var mainEl = root.querySelector('#fa-main'), voiceBtn = root.querySelector('#fa-voice');
    var busy = false, typer = null, wasSpeakingTimer = null;

    /* ---------- open / close ---------- */
    function open() {
        root.classList.add('open', 'idle-open');
        tip.hidden = true; store(KEY_OPEN, '1');
        render();
        var i = root.querySelector('#fa-in'); if (i) setTimeout(function () { i.focus(); }, 60);
    }
    function close() {
        stopSpeaking(); root.classList.remove('open', 'idle-open', 'thinking', 'speaking'); store(KEY_OPEN, null);
        fab.focus({ preventScroll: true });
    }
    fab.addEventListener('click', open);
    tip.addEventListener('click', open);
    root.querySelector('#fa-min').addEventListener('click', close);
    root.querySelector('#fa-close').addEventListener('click', function () {
        fetch('/api/chat/history', { method: 'DELETE', credentials: 'same-origin' }).catch(function () {});
        close();
    });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && root.classList.contains('open')) close(); });

    /* ---------- voice (optional, off by default) ---------- */
    var canSpeak = 'speechSynthesis' in window;
    if (!canSpeak) voiceBtn.style.display = 'none';
    function voiceOn() { return store(KEY_VOICE) === '1'; }
    function paintVoice() { voiceBtn.setAttribute('aria-pressed', voiceOn() ? 'true' : 'false'); voiceBtn.style.color = voiceOn() ? '#3ddc97' : ''; voiceBtn.innerHTML = voiceOn() ? '&#128266;' : '&#128263;'; }
    voiceBtn.addEventListener('click', function () { store(KEY_VOICE, voiceOn() ? null : '1'); if (!voiceOn()) stopSpeaking(); paintVoice(); });
    paintVoice();
    function stopSpeaking() { if (canSpeak) try { speechSynthesis.cancel(); } catch (e) {} }

    /* ---------- render: locked or chat ---------- */
    function render() {
        var u = user();
        mainEl.innerHTML = '';
        root.classList.toggle('locked', !u);
        if (!u) { renderLocked(); return; }
        renderChat(u);
    }

    function renderLocked() {
        var next = encodeURIComponent(location.pathname.split('/').pop() || 'index.html');
        var d = el('div', 'fa-lock',
            '<img src="' + IMG + 'wave.png" alt="">' +
            '<h3>Hi, I\u2019m FA Assistant</h3>' +
            '<p>Please log in to chat with me. I can help with doctors, departments, visiting hours and using the website.</p>' +
            '<div class="acts"><a class="pri" href="login.html">Log in</a><a href="signup.html">Sign up</a></div>');
        mainEl.appendChild(d);
    }

    function renderChat(u) {
        var body = el('div', 'fa-body'); body.id = 'fa-body'; body.setAttribute('aria-live', 'polite');
        var note = el('div', 'fa-note', 'I can\u2019t give medical diagnoses. In an emergency, go to the Emergency department.');
        var form = el('form', 'fa-form');
        form.innerHTML = '<input id="fa-in" type="text" maxlength="500" placeholder="Type your message..." autocomplete="off" aria-label="Type your message">' +
            '<button class="fa-send" type="submit" aria-label="Send"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M3.4 20.4 21 12 3.4 3.6 3.3 10l12.6 2-12.6 2z"/></svg></button>';
        mainEl.appendChild(body); mainEl.appendChild(note); mainEl.appendChild(form);

        var name = u.first ? ', ' + u.first : '';
        addBot(body, 'Hello' + name + '! \uD83D\uDC4B\nHow can I help you today?');
        loadHist().then(function (hist) {
        if (!hist.length) {
            var sg = el('div', 'fa-sugg');
            ['What are the visiting hours?', 'Which doctor should I see?', 'Book me an appointment', 'Show my latest lab results'].forEach(function (t) {
                var b = el('button'); b.type = 'button'; b.textContent = t;
                b.addEventListener('click', function () { sg.remove(); send(u, body, t); });
                sg.appendChild(b);
            });
            body.appendChild(sg);
        } else {
            hist.forEach(function (m) { m.role === 'user' ? addMe(body, m.content) : addBot(body, m.content); });
        }
        body.scrollTop = body.scrollHeight;
        });

        form.addEventListener('submit', function (e) {
            e.preventDefault();
            var inp = form.querySelector('input'); var t = inp.value.trim();
            if (!t || busy) return; inp.value = '';
            var sg = body.querySelector('.fa-sugg'); if (sg) sg.remove();
            send(u, body, t);
        });
    }

    function addMe(body, text) {
        var r = el('div', 'fa-row me'); var b = el('div', 'fa-b'); b.textContent = text; r.appendChild(b); body.appendChild(r); body.scrollTop = body.scrollHeight; return b;
    }
    function addBot(body, text, cls) {
        var r = el('div', 'fa-row');
        r.innerHTML = '<div class="fa-av"><img src="' + IMG + 'avatar.png" alt=""></div>';
        var b = el('div', 'fa-b' + (cls ? ' ' + cls : '')); fmt(b, text); r.appendChild(b); body.appendChild(r); body.scrollTop = body.scrollHeight; return b;
    }

    /* Safe formatting: only **bold** and '- ' lists, built with text nodes (no HTML from the server is ever inserted). */
    function fmt(box, text) {
        box.textContent = '';
        var list = null;
        String(text).split('\n').forEach(function (line) {
            var m = /^\s*[-*\u2022]\s+(.*)$/.exec(line), host;
            if (m) { if (!list) { list = el('ul', 'fa-ul'); box.appendChild(list); } host = el('li'); list.appendChild(host); line = m[1]; }
            else { list = null; host = el('div', 'fa-ln'); box.appendChild(host); }
            line.split(/\*\*(.+?)\*\*/).forEach(function (part, i) {
                if (!part) return;
                if (i % 2) { var s = el('strong'); s.textContent = part; host.appendChild(s); } else host.appendChild(document.createTextNode(part));
            });
        });
    }

    /* Confirm card: the assistant only PREPARES a change; this button sends it to the normal booking route. */
    function addAction(body, a) {
        var card = el('div', 'fa-act');
        var lab = el('div', 'fa-act-t'); lab.textContent = a.label; card.appendChild(lab);
        var yes = el('button', 'pri'); yes.type = 'button'; yes.textContent = 'Confirm';
        var no = el('button'); no.type = 'button'; no.textContent = 'Not now';
        var acts = el('div', 'acts'); acts.appendChild(yes); acts.appendChild(no); card.appendChild(acts);
        body.appendChild(card); body.scrollTop = body.scrollHeight;
        function done(text, ok) {
            card.remove(); addBot(body, text, ok ? '' : 'err');
            fetch('/api/chat/result', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: text }) }).catch(function () {});
        }
        no.addEventListener('click', function () { done('Okay, I did not change anything.', true); });
        yes.addEventListener('click', function () {
            yes.disabled = no.disabled = true;
            var opt = { method: a.method, credentials: 'same-origin' };
            if (a.body) { opt.headers = { 'Content-Type': 'application/json' }; opt.body = JSON.stringify(a.body); }
            fetch(a.url, opt).then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok && j.ok !== false, j: j }; }); })
                .then(function (res) {
                    if (res.ok) done('\u2705 Done: ' + a.label + (res.j.booking ? ' (visit ' + res.j.booking.id + ')' : '') + '.', true);
                    else done('I could not do that: ' + (res.j.error || 'please try again') + '.', false);
                }).catch(function () { done('I could not reach the server. Nothing was changed.', false); });
        });
    }

    /* ---------- talking ---------- */
    function setSpeaking(on) { root.classList.toggle('speaking', on); }

    function speakOut(text, done) {
        if (!canSpeak || !voiceOn()) { done(); return; }
        try {
            speechSynthesis.cancel();
            var u = new SpeechSynthesisUtterance(text.replace(/[\u{1F300}-\u{1FAFF}\u2600-\u27BF]/gu, ''));
            u.rate = 1.02; u.onend = u.onerror = done; speechSynthesis.speak(u);
        } catch (e) { done(); }
    }

    function reveal(bubble, full, body, finished) {
        var i = 0, n = full.length; setSpeaking(true);
        clearInterval(typer);
        typer = setInterval(function () {
            i = Math.min(n, i + 2); bubble.textContent = full.slice(0, i); body.scrollTop = body.scrollHeight;
            if (i >= n) {
                clearInterval(typer);
                // keep animating while the voice is still talking
                speakOut(full, function () { setSpeaking(false); finished(); });
            }
        }, 22);
    }

    /* ---------- sending ---------- */
    function send(u, body, text) {
        addMe(body, text);
        busy = true; stopSpeaking(); setSpeaking(false); root.classList.add('thinking');
        var row = el('div', 'fa-row', '<div class="fa-av"><img src="' + IMG + 'avatar.png" alt=""></div>');
        var t = el('div', 'fa-b', '<span class="fa-typing"><i></i><i></i><i></i></span>'); row.appendChild(t); body.appendChild(row); body.scrollTop = body.scrollHeight;
        var btn = root.querySelector('.fa-send'); if (btn) btn.disabled = true;

        function end() { busy = false; root.classList.remove('thinking'); if (btn) btn.disabled = false; var i = root.querySelector('#fa-in'); if (i) i.focus(); }
        function fail(msg) { row.remove(); addBot(body, msg, 'err'); end(); }

        fetch('/api/chat', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: text })
        }).then(function (r) {
            return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, j: j }; });
        }).then(function (res) {
            if (!res.ok || !res.j.reply) { fail(res.j.error || 'Sorry, I could not answer that right now. Please try again.'); return; }
            root.classList.remove('thinking');
            var reply = String(res.j.reply);
            t.textContent = '';
            reveal(t, reply, body, function () {
                fmt(t, reply);
                (res.j.actions || []).forEach(function (a) { addAction(body, a); });
                end();
            });
        }).catch(function () { fail('I can\u2019t reach the server. Please check that the app is running and try again.'); });
    }

    /* ---------- first-visit hello bubble, and reopen after page change ---------- */
    if (store(KEY_OPEN) === '1') { open(); }
    else if (!store(KEY_TIP)) {
        setTimeout(function () {
            if (root.classList.contains('open')) return;
            tip.hidden = false; store(KEY_TIP, '1');
            setTimeout(function () { tip.hidden = true; }, 7000);
        }, 2500);
    }
})();
