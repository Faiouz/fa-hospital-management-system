/* ==========================================================
   Safe editing, shared by the patient and staff edit pages.

   - Every field that differs from the saved record is marked "Edited" and has an Undo.
   - A bar appears with the number of unsaved changes: Discard, or Review and save.
   - Review lists each change as "before -> after", so a slip is caught before it is saved.
   - Leaving the page with unsaved changes asks first.

   Each field: { key, label, el, read(), write(value), fmt(value) }  (read returns a string)
   ========================================================== */
(function () {
    var HMS = window.HMS = window.HMS || {};

    function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

    HMS.editor = function (o) {
        var base = {}, fields = o.fields;

        function snap() { fields.forEach(function (f) { base[f.key] = f.read(); }); }
        function diff() {
            return fields.filter(function (f) { return f.read() !== base[f.key]; }).map(function (f) {
                var fmt = f.fmt || function (v) { return v; };
                return { key: f.key, label: f.label, from: fmt(base[f.key]), to: fmt(f.read()) };
            });
        }
        function plain(v) { return v === '' ? '<span class="none">(empty)</span>' : esc(v); }

        function refresh() {
            var changed = {};
            diff().forEach(function (d) { changed[d.key] = 1; });
            fields.forEach(function (f) {
                var wrap = f.el.closest('.field');
                if (wrap) wrap.classList.toggle('edited', !!changed[f.key]);
            });
            var n = Object.keys(changed).length;
            o.bar.hidden = n === 0;
            o.barText.textContent = n === 1 ? '1 unsaved change' : n + ' unsaved changes';
            if (o.onChange) o.onChange(n);
        }

        /* An Undo button inside each field */
        fields.forEach(function (f) {
            var wrap = f.el.closest('.field');
            if (!wrap) return;
            var b = document.createElement('button');
            b.type = 'button'; b.className = 'undo'; b.textContent = 'Undo';
            b.setAttribute('aria-label', 'Undo changes to ' + f.label);
            b.addEventListener('click', function () {
                f.write(base[f.key]);
                if (o.clearError) o.clearError(f);
                refresh();
            });
            wrap.insertBefore(b, wrap.firstChild);
        });

        o.form.addEventListener('input', refresh);
        o.form.addEventListener('change', refresh);

        o.discard.addEventListener('click', function () {
            fields.forEach(function (f) { f.write(base[f.key]); if (o.clearError) o.clearError(f); });
            refresh();
            if (o.onDiscard) o.onDiscard();
        });

        function openDlg() {
            var d = diff();
            o.list.innerHTML = d.map(function (x) {
                return '<li><span class="lbl">' + esc(x.label) + '</span><span class="was">' + plain(x.from) + '</span>' +
                       '<span class="arrow" aria-hidden="true">&rarr;</span><span class="now">' + plain(x.to) + '</span></li>';
            }).join('');
            if (o.dialog.showModal) o.dialog.showModal(); else o.dialog.setAttribute('open', '');
        }
        function closeDlg() { if (o.dialog.close) o.dialog.close(); else o.dialog.removeAttribute('open'); }

        function review() {
            if (!diff().length) return;
            if (o.validate && !o.validate()) return;
            openDlg();
        }
        o.review.addEventListener('click', review);
        o.form.addEventListener('submit', function (e) { e.preventDefault(); review(); });
        o.back.addEventListener('click', closeDlg);
        o.confirm.addEventListener('click', function () {
            var d = diff();
            closeDlg();
            o.commit(d);
            snap(); refresh();
        });

        window.addEventListener('beforeunload', function (e) {
            if (diff().length) { e.preventDefault(); e.returnValue = ''; }
        });

        snap(); refresh();
        return { refresh: refresh, snap: snap, diff: diff };
    };

    /* "6 Nov 2026, 03:10" */
    HMS.when = function (iso) {
        var d = new Date(iso);
        return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) + ', ' +
               d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
    };
    HMS.niceDate = function (iso) {
        return iso ? new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '';
    };
})();
