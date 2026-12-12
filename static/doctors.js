/* ==========================================================
   Doctor directory for patients (and reception): who works here,
   what they treat, when they are free. One place, used by
   patient.html, doctors.html, doctor-details.html and appointments.html.

   Photos: each doctor is drawn as an illustrated portrait until a real
   photo is added. To use a real photo, put the file in static/photos/doctors/
   and set  photo: 'static/photos/doctors/dr-lin.jpg'  on that doctor below.
   The ratings and review counts are demo numbers for the prototype.
   ========================================================== */
(function () {
    var HMS = window.HMS = window.HMS || {};

    /* The doctors themselves (name, specialty, room, years, working hours, leave) come from the database through
       HMS.flow.staff. This list only holds the extra profile text and the drawn portrait for the demo doctors,
       found by staff code. A doctor the Admin adds later gets the plain defaults below. */
    var DOCTORS = [
        { id: 'DOC-001', name: 'Dr. Amina Lin', specialty: 'General medicine', title: 'Family doctor',
          qualifications: 'MBBS, MD General medicine', years: 14, languages: ['English', 'Mandarin'], room: 'Room 2',
          rating: 4.9, reviews: 212, days: [1, 2, 3, 4, 5],
          bio: 'Amina looks after the whole family, from check-ups and vaccinations to long-term conditions. She takes time to listen and explains every plan in plain words.',
          care: ['Health check-ups', 'Fever and flu', 'Diabetes care', 'High blood pressure', 'Vaccinations'],
          look: { skin: '#ecc39b', hair: '#1d1a18', style: 'long', scrub: '#17803f', bg: ['#dff1e5', '#bfe0cb'] } },
        { id: 'DOC-002', name: 'Dr. Daniel Okafor', specialty: 'Cardiology', title: 'Heart specialist',
          qualifications: 'MBBS, MD Cardiology, FESC', years: 18, languages: ['English', 'Igbo'], room: 'Room 4',
          rating: 4.8, reviews: 168, days: [1, 2, 3, 4],
          bio: 'Daniel treats heart and circulation problems and focuses on prevention. He is known for calm, clear explanations of test results.',
          care: ['Chest pain', 'High blood pressure', 'Heart rhythm problems', 'Cholesterol', 'Heart check-ups'],
          look: { skin: '#6f4528', hair: '#141211', style: 'short', beard: true, scrub: '#264a7a', bg: ['#e2eaf6', '#c5d4ec'] } },
        { id: 'DOC-008', name: 'Dr. Sofia Martins', specialty: 'Paediatrics', title: "Children's doctor",
          qualifications: 'MBBS, DCH, MRCPCH', years: 11, languages: ['English', 'Portuguese', 'Spanish'], room: 'Room 1',
          rating: 4.9, reviews: 241, days: [1, 2, 3, 4, 5, 6],
          bio: 'Sofia cares for babies, children and teenagers. Her room is set up to put young patients at ease, and parents are always part of the conversation.',
          care: ['Child check-ups', 'Childhood vaccinations', 'Coughs and fevers', 'Growth and development', 'Allergies in children'],
          look: { skin: '#e0b087', hair: '#4a2f22', style: 'bun', scrub: '#1b8a99', bg: ['#fdf0d9', '#f6dcae'] } },
        { id: 'DOC-009', name: 'Dr. Karim Haddad', specialty: 'Dermatology', title: 'Skin specialist',
          qualifications: 'MBBS, MD Dermatology', years: 9, languages: ['English', 'Arabic', 'French'], room: 'Room 5',
          rating: 4.7, reviews: 133, days: [2, 3, 4, 5, 6],
          bio: 'Karim diagnoses and treats conditions of the skin, hair and nails, from acne and eczema to checking moles.',
          care: ['Acne', 'Eczema and rashes', 'Mole checks', 'Hair loss', 'Allergic skin reactions'],
          look: { skin: '#c98f5f', hair: '#1d1a18', style: 'short', beard: true, glasses: true, scrub: '#6a4c93', bg: ['#f1e6f6', '#dfc9ea'] } },
        { id: 'DOC-010', name: 'Dr. Priyanka Menon', specialty: 'Obstetrics and gynaecology', title: "Women's health",
          qualifications: 'MBBS, MS Obstetrics and gynaecology', years: 15, languages: ['English', 'Hindi', 'Malayalam'], room: 'Room 3',
          rating: 4.9, reviews: 187, days: [1, 3, 4, 5],
          bio: 'Priyanka supports women at every stage: pregnancy care, family planning and gynaecological health, with respect for each patient\'s privacy.',
          care: ['Pregnancy care', 'Family planning', 'Menstrual problems', 'Menopause', 'Women\'s health checks'],
          look: { skin: '#b97a4b', hair: '#161312', style: 'long', scrub: '#a23b5f', bg: ['#fce6e4', '#f4c9c4'] } },
        { id: 'DOC-011', name: 'Dr. James Whitfield', specialty: 'Orthopaedics', title: 'Bone and joint specialist',
          qualifications: 'MBBS, MS Orthopaedics', years: 20, languages: ['English'], room: 'Room 6',
          rating: 4.6, reviews: 96, days: [1, 2, 3, 4, 5],
          bio: 'James treats injuries and conditions of the bones, joints and muscles, and helps patients get moving again with and without surgery.',
          care: ['Back and neck pain', 'Sports injuries', 'Fractures', 'Joint pain and arthritis', 'Knee and hip problems'],
          look: { skin: '#f1cfb0', hair: '#a3a3a3', style: 'short', glasses: true, scrub: '#546e7a', bg: ['#e8ecee', '#cfd8dc'] } }
    ];

    var TIMES = ['09:00', '09:30', '10:00', '10:30', '11:00', '11:30', '14:00', '14:30'];
    var DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    var DAYS_LONG = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

    function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
    function shade(hex, k) {            // darken (k<0) or lighten (k>0) a #rrggbb colour
        var n = parseInt(hex.slice(1), 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
        function f(v) { return Math.max(0, Math.min(255, Math.round(v + (k < 0 ? v * k : (255 - v) * k)))); }
        return '#' + ((1 << 24) + (f(r) << 16) + (f(g) << 8) + f(b)).toString(16).slice(1);
    }
    function isoOffset(n) {
        var t = new Date(HMS.today() + 'T12:00:00'); t.setDate(t.getDate() + n);
        return t.getFullYear() + '-' + ('0' + (t.getMonth() + 1)).slice(-2) + '-' + ('0' + t.getDate()).slice(-2);
    }
    function dayIndex(iso) { return new Date(iso + 'T12:00:00').getDay(); }

    /* ---- Portrait ---- */
    var uid = 0;
    function avatar(d, wide) {
        var L = d.look, id = 'g' + (++uid), skin = L.skin, skin2 = shade(skin, -0.14), hair = L.hair;
        var s = '<svg viewBox="0 0 160 160" preserveAspectRatio="xMidYMax slice" role="img" aria-label="Portrait of ' + esc(d.name) + '">' +
            '<defs><linearGradient id="' + id + '" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="' + L.bg[0] + '"/><stop offset="1" stop-color="' + L.bg[1] + '"/></linearGradient></defs>' +
            '<rect width="160" height="160" fill="url(#' + id + ')"/>' +
            '<circle cx="128" cy="30" r="46" fill="#fff" opacity=".28"/>' +
            (wide ? '<g transform="translate(80,160) scale(.74) translate(-80,-160)">' : '<g>');
        if (L.style === 'long') s += '<path d="M50 72C45 40 64 28 80 28C98 28 115 40 110 72L116 124L44 124Z" fill="' + hair + '"/>';
        // body: coat, scrubs, stethoscope
        s += '<path d="M14 170C14 128 44 114 80 114C116 114 146 128 146 170Z" fill="#ffffff"/>' +
             '<path d="M14 170C14 128 44 114 80 114C116 114 146 128 146 170Z" fill="none" stroke="#cfd8d2" stroke-width="1.5"/>' +
             '<path d="M62 115L80 144L98 115Z" fill="' + L.scrub + '"/>' +
             '<path d="M62 115L50 126L68 156L80 144ZM98 115L110 126L92 156L80 144Z" fill="#f2f5f3" stroke="#cfd8d2" stroke-width="1.2"/>' +
             '<path d="M64 119C58 138 68 150 80 150C92 150 102 138 96 119" fill="none" stroke="#3f4d45" stroke-width="2.6" stroke-linecap="round"/>' +
             '<circle cx="80" cy="152" r="4.2" fill="#9aa8a0" stroke="#3f4d45" stroke-width="1.6"/>';
        // neck and head
        s += '<rect x="68" y="92" width="24" height="26" rx="8" fill="' + skin2 + '"/>' +
             '<circle cx="52.5" cy="76" r="5" fill="' + skin + '"/><circle cx="107.5" cy="76" r="5" fill="' + skin + '"/>' +
             '<ellipse cx="80" cy="72" rx="27" ry="31" fill="' + skin + '"/>';
        if (L.beard) s += '<path d="M54 76C54 104 68 109 80 109C92 109 106 104 106 76C101 93 92 97 80 97C68 97 59 93 54 76Z" fill="' + hair + '"/>';
        // hair on top
        if (L.style === 'short' || L.style === 'long') {
            s += '<path d="M52 70C49 42 64 33 80 33C97 33 111 43 108 70C103 58 96 51 80 51C64 51 57 58 52 70Z" fill="' + hair + '"/>';
        } else if (L.style === 'bun') {
            s += '<path d="M52 70C49 42 64 33 80 33C97 33 111 43 108 70C103 58 96 51 80 51C64 51 57 58 52 70Z" fill="' + hair + '"/>' +
                 '<circle cx="80" cy="28" r="12" fill="' + hair + '"/>';
        }
        // face
        s += '<circle cx="70" cy="74" r="2.7" fill="#241d19"/><circle cx="90" cy="74" r="2.7" fill="#241d19"/>' +
             '<path d="M63 67Q70 63 77 66M83 66Q90 63 97 67" fill="none" stroke="' + shade(hair, -0.1) + '" stroke-width="2.2" stroke-linecap="round"/>' +
             '<path d="M80 76L77.5 85Q80 87 83 85" fill="none" stroke="' + skin2 + '" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>' +
             '<path d="M71 91Q80 98 89 91" fill="none" stroke="' + (L.beard ? '#f2d9cf' : '#9b4f44') + '" stroke-width="2.2" stroke-linecap="round"/>';
        if (L.glasses) s += '<g fill="none" stroke="#2c3430" stroke-width="2"><circle cx="70" cy="74" r="9"/><circle cx="90" cy="74" r="9"/><path d="M79 74H81"/></g>';
        return s + '</g></svg>';
    }
    /* The portrait, or the real photo when the doctor has one. */
    function photo(d, extra) {
        return '<span class="dphoto ' + (extra || '') + '">' + (d.photo
            ? '<img src="' + esc(d.photo) + '" alt="Photo of ' + esc(d.name) + '">'
            : avatar(d)) + '</span>';
    }
    function stars(r) {
        var full = Math.round(r), out = '';
        for (var i = 0; i < 5; i++) out += '<span class="' + (i < full ? 'on' : 'off') + '"><i data-i="star-fill"></i></span>';
        return '<span class="stars" aria-label="' + r.toFixed(1) + ' out of 5">' + out + '</span>';
    }

    /* Stars and number, or a plain note for a doctor with no reviews yet. */
    function rate(d) {
        if (!d.reviews) return '<span class="rate"><span class="muted">New, no reviews yet</span></span>';
        return '<span class="rate">' + stars(d.rating) + '<strong>' + d.rating.toFixed(1) + '</strong><span class="muted">(' + d.reviews + ' reviews)</span></span>';
    }

    /* ---- Who is available ---- */
    var DEFAULTS = { title: 'Doctor', qualifications: 'Not added yet', languages: ['English'], rating: 0, reviews: 0, care: [],
                     bio: 'This doctor has not added a profile text yet.',
                     look: { skin: '#d9b08c', hair: '#2a2420', style: 'short', scrub: '#17803f', bg: ['#e4eee8', '#cfe0d5'] } };
    var memoRaw = null, memoList = null;

    function extrasFor(id) { return DOCTORS.filter(function (x) { return x.id === id; })[0] || null; }
    function staffEntry(id) {
        try { return HMS.flow.staff.load().filter(function (x) { return x.id === id; })[0] || null; } catch (e) { return null; }
    }
    /* Server weekday 1 to 7 (Monday to Sunday) -> JavaScript day 0 to 6 (Sunday to Saturday). */
    function workDays(schedule) {
        var out = [];
        (schedule || []).forEach(function (b) { var j = b.day % 7; if (out.indexOf(j) < 0) out.push(j); });
        return out.sort(function (a, b) { return (a || 7) - (b || 7); });
    }
    function build(s) {
        var x = extrasFor(s.id) || {}, d = {};
        Object.keys(DEFAULTS).forEach(function (k) { d[k] = x[k] !== undefined ? x[k] : DEFAULTS[k]; });
        if (x.photo) d.photo = x.photo;
        if (x.beard !== undefined) d.beard = x.beard;
        d.id = s.id; d.name = s.name;
        d.specialty = s.specialty || x.specialty || 'General medicine';
        d.room = s.room || x.room || 'Room not set';
        d.years = s.years != null ? s.years : (x.years || 0);
        d.schedule = s.schedule || [];
        d.days = s.schedule ? workDays(s.schedule) : (x.days || []);
        d.leave = s.leave || [];
        d.onLeave = false;
        try { d.onLeave = !!HMS.flow.onLeave(s); } catch (e) {}
        return d;
    }
    /* The active doctors. Until the staff list has been loaded once, the demo doctors are shown. */
    function list() {
        var raw = '';
        try { raw = sessionStorage.getItem('fa_staff_db') || ''; } catch (e) {}
        if (memoList && raw === memoRaw) return memoList;
        var staff = [];
        try { staff = HMS.flow.staff.load().filter(function (x) { return x.role === 'Doctor' && x.on !== false; }); } catch (e) {}
        memoRaw = raw;
        memoList = staff.length ? staff.map(build)
            : DOCTORS.map(function (x) { return build({ id: x.id, name: x.name, specialty: x.specialty, room: x.room, years: x.years }); });
        return memoList;
    }
    function byId(id) { return list().filter(function (d) { return d.id === id; })[0] || null; }
    function byName(n) { return list().filter(function (d) { return d.name === n; })[0] || null; }

    /* ---- Times ---- */
    function worksOn(d, iso) { return d.days.indexOf(dayIndex(iso)) > -1; }
    function nowTime() { var t = new Date(); return ('0' + t.getHours()).slice(-2) + ':' + ('0' + t.getMinutes()).slice(-2); }
    /* True when the doctor is on leave on this day (the dates come from the server with the staff list). */
    function awayOn(d, iso) {
        return !!(d && (d.leave || []).some(function (l) { return l.from <= iso && iso <= l.to; }));
    }
    /* The appointment times of one doctor on one day: every 30 minutes inside the working hours from the database. */
    function timesFor(d, iso) {
        if (!d || !d.schedule || !d.schedule.length) return d && d.schedule ? [] : TIMES;
        var day = dayIndex(iso), out = [];
        function mins(t) { return parseInt(t.slice(0, 2), 10) * 60 + parseInt(t.slice(3, 5), 10); }
        d.schedule.forEach(function (b) {
            if (b.day % 7 !== day) return;
            for (var m = mins(b.start); m < mins(b.end); m += 30) out.push(('0' + Math.floor(m / 60)).slice(-2) + ':' + ('0' + (m % 60)).slice(-2));
        });
        return out.sort();
    }
    /* free | taken | past | off */
    function slotState(name, iso, time) {
        var d = byName(name);
        if (d && (!worksOn(d, iso) || awayOn(d, iso))) return 'off';
        if (iso === HMS.today() && time <= nowTime()) return 'past';
        if (HMS.bookings.taken(name, iso, time)) return 'taken';      // only real bookings from the database
        return 'free';
    }
    function nextFree(d, count) {
        var out = [];
        for (var n = 0; n < 30 && out.length < count; n++) {
            var iso = isoOffset(n);
            if (!worksOn(d, iso)) continue;
            var times = timesFor(d, iso);
            for (var i = 0; i < times.length && out.length < count; i++) if (slotState(d.name, iso, times[i]) === 'free') out.push({ date: iso, time: times[i] });
        }
        return out;
    }
    function dayLabel(iso) {
        var diff = Math.round((new Date(iso + 'T12:00:00') - new Date(HMS.today() + 'T12:00:00')) / 86400000);
        if (diff === 0) return 'Today';
        if (diff === 1) return 'Tomorrow';
        return new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
    }
    function workingDays(d) {
        // "Mon to Fri" when the days run in a row, otherwise a list
        var a = d.days, run = a.every(function (x, i) { return i === 0 || x === a[i - 1] + 1; });
        return run && a.length > 2 ? DAYS[a[0]] + ' to ' + DAYS[a[a.length - 1]] : a.map(function (x) { return DAYS[x]; }).join(', ');
    }

    /* One doctor card, used by the directory and the patient home. */
    function card(d, next, top) {
        var nextTxt = d.onLeave ? '<span class="muted">Not taking bookings right now</span>'
            : next ? 'Next free: <strong>' + dayLabel(next.date) + ', ' + next.time + '</strong>' : '<span class="muted">No free times in the next month</span>';
        var tag = d.onLeave ? '<span class="chip warn dc-tag">On leave</span>' : (top && d.reviews ? '<span class="chip ok dc-tag">Top rated</span>' : '');
        return '<article class="dc' + (d.onLeave ? ' away' : '') + '">' + tag +
            '<a class="dc-photo dphoto" href="doctor-details.html?id=' + d.id + '" aria-label="View ' + esc(d.name) + '">' + (d.photo ? '<img src="' + esc(d.photo) + '" alt="">' : avatar(d, true)) + '</a>' +
            '<div class="dc-body">' +
              '<h2 class="dc-name"><a href="doctor-details.html?id=' + d.id + '">' + esc(d.name) + '</a></h2>' +
              '<p class="dc-spec">' + esc(d.specialty) + '</p>' +
              rate(d) +
              '<ul class="dc-facts">' +
                '<li><i data-i="briefcase"></i>' + (d.years ? d.years + ' years of experience' : 'Experience not listed') + '</li>' +
                '<li><i data-i="chat-fill"></i>' + esc(d.languages.join(', ')) + '</li>' +
                '<li><i data-i="door"></i>' + esc(d.room) + ' · ' + workingDays(d) + '</li>' +
              '</ul>' +
              '<div class="dc-next"><i data-i="clock-history"></i><span>' + nextTxt + '</span></div>' +
            '</div>' +
            '<div class="dc-foot"><a class="btn-quiet" href="doctor-details.html?id=' + d.id + '">View profile</a>' +
              (d.onLeave ? '<span class="btn-main" style="opacity:.45;pointer-events:none">Book</span>'
                         : '<a class="btn-main" href="appointments.html?doctor=' + encodeURIComponent(d.name) + '">Book</a>') + '</div>' +
        '</article>';
    }

    HMS.doctors = {
        all: DOCTORS, list: list, byId: byId, byName: byName, avatar: avatar, photo: photo, stars: stars, rate: rate, card: card, esc: esc,
        TIMES: TIMES, timesFor: timesFor, slotState: slotState, worksOn: worksOn, awayOn: awayOn, nextFree: nextFree, dayLabel: dayLabel,
        workingDays: workingDays, dayName: function (iso) { return DAYS_LONG[dayIndex(iso)]; },
        specialties: function () { var o = []; list().forEach(function (d) { if (o.indexOf(d.specialty) < 0) o.push(d.specialty); }); return o; }
    };
})();