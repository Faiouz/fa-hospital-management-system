/* Language switch: English (default) / Arabic (right-to-left) / Chinese.

   Loaded in the <head> of EVERY page by main.py (after_request "add_i18n"), so no HTML file has to be edited.
   For Arabic or Chinese this file loads the matching dictionary itself (static/i18n-ar.js or static/i18n-zh.js);
   English loads nothing extra.

   What it does
   1. before the first paint it sets lang / dir on <html>. Arabic: dir="rtl", Bootstrap's RTL build and static/rtl.css.
      Chinese: a Chinese font stack;
   2. when the page is ready it translates every visible English text, placeholder, title and label with the dictionary,
      and keeps watching: text that scripts add later (server messages, lists, chat) is translated as it appears;
   3. it adds a small language picker next to the dark-mode button. The choice is kept in this browser under "hms_lang"
      (the key must NOT start with "fa_": auth.js deletes every "fa_" key).

   English is the "source" language: with English selected nothing on the page changes except the picker.
   Text that is not in the dictionary stays English, so nothing can break.
   To find what is still missing open any page with  ?i18n_debug  and look at the browser console. */
(function () {
    var KEY = 'hms_lang';
    var LANGS = { en: 'English', ar: 'العربية', zh: '中文' };
    var root = document.documentElement;

    function saved() { try { var v = localStorage.getItem(KEY); return LANGS[v] ? v : null; } catch (e) { return null; } }
    function guess() {
        var n = (navigator.language || '').toLowerCase();
        return n.indexOf('ar') === 0 ? 'ar' : n.indexOf('zh') === 0 ? 'zh' : 'en';
    }
    var lang = saved() || guess();
    var AR = lang === 'ar', TRANSLATED = lang !== 'en';

    var script = document.currentScript;
    var base = script && script.src ? script.src.replace(/[^\/]*(\?.*)?$/, '') : 'static/';

    var API = window.HMS_I18N = { lang: lang, dir: AR ? 'rtl' : 'ltr', missing: {} };
    var DEBUG = /[?&]i18n_debug\b/.test(location.search);

    root.setAttribute('lang', lang);
    root.setAttribute('dir', API.dir);

    /* ---------- the language picker (all languages) ---------- */
    var css = document.createElement('style');
    css.textContent =
        '.lang-toggle{position:fixed;left:68px;bottom:16px;z-index:900;height:44px;padding:0 10px;border-radius:22px;cursor:pointer;' +
        'font:600 14px/1 system-ui,"Segoe UI",Tahoma,Arial,sans-serif;appearance:none;-webkit-appearance:none;text-align:center;' +
        'background:var(--surface,#fff);color:var(--accent-text,#0f5a2e);border:1px solid var(--line,#d9e2db);box-shadow:0 6px 18px rgba(11,15,12,.18)}' +
        '.lang-toggle:hover{border-color:var(--sage,#17803f)}' +
        '.lang-toggle:focus-visible{outline:3px solid var(--sage,#17803f);outline-offset:3px}' +
        '.lang-toggle option{font-weight:400}' +
        'html[dir="rtl"] .lang-toggle{left:auto;right:68px}' +
        '@media print{.lang-toggle{display:none!important}}' +
        '@media (max-width:640px){.lang-toggle{height:38px;left:58px;bottom:10px;font-size:13px}' +
        'html[dir="rtl"] .lang-toggle{left:auto;right:58px}body:has(.savebar:not([hidden])) .lang-toggle{display:none}}' +
        'html[lang="zh"] body,html[lang="zh"] button,html[lang="zh"] input,html[lang="zh"] select,html[lang="zh"] textarea{' +
        'font-family:"PingFang SC","Microsoft YaHei","Noto Sans SC","Hiragino Sans GB","WenQuanYi Micro Hei",system-ui,sans-serif}' +
        (TRANSLATED ? 'html.i18n-pending body{opacity:0}' : '');
    document.head.appendChild(css);
    if (TRANSLATED) root.classList.add('i18n-pending');

    function addButton() {
        if (document.getElementById('langToggle')) return;
        var s = document.createElement('select');
        s.id = 'langToggle'; s.className = 'lang-toggle';
        s.setAttribute('data-no-i18n', '');
        s.setAttribute('aria-label', 'Language / اللغة / 语言');
        s.title = 'Language / اللغة / 语言';
        Object.keys(LANGS).forEach(function (code) {
            var o = document.createElement('option');
            o.value = code; o.textContent = LANGS[code]; o.setAttribute('lang', code);
            if (code === lang) o.selected = true;
            s.appendChild(o);
        });
        s.addEventListener('change', function () {
            try { localStorage.setItem(KEY, s.value); } catch (e) { /* private mode: lasts until the tab closes */ }
            location.reload();          /* simplest and safest: every page, script and chart starts fresh in the new language */
        });
        document.body.appendChild(s);
    }

    if (!TRANSLATED) {                   /* English: only the picker */
        API.t = function (s) { return s; };
        if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', addButton); else addButton();
        return;
    }

    /* ---------- load the dictionary of this language (runs right after this file, before the page is ready) ---------- */
    if (document.readyState === 'loading') document.write('<script src="' + base + 'i18n-' + lang + '.js"><\/script>');
    var UP = lang.toUpperCase();                         /* HMS_AR / HMS_ZH, and HMS_AR_PATTERNS / HMS_ZH_PATTERNS */

    /* ---------- layout ---------- */
    if (AR) {
        [].forEach.call(document.querySelectorAll('link[rel="stylesheet"]'), function (l) {
            var h = l.getAttribute('href') || '';
            if (/bootstrap\.min\.css(\?|$)/.test(h)) l.setAttribute('href', h.replace('bootstrap.min.css', 'bootstrap.rtl.min.css'));
        });
        var rtl = document.createElement('link');
        rtl.rel = 'stylesheet'; rtl.href = base + 'rtl.css';
        document.head.appendChild(rtl);                  /* last stylesheet, so its rules win */
    }

    /* dates and numbers: month and day names in this language, but the same Western digits the rest of the app uses */
    var LOCALE = AR ? 'ar-u-nu-latn' : 'zh-CN';
    function fixLocale(loc) { return (!loc || loc === 'en-GB' || loc === 'en-US' || loc === 'en') ? LOCALE : loc; }
    ['toLocaleDateString', 'toLocaleTimeString', 'toLocaleString'].forEach(function (m) {
        var orig = Date.prototype[m];
        Date.prototype[m] = function (loc, opt) { return orig.call(this, fixLocale(loc), opt); };
    });
    var numOrig = Number.prototype.toLocaleString;
    Number.prototype.toLocaleString = function (loc, opt) { return numOrig.call(this, fixLocale(loc), opt); };

    /* ---------- translating ---------- */
    var ATTRS = ['placeholder', 'title', 'aria-label', 'alt'];
    var SKIP = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1, NOSCRIPT: 1, CODE: 1, PRE: 1, SELECT: 0 };
    var JOIN = lang === 'zh' ? '' : ' ';                 /* Chinese sentences are written without spaces */
    var cache = Object.create(null);

    function norm(s) { return s.replace(/\s+/g, ' ').trim(); }
    function dict() { return window['HMS_' + UP] || {}; }

    function one(k) {                      /* exact text, then patterns; returns a string or null */
        var D = dict();
        if (Object.prototype.hasOwnProperty.call(D, k)) return D[k];
        var P = window['HMS_' + UP + '_PATTERNS'] || [];
        for (var i = 0; i < P.length; i++) {
            var m = P[i][0].exec(k);
            if (m) { var r = P[i][1](m, tr); if (r) return r; }
        }
        return null;
    }
    function tr(s) {                       /* translate a whole text, or return null if any part is unknown */
        var k = norm(s);
        if (!k || !/[A-Za-z]/.test(k)) return null;
        if (k in cache) return cache[k];
        var out = one(k);
        if (out === null && /[.!?] /.test(k)) {          /* several sentences: translate each, but only if all are known */
            var parts = k.split(/(?<=[.!?])\s+/), res = [];
            for (var i = 0; i < parts.length; i++) { var t = one(parts[i]); if (t === null) { res = null; break; } res.push(t); }
            if (res) out = res.join(JOIN);
        }
        if (out === null && DEBUG) API.missing[k] = 1;
        if (out !== null || !DICT_LATE) cache[k] = out;
        return out;
    }
    var DICT_LATE = false;                 /* true until the dictionary file is known to be loaded: do not cache misses */
    API.tr = tr;
    API.t = function (s) { var r = tr(String(s)); return r === null ? s : r; };

    function textNode(n) {
        var v = n.nodeValue;
        if (!v || !/[A-Za-z]/.test(v)) return;
        var out = tr(v);
        if (out === null) return;
        var lead = v.match(/^\s*/)[0], trail = v.match(/\s*$/)[0];
        n.nodeValue = lead + out + trail;
    }
    function skipped(el) {
        for (; el && el.nodeType === 1; el = el.parentNode) {
            if (SKIP[el.tagName] || el.hasAttribute('data-no-i18n')) return true;
            if (el.classList && el.classList.contains('fa-row') && el.classList.contains('me')) return true;   /* what the person typed in the chat */
        }
        return false;
    }
    function elementAttrs(el) {
        if (el.nodeType !== 1 || SKIP[el.tagName] || el.hasAttribute('data-no-i18n')) return;
        ATTRS.forEach(function (a) {
            var v = el.getAttribute(a);
            if (v && /[A-Za-z]/.test(v)) { var o = tr(v); if (o !== null) el.setAttribute(a, o); }
        });
        if (el.tagName === 'INPUT' && /^(submit|button|reset)$/.test(el.type) && el.value) {
            var o2 = tr(el.value); if (o2 !== null) el.value = o2;
        }
    }
    function tree(node) {
        if (!node) return;
        if (node.nodeType === 3) { if (!skipped(node.parentNode)) textNode(node); return; }
        if (node.nodeType !== 1 || skipped(node)) return;
        elementAttrs(node);
        var w = document.createTreeWalker(node, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, null), n;
        while ((n = w.nextNode())) {
            if (n.nodeType === 3) { if (!skipped(n.parentNode)) textNode(n); }
            else elementAttrs(n);
        }
    }
    function title() {                     /* "Doctors - FA Hospital" -> each part translated */
        var t = document.title; if (!t) return;
        var parts = t.split(' - '), changed = false;
        parts = parts.map(function (p) { var o = tr(p); if (o !== null) { changed = true; return o; } return p; });
        if (changed) document.title = parts.join(' - ');
    }

    function start() {
        addButton();
        var waited = 0;
        (function go() {                  /* normally the dictionary is already there; if the file is still arriving, wait for it (3 s at most) */
            if (!window['HMS_' + UP] && waited < 3000) { waited += 25; setTimeout(go, 25); return; }
            run();
        })();
    }
    function run() {
        tree(document.body);
        title();
        root.classList.remove('i18n-pending');
        new MutationObserver(function (list) {
            list.forEach(function (r) {
                if (r.type === 'childList') [].forEach.call(r.addedNodes, tree);
                else if (r.type === 'characterData') { if (!skipped(r.target.parentNode)) textNode(r.target); }
                else if (r.type === 'attributes') elementAttrs(r.target);
            });
        }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS.concat('value') });
        if (DEBUG) setTimeout(function () {
            var keys = Object.keys(API.missing);
            console.info('[i18n] ' + keys.length + ' English texts without a translation (' + lang + '):'); keys.forEach(function (k) { console.info('  ' + k); });
        }, 2500);
    }
    setTimeout(function () { root.classList.remove('i18n-pending'); }, 1500);      /* never leave the page hidden */
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
