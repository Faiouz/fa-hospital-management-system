/* ==========================================================
   Today's clinic flow, shared by the doctor workspace, the waiting room,
   the reception desk and the consultation page, so they always agree on
   who is in the room.

   The visits live in the database (tables appointment and consultation).
   This browser keeps a copy so pages can read it quickly. See
   "Today's clinic and the database" below.
   ========================================================== */
(function () {
    var DEFAULT_DOCTOR = 'Dr. Amina Lin';
    var F = HMS.flow = { MINUTES_PER_VISIT: 8 };

    /* Whose day is this? A doctor who is signed in sees their own day.
       Reception and the administrator choose a doctor on the waiting room page. */
    function who() {
        var u = window.Auth && Auth.user && Auth.user();
        if (u && u.role === 'Doctor') return 'Dr. ' + u.first + ' ' + u.last;
        var c = null;
        try { c = sessionStorage.getItem('fa_doc'); } catch (e) {}
        return c || DEFAULT_DOCTOR;
    }
    var ROOMS = { 'Dr. Amina Lin': 'Room 2', 'Dr. Daniel Okafor': 'Room 4', 'Dr. Sofia Martins': 'Room 1',
                  'Dr. Karim Haddad': 'Room 5', 'Dr. Priyanka Menon': 'Room 3', 'Dr. James Whitfield': 'Room 6' };
    Object.defineProperty(F, 'DOCTOR', { get: who });
    /* The active doctors from the database (the saved staff copy). Until it has been loaded, the six demo doctors. */
    function activeDoctors() {
        try { return (JSON.parse(sessionStorage.getItem('fa_staff_db')) || []).filter(function (x) { return x.role === 'Doctor' && x.on !== false; }); }
        catch (e) { return []; }
    }
    Object.defineProperty(F, 'ROOM', { get: function () {
        var me = who(), d = activeDoctors().filter(function (x) { return x.name === me; })[0];
        return (d && d.room) || ROOMS[me] || 'Room 2';
    } });
    F.doctorNames = function () {
        var list = activeDoctors();
        return list.length ? list.map(function (x) { return x.name; }) : Object.keys(ROOMS);
    };
    /* A small "Doctor" drop-down for reception and the administrator. Doctors never see it. */
    F.picker = function (id) {
        var el = document.getElementById(id); if (!el) return;
        var u = window.Auth && Auth.user && Auth.user();
        if (u && u.role === 'Doctor') { el.hidden = true; return; }
        el.hidden = false;
        el.innerHTML = '<label for="docSel">Showing the day of</label><select id="docSel">' +
            F.doctorNames().map(function (n) { return '<option' + (n === who() ? ' selected' : '') + '>' + n + '</option>'; }).join('') + '</select>';
        document.getElementById('docSel').addEventListener('change', function () { F.setDoctor(this.value); });
    };
    F.setDoctor = function (name) { try { sessionStorage.setItem('fa_doc', name); } catch (e) {} announce(); };
    F.CURRENCY = '$';              // the one currency symbol used everywhere

    /* The patient register. The Patients page and the doctor's search both read this list. */
    F.PATIENTS = [
        { id: 'PT-2026-0001', name: 'Amara Osei',     phone: '07700 900123', status: 'Active' },
        { id: 'PT-2026-0002', name: 'Raj Patel',      phone: '07700 900456', status: 'Follow-up' },
        { id: 'PT-2026-0003', name: 'Maria Gonzalez', phone: '07700 900789', status: 'Active' },
        { id: 'PT-2026-0004', name: "Liam O'Connor",  phone: '07700 900234', status: 'New' },
        { id: 'PT-2026-0005', name: 'Fatima Hassan',  phone: '07700 900567', status: 'Active' },
        { id: 'PT-2026-0006', name: 'Chen Wei',       phone: '07700 900890', status: 'Inactive' },
        { id: 'PT-2026-0007', name: 'Grace Mensah',   phone: '07700 900321', status: 'Active' },
        { id: 'PT-2026-0008', name: 'Sofia Almeida',  phone: '07700 900654', status: 'New' },
        { id: 'PT-2026-0009', name: 'Tom Becker',     phone: '07700 900987', status: 'Active' }
    ];

    /* The rest of each record. Some are left incomplete on purpose, so the edit page has something to fill in. */
    F.DETAILS = {
        'PT-2026-0001': { dob: '1992-04-12', gender: 'Female', bloodGroup: 'O+',  email: 'amara.osei@example.com',     address: '14 Elm Road, Bristol BS1 4AB',   emName: 'Kofi Osei',      emRelation: 'Brother', emPhone: '07700 900111', allergies: ['Penicillin'] },
        'PT-2026-0002': { dob: '1990-08-03', gender: 'Male',   bloodGroup: 'B+',  email: 'raj.patel@example.com',      address: '8 Mill Lane, Leeds LS2 9JT',     emName: 'Anita Patel',    emRelation: 'Spouse',  emPhone: '07700 900222', allergies: [], noAllergies: true },
        'PT-2026-0003': { dob: '1985-02-19', gender: 'Female', bloodGroup: 'A+',  email: 'maria.gonzalez@example.com', address: '52 Station Road, Bath BA1 1AA',  emName: 'Luis Gonzalez',  emRelation: 'Husband', emPhone: '07700 900333', allergies: [], noAllergies: true },
        'PT-2026-0004': { dob: '1997-06-30', gender: 'Male',   bloodGroup: 'A-',  email: '',                           address: '',                               emName: "Siobhan O'Connor", emRelation: 'Mother', emPhone: '07700 900444', allergies: [], noAllergies: true },
        'PT-2026-0005': { dob: '1963-01-25', gender: 'Female', bloodGroup: 'O+',  email: 'fatima.hassan@example.com',  address: '3 Park View, Cardiff CF10 3AT',  emName: 'Omar Hassan',    emRelation: 'Son',     emPhone: '07700 900555', allergies: ['Latex'] },
        'PT-2026-0006': { dob: '1978-11-02', gender: 'Male',   bloodGroup: 'AB+', email: 'chen.wei@example.com',       address: '27 River Street, York YO1 7HZ',  emName: 'Mei Wei',        emRelation: 'Wife',    emPhone: '07700 900666', allergies: [], noAllergies: true },
        'PT-2026-0007': { dob: '1974-09-14', gender: 'Female', bloodGroup: 'B-',  email: 'grace.mensah@example.com',   address: '9 Oak Close, Exeter EX4 4QJ',    emName: 'Daniel Mensah',  emRelation: 'Son',     emPhone: '07700 900777', allergies: [], noAllergies: true },
        'PT-2026-0008': { dob: '1999-05-21', gender: 'Female', bloodGroup: 'A+',  email: 'sofia.almeida@example.com',  address: '71 Harbour Road, Plymouth PL1 2AB', emName: '',            emRelation: '',        emPhone: '',             allergies: [] },
        'PT-2026-0009': { dob: '1981-03-08', gender: 'Male',   bloodGroup: '',    email: 'tom.becker@example.com',     address: '5 High Street, Oxford OX1 4AH',  emName: 'Helen Becker',   emRelation: 'Wife',    emPhone: '07700 900999', allergies: [], noAllergies: true }
    };

    /* Details a complete record should have. The edit page uses this to tell staff what is still missing. */
    F.CHECKS = [['gender', 'Gender'], ['bloodGroup', 'Blood group'], ['email', 'Email'], ['address', 'Address'],
                ['emName', 'Emergency contact name'], ['emRelation', 'Relationship to the patient'], ['emPhone', 'Emergency contact phone'],
                ['allergies', 'Allergy information']];
    F.missing = function (p) {
        return F.CHECKS.filter(function (c) {
            return c[0] === 'allergies' ? !(p.noAllergies || (p.allergies && p.allergies.length)) : !String(p[c[0]] || '').trim();
        }).map(function (c) { return { key: c[0], label: c[1] }; });
    };

    /* Earlier visits, by patient ID (demo). */
    F.HISTORY = {
        'PT-2026-0001': [{ date: '12 Sep 2026', what: 'Sore throat', dx: 'Pharyngitis' }, { date: '3 Mar 2026', what: 'Annual check-up', dx: 'No concerns' }],
        'PT-2026-0003': [{ date: '16 Oct 2026', what: 'Knee pain', dx: 'Sprain, rest advised' }],
        'PT-2026-0004': [{ date: '21 Aug 2026', what: 'Headache', dx: 'Tension headache' }],
        'PT-2026-0007': [{ date: '2 Oct 2026', what: 'Blood pressure review', dx: 'Mild hypertension' }]
    };                     // used when the browser blocks sessionStorage

    function pad(n) { return ('0' + n).slice(-2); }
    F.ticket = function (n) { return n == null ? '' : 'A-' + pad(n); };

    function announce() { window.dispatchEvent(new CustomEvent('hms-flow')); }

    /* Pharmacy stock, lab requests and the open invoice live here too, so the admin
       overview and the doctor page always show what those pages show. */
    function store(name, seed) {
        var key = 'fa_' + name, mem = null;
        return {
            key: key,
            load: function () {
                var v = null;
                try { v = JSON.parse(sessionStorage.getItem(key)); } catch (e) { v = mem; }
                if (!v) { v = seed(); this.save(v, true); }
                return v;
            },
            save: function (v, quiet) {
                mem = v;
                try { sessionStorage.setItem(key, JSON.stringify(v)); } catch (e) {}
                if (!quiet) announce();
            },
            clear: function () { mem = null; try { sessionStorage.removeItem(key); } catch (e) {} }
        };
    }
    /* F.meds (pharmacy stock) now lives in the database: see "Pharmacy and the database" below. */
    /* F.labs (laboratory requests) now lives in the database: see "Laboratory and the database" below. */
    /* F.invoice (billing) now lives in the database: see "Billing and the database" below. */
    /* The patient register and the staff list. Adding, deactivating or removing someone on their
       pages shows up everywhere else. */
    /* The patient records live in the database. This browser keeps a copy (fa_patients) that is
       refreshed from the server every time a page opens. See "Patients and the database" below. */
    F.patients = store('patients', function () { return []; });
    /* Records saved before these details existed are filled in from the demo data once. */
    (function () {
        var load = F.patients.load;
        F.patients.load = function () {
            var list = load.call(this), changed = false;
            list.forEach(function (p) {
                var d = F.DETAILS[p.id];
                if (!d || p._d) return;
                Object.keys(d).forEach(function (k) { if (p[k] === undefined) p[k] = JSON.parse(JSON.stringify(d[k])); });
                p._d = 1; changed = true;
            });
            if (changed) this.save(list, true);
            return list;
        };
    })();
    F.STAFF = [
        { id: 'DOC-001', name: 'Dr. Amina Lin',     role: 'Doctor',         on: true, email: 'doctor@fahospital.example' },
        { id: 'DOC-002', name: 'Dr. Daniel Okafor', role: 'Doctor',         on: true, email: 'okafor@fahospital.example' },
        { id: 'DOC-008', name: 'Dr. Sofia Martins',   role: 'Doctor',         on: true, email: 'martins@fahospital.example' },
        { id: 'DOC-009', name: 'Dr. Karim Haddad',    role: 'Doctor',         on: true, email: 'haddad@fahospital.example' },
        { id: 'DOC-010', name: 'Dr. Priyanka Menon',  role: 'Doctor',         on: true, email: 'menon@fahospital.example' },
        { id: 'DOC-011', name: 'Dr. James Whitfield', role: 'Doctor',         on: true, email: 'whitfield@fahospital.example' },
        { id: 'PHM-003', name: 'Carlos Rossi',      role: 'Pharmacist',     on: true, email: 'pharmacy@fahospital.example' },
        { id: 'LAB-004', name: 'Priya Nair',        role: 'Lab technician', on: true, email: 'lab@fahospital.example' },
        { id: 'REC-005', name: 'Sara Haddad',       role: 'Receptionist',   on: true, email: 'reception@fahospital.example' },
        { id: 'ADM-006', name: 'Femi Adeyemi',      role: 'Administrator',  on: true, email: 'admin@fahospital.example' },
        { id: 'BIL-007', name: 'Noah Adeyemi',      role: 'Billing staff',  on: true, email: 'billing@fahospital.example' }
    ];
    /* More about each staff member. A couple are left incomplete on purpose. */
    F.STAFF_DETAILS = {
        'DOC-001': { dept: 'Outpatient clinic', phone: '07700 900801', specialty: 'General medicine', licence: 'GMC1234567' },
        'DOC-002': { dept: 'Cardiology',        phone: '07700 900802', specialty: 'Cardiology',       licence: 'GMC2345678' },
        'DOC-008': { dept: 'Paediatrics',       phone: '07700 900808', specialty: 'Paediatrics',      licence: 'GMC3456789' },
        'DOC-009': { dept: 'Dermatology',       phone: '',             specialty: 'Dermatology',      licence: 'GMC4567890' },
        'DOC-010': { dept: "Women's health",    phone: '07700 900810', specialty: 'Obstetrics and gynaecology', licence: 'GMC5678901' },
        'DOC-011': { dept: 'Orthopaedics',      phone: '07700 900811', specialty: 'Orthopaedics',     licence: '' },
        'PHM-003': { dept: 'Pharmacy',          phone: '07700 900803', licence: 'PHM-45821', counter: 'Counter 1' },
        'LAB-004': { dept: 'Laboratory',        phone: '07700 900804', section: 'Blood tests' },
        'REC-005': { dept: 'Front desk',        phone: '07700 900805' },
        'ADM-006': { dept: 'Administration',    phone: '07700 900806' },
        'BIL-007': { dept: 'Finance',           phone: '07700 900807' }
    };
    F.DEPARTMENTS = ['Outpatient clinic', 'Cardiology', 'Paediatrics', 'Dermatology', "Women's health", 'Orthopaedics', 'Laboratory', 'Pharmacy', 'Front desk', 'Finance', 'Administration'];
    /* F.staff now lives in the database: see "Staff and the database" below. */
    /* What a complete staff record needs depends on the role. */
    F.staffMissing = function (m) {
        var need = [['email', 'Email'], ['phone', 'Phone number'], ['dept', 'Department']];
        if (m.role === 'Doctor') need.push(['specialty', 'Specialty'], ['licence', 'Licence number']);
        if (m.role === 'Pharmacist') need.push(['licence', 'Licence number'], ['counter', 'Pharmacy counter']);
        if (m.role === 'Lab technician') need.push(['section', 'Lab section']);
        return need.filter(function (n) { return !String(m[n[0]] || '').trim(); }).map(function (n) { return { key: n[0], label: n[1] }; });
    };

    /* Save changes to one patient. upd = the new field values, entry = {at, by, changes:[{label, from, to}]}.
       Today's queue, the bookings and the patient's own login follow a new name, allergy or date of birth. */
    F.updatePatient = function (id, upd, entry) {
        var list = F.patients.load(), p = list.filter(function (x) { return x.id === id; })[0];
        if (!p) return null;
        var oldName = p.name;
        Object.keys(upd).forEach(function (k) { p[k] = upd[k]; });
        p.log = [entry].concat(p.log || []).slice(0, 30);
        p.updatedAt = entry.at; p.updatedBy = entry.by;

        /* Today's queue follows a new name, allergy or date of birth: the server copy is reloaded after the save. */
        if (oldName !== p.name) {
            var b = HMS.bookings.load(), bc = false;
            b.forEach(function (x) { if (x.patient === oldName) { x.patient = p.name; bc = true; } });
            if (bc) HMS.bookings.save(b);
            if (window.Auth) {
                var us = Auth.users(), uc = false;
                us.forEach(function (u) {
                    if (u.role === 'Patient' && (u.first + ' ' + u.last) === oldName) {
                        var parts = p.name.split(' '); u.first = parts[0]; u.last = parts.slice(1).join(' '); uc = true;
                    }
                });
                if (uc) Auth.saveUsers(us);
            }
        }
        F.patients.save(list);          // announces, so every open page redraws
        return p;
    };


    /* Next free number for an ID like PT-2026-0010 or DOC-008: one more than the highest in use. */
    F.nextNumber = function (list) {
        return list.reduce(function (m, x) { return Math.max(m, parseInt(String(x.id).split('-').pop(), 10) || 0); }, 0) + 1;
    };

    /* True when the doctor is on leave today (the server works this out from doctor_leave). */
    F.onLeave = function (member) { return !!(member && member.leaveNow); };

    F.money = function (cents) { return F.CURRENCY + (cents / 100).toFixed(2); };

    /* ----------------------------------------------------------------------------------------
       Patients and the database
       The database is the source of truth. Pages read the copy kept in this browser, and every
       change is also sent to the server. The server checks who is logged in and what they may do.
       ---------------------------------------------------------------------------------------- */
    (function () {
        var pulling = null;

        function notify(msg) {
            var old = document.getElementById('fa-sync-banner');
            if (old) old.parentNode.removeChild(old);
            if (!document.body) return;
            var b = document.createElement('div');
            b.id = 'fa-sync-banner';
            b.setAttribute('role', 'alert');
            b.style.cssText = 'position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:#fdeaea;color:#8c1d1d;' +
                'border:1px solid #f3c4c4;border-radius:10px;padding:12px 18px;font:15px/1.4 system-ui,sans-serif;z-index:9999;' +
                'max-width:90vw;box-shadow:0 6px 24px rgba(0,0,0,.15)';
            b.textContent = msg;
            document.body.appendChild(b);
            setTimeout(function () { if (b.parentNode) b.parentNode.removeChild(b); }, 8000);
        }
        F.notify = notify;

        /* One call to the server. Always resolves to { ok, status, error, errors, duplicate, patient, patients }. */
        function request(method, url, body) {
            return fetch(url, {
                method: method,
                headers: { 'Content-Type': 'application/json' },
                credentials: 'same-origin',
                body: body === undefined ? undefined : JSON.stringify(body)
            }).then(function (r) {
                return r.json().catch(function () { return {}; }).then(function (j) {
                    j.status = r.status; j.ok = !!j.ok;
                    if (!j.ok && !j.error) j.error = 'The server could not do this (error ' + r.status + ').';
                    return j;
                });
            }, function () {
                return { ok: false, status: 0, error: 'Cannot reach the server. Make sure main.py is running.' };
            });
        }
        F.request = request;

        function expired() { try { Auth.signOut(); } catch (e) {} location.replace('login.html'); }

        F.pullPatients = function (again, quiet) {          // quiet = do not tell the pages (used by the automatic refresh)
            if (pulling && !again) return pulling;
            pulling = request('GET', '/api/patients/records').then(function (res) {
                if (res.ok) F.patients.save(res.patients, true);
                else if (res.status === 401) return expired();
                else if (res.status === 403) F.patients.save([], true);            // this role has no access to patient records
                else notify(res.error + ' Showing the last saved copy.');
                if (!quiet) announce();
            });
            return pulling;
        };
        /* Pages that draw the patient list when they open wait for it: HMS.flow.ready(function () { ... }) */
        F.ready = function (cb) { F.pullPatients().then(cb, cb); };

        function replaceOne(rec) {
            var list = F.patients.load(), i = -1;
            list.forEach(function (p, n) { if (p.id === rec.id) i = n; });
            if (i > -1) list[i] = rec; else list.push(rec);
            F.patients.save(list, true);
        }

        /* Register a patient. Resolves to the server answer; on success the new record (with its real ID) is added to the copy. */
        F.createPatient = function (rec, force) {
            return request('POST', '/api/patients', { record: rec, force: !!force }).then(function (res) {
                if (res.ok) { replaceOne(res.patient); announce(); }
                return res;
            });
        };

        /* Save edits (used by the edit page): the copy changes at once, then the server confirms or the copy is reloaded. */
        var baseUpdate = F.updatePatient;
        F.updatePatient = function (id, upd, entry) {
            var p = baseUpdate.call(F, id, upd, entry);
            if (p) request('PUT', '/api/patients/' + encodeURIComponent(id), { upd: upd, changes: entry.changes }).then(function (res) {
                if (res.ok) { replaceOne(res.patient); F.pullVisits(true); }
                else { notify(res.error + ' The change was NOT saved.'); F.pullPatients(true); }
            });
            return p;
        };

        F.setPatientStatus = function (id, to, from) {
            return request('PUT', '/api/patients/' + encodeURIComponent(id),
                           { upd: { status: to }, changes: [{ label: 'Status', from: from, to: to }] }).then(function (res) {
                if (res.ok) { replaceOne(res.patient); F.pullVisits(true); }
                return res;
            });
        };

        F.removePatient = function (id) {
            return request('DELETE', '/api/patients/' + encodeURIComponent(id)).then(function (res) {
                if (res.ok) F.patients.save(F.patients.load().filter(function (p) { return p.id !== id; }), true);
                return res;
            });
        };

        if (window.Auth && Auth.user()) F.pullPatients();     // start loading as soon as any page opens
    })();


    /* ----------------------------------------------------------------------------------------
       Appointments and the database
       Same idea as the patients: the database decides. This browser keeps two copies so pages can
       read them straight away: fa_bookings (the visits this person may see) and fa_busy (which doctor
       times are taken, without any patient details).
       ---------------------------------------------------------------------------------------- */
    (function () {
        var pulling = null;
        function read(key) { try { return JSON.parse(sessionStorage.getItem(key)) || []; } catch (e) { return []; } }
        function write(key, v) { try { sessionStorage.setItem(key, JSON.stringify(v)); } catch (e) {} }

        F.pullBookings = function (again, quiet) {
            if (pulling && !again) return pulling;
            pulling = F.request('GET', '/api/bookings').then(function (res) {
                if (res.ok) { write('fa_bookings', res.bookings); write('fa_busy', res.busy); }
                else if (res.status === 401) { try { Auth.signOut(); } catch (e) {} location.replace('login.html'); return; }
                else if (res.status === 403) { write('fa_bookings', []); write('fa_busy', []); }   // this role has no appointments
                else F.notify(res.error + ' Showing the last saved copy.');
                if (!quiet) announce();
            });
            return pulling;
        };

        HMS.bookings = {
            load: function () { return read('fa_bookings'); },
            save: function (list) { write('fa_bookings', list); },
            taken: function (doctor, date, time) {
                return read('fa_busy').some(function (x) { return x.doctor === doctor && x.date === date && x.time === time; });
            },
            /* Book a visit. Resolves to the server answer { ok, error, booking }. */
            create: function (b) {
                return F.request('POST', '/api/bookings', b).then(function (res) {
                    if (res.ok) {
                        var r = res.booking;
                        write('fa_bookings', read('fa_bookings').concat([r]));
                        write('fa_busy', read('fa_busy').concat([{ id: r.id, doctor: r.doctor, date: r.date, time: r.time }]));
                        announce();
                        if (r.date === HMS.today()) F.pullVisits(true);
                    }
                    return res;
                });
            },
            /* Move a visit to another doctor, day or time. The visit keeps its number. Resolves to { ok, error, booking }. */
            reschedule: function (id, b) {
                return F.request('PUT', '/api/bookings/' + encodeURIComponent(id), b).then(function (res) {
                    if (res.ok) {
                        var r = res.booking;
                        write('fa_bookings', read('fa_bookings').map(function (x) { return x.id === id ? r : x; }));
                        write('fa_busy', read('fa_busy').map(function (x) { return x.id === id ? { id: r.id, doctor: r.doctor, date: r.date, time: r.time } : x; }));
                        announce();
                        F.pullVisits(true);
                    }
                    return res;
                });
            },
            /* Cancel a visit. The time becomes free again. */
            remove: function (id) {
                return F.request('DELETE', '/api/bookings/' + encodeURIComponent(id)).then(function (res) {
                    if (res.ok) {
                        write('fa_bookings', read('fa_bookings').filter(function (x) { return x.id !== id; }));
                        write('fa_busy', read('fa_busy').filter(function (x) { return x.id !== id; }));
                        announce();
                        F.pullVisits(true);
                    }
                    return res;
                });
            }
        };

        /* Pages that draw patients or bookings when they open wait for both. */
        F.ready = function (cb) { Promise.all([F.pullPatients(), F.pullBookings(), F.pullVisits(), F.pullStaff ? F.pullStaff() : null]).then(function () { cb(); }, function () { cb(); }); };

        if (window.Auth && Auth.user()) F.pullBookings();
    })();

    /* ----------------------------------------------------------------------------------------
       Today's clinic and the database
       Check-in, the waiting room, calling the next patient and the consultation notes are saved
       by the server (tables appointment and consultation). This browser keeps a copy (fa_visits)
       so the pages can read it straight away, and reloads it when a page opens and every few seconds.
       Every action below asks the server first and resolves to its answer: { ok, error, ... }.
       The page shows a message only when ok is true. A failed action shows a red banner by itself.
       ---------------------------------------------------------------------------------------- */
    (function () {
        var KEY = 'fa_visits', POLL_SECONDS = 10;
        var pulling = null, calling = null, memory = { date: '', v: [] };

        function staff() {
            var u = window.Auth && Auth.user && Auth.user();
            return !!u && (u.role === 'Admin' || u.role === 'Doctor' || u.role === 'Receptionist');
        }
        function readCopy() {
            var c = null;
            try { c = JSON.parse(sessionStorage.getItem(KEY)); } catch (e) { c = memory; }
            return c && c.date === HMS.today() && c.v ? c : { date: HMS.today(), v: [] };
        }
        /* Saves the list from the server. Returns true when something changed. */
        function saveCopy(list) {
            var old = readCopy().v;
            list.forEach(function (v) {                 // keep the start time of a patient already in the room, so the timer does not jump
                if (v.state !== 'now') return;
                var was = old.filter(function (o) { return o.id === v.id && o.state === 'now' && o.startedAt; })[0];
                v.startedAt = was ? was.startedAt : Date.now() - (v.secs || 0) * 1000;
                delete v.secs;
            });
            var next = { date: HMS.today(), v: list };
            var changed = JSON.stringify(old) !== JSON.stringify(list);
            memory = next;
            try { sessionStorage.setItem(KEY, JSON.stringify(next)); } catch (e) {}
            return changed;
        }
        function answer(res) {
            if (res.status === 401) { try { Auth.signOut(); } catch (e) {} location.replace('login.html'); return res; }
            if (res.visits) saveCopy(res.visits);
            if (!res.ok && !res.errors) F.notify(res.error);
            announce();
            return res;
        }
        function post(method, path, body) { return F.request(method, '/api/visits/' + path, body).then(answer); }
        function enc(id) { return encodeURIComponent(id); }

        F.pullVisits = function (again) {
            if (!staff()) return Promise.resolve();
            if (pulling && !again) return pulling;
            pulling = F.request('GET', '/api/visits/today').then(function (res) {
                if (res.status === 401) return answer(res);
                if (res.ok) { if (saveCopy(res.visits)) announce(); }
                else if (res.status === 403) saveCopy([]);
                else F.notify(res.error + ' Showing the last saved copy.');
            });
            return pulling;
        };
        if (staff()) {
            F.pullVisits();
            setInterval(function () { if (!document.hidden) F.pullVisits(true); }, POLL_SECONDS * 1000);
        }

        /* ---- Reading: the day of the doctor chosen on this page, the same functions as before ---- */
        function mine() {
            var name = who();
            return readCopy().v.filter(function (v) { return v.doctor === name; })
                               .sort(function (a, b) { return a.time.localeCompare(b.time); });
        }
        function inState(st) { return mine().filter(function (x) { return x.state === st; }); }
        F.load    = function () { return { date: HMS.today(), v: mine() }; };
        F.visits  = mine;
        /* Reception checks in the patients of EVERY doctor, so it reads the whole day, not only the doctor chosen in the drop-down. */
        F.allVisits = function () { return readCopy().v.slice().sort(function (a, b) { return a.time.localeCompare(b.time); }); };
        F.bookedAll = function () { return F.allVisits().filter(function (x) { return x.state === 'booked'; }); };
        F.current = function () { return inState('now')[0] || null; };
        F.waiting = function () { return inState('wait').sort(function (a, b) { return a.ticket - b.ticket; }); };
        F.booked  = function () { return inState('booked'); };
        F.seen    = function () { return inState('done'); };

        /* ---- Actions. Each one resolves to the server answer. ---- */

        /* Reception checks in a booked patient: they get the next queue number. res.visit is the visit. */
        F.checkIn = function (id) { return post('POST', enc(id) + '/check-in'); };

        /* The patient did not come. The time becomes free again. */
        F.noShow = function (id) { return post('POST', enc(id) + '/no-show'); };

        /* Reception tells a waiting patient about a delay. The server records that it was done. */
        F.notifyDelay = function (id) { return post('POST', enc(id) + '/notify'); };

        /* Finish whoever is in the room (marked "not completed") and call the next waiting patient.
           res.finished and res.called are { id, who ... } or null. A double click is ignored. */
        F.callNext = function () {
            if (calling) return calling;
            var cur = F.current();
            calling = post('POST', 'call-next', { doctor: who(), current: cur ? cur.id : null });
            calling.then(function () { calling = null; }, function () { calling = null; });
            return calling;
        };

        /* The doctor completed the consultation: the notes are saved, the patient is done and the room is free.
           On a problem with a field the answer has res.errors, for example { dx: '...' }. */
        F.complete = function (data) {
            var cur = F.current();
            if (!cur) return Promise.resolve({ ok: false, error: 'No patient is in the room.' }).then(answer);
            return post('POST', enc(cur.id) + '/complete', data);
        };

        /* The consultation draft is kept on the server, so leaving the page does not lose it.
           The payload includes the existing notes plus optional diagnosis_code and vitals.
           No announce: nothing else needs to redraw. */
        F.saveDraft = function (draft) {
            var cur = F.current();
            if (!cur) return Promise.resolve({ ok: false });
            return F.request('PUT', '/api/visits/' + enc(cur.id) + '/draft', draft).then(function (res) {
                if (res.status === 401) return answer(res);
                if (res.visits) saveCopy(res.visits);
                return res;
            });
        };

        /* Earlier completed consultations of one patient (doctor and administrator only). */
        F.history = function (patientId) {
            return F.request('GET', '/api/visits/history/' + enc(patientId)).then(function (res) { return res.ok ? res.history : []; });
        };
    })();

    /* ----------------------------------------------------------------------------------------
       Laboratory and the database
       Requests, the three bench steps and the results are saved by the server (tables lab_request
       and lab_test). This browser keeps a copy (fa_labs, fa_lab_tests) so pages read it at once.
       A request has: id, test, who, pid, stage (1 Requested, 2 Sample collected, 3 In analysis,
       4 Result ready), abnormal, result, doctor. With database/20_lab_reference_ranges.sql also: flag (Low, Normal,
       High, Critical low, Critical high), value, unit, low, high (a finished result) and range {unit, low, high,
       criticalLow, criticalHigh} (a test in analysis that has a reference range for this patient, else null).
       Every action resolves to the server answer.
       ---------------------------------------------------------------------------------------- */
    (function () {
        var pulling = null;
        function read(key) { try { return JSON.parse(sessionStorage.getItem(key)) || []; } catch (e) { return []; } }
        function write(key, v) { try { sessionStorage.setItem(key, JSON.stringify(v)); } catch (e) {} }
        function allowed() {
            var u = window.Auth && Auth.user && Auth.user();
            return !!u && (u.role === 'Admin' || u.role === 'Doctor' || u.role === 'Lab');
        }
        F.labs = {
            key: 'fa_labs',
            load: function () { return read('fa_labs'); },
            clear: function () { try { sessionStorage.removeItem('fa_labs'); sessionStorage.removeItem('fa_lab_tests'); } catch (e) {} }
        };
        F.labTests = function () { return read('fa_lab_tests'); };
        F.STAGES = ['Requested', 'Sample collected', 'In analysis', 'Result ready'];

        function answer(res) {
            if (res.status === 401) { try { Auth.signOut(); } catch (e) {} location.replace('login.html'); return res; }
            if (res.labs) { write('fa_labs', res.labs); if (res.tests) write('fa_lab_tests', res.tests); }
            if (!res.ok && !res.errors) F.notify(res.error);
            announce();
            return res;
        }
        F.pullLabs = function (again) {
            if (!allowed()) return Promise.resolve();
            if (pulling && !again) return pulling;
            pulling = F.request('GET', '/api/labs').then(function (res) {
                if (res.status === 401) return answer(res);
                if (res.ok) { write('fa_labs', res.labs); write('fa_lab_tests', res.tests); announce(); }
                else if (res.status !== 403) F.notify(res.error + ' Showing the last saved copy.');
            });
            return pulling;
        };
        if (allowed()) {
            F.pullLabs();
            setInterval(function () { if (!document.hidden) F.pullLabs(true); }, 10000);
        }
        /* Doctor: ask for a test. patientId is the patient code, for example PT-2026-0001. */
        F.requestTest = function (testId, patientId) {
            return F.request('POST', '/api/labs', { testId: testId, patientId: patientId }).then(answer);
        };
        /* Laboratory: step is 'collect', 'start' or 'result'. A result needs { result, abnormal }, or { value, result } when the
           test has a range (the server sets the flag and ignores abnormal). */
        F.labStep = function (id, step, body) {
            return F.request('POST', '/api/labs/' + encodeURIComponent(id) + '/' + step, body || {}).then(answer);
        };
    })();

    /* ----------------------------------------------------------------------------------------
       Pharmacy and the database
       Stock, prescriptions and dispensing are saved by the server (medication, prescription,
       prescription_item). This browser keeps a copy (fa_meds, fa_rx) so pages read it at once.
       A medicine: id, name, strength, qty, max, reorder, exp (YYYY-MM-DD), price (cents).
       A prescription: id, status (Issued, Dispensed, Cancelled), who, pid, doctor, issued, items, allergies, warn.
       Every action resolves to the server answer.
       ---------------------------------------------------------------------------------------- */
    (function () {
        var pulling = null;
        function read(key) { try { return JSON.parse(sessionStorage.getItem(key)) || []; } catch (e) { return []; } }
        function write(key, v) { try { sessionStorage.setItem(key, JSON.stringify(v)); } catch (e) {} }
        function allowed() {
            var u = window.Auth && Auth.user && Auth.user();
            return !!u && (u.role === 'Admin' || u.role === 'Pharmacist' || u.role === 'Doctor');
        }
        F.meds = {
            key: 'fa_meds',
            load: function () { return read('fa_meds'); },
            clear: function () { try { sessionStorage.removeItem('fa_meds'); sessionStorage.removeItem('fa_rx'); } catch (e) {} }
        };
        F.rx = function () { return read('fa_rx'); };

        function answer(res) {
            if (res.status === 401) { try { Auth.signOut(); } catch (e) {} location.replace('login.html'); return res; }
            if (res.meds) { write('fa_meds', res.meds); write('fa_rx', res.rx || []); }
            if (!res.ok && !res.errors) F.notify(res.error);
            announce();
            return res;
        }
        F.pullPharmacy = function (again) {
            if (!allowed()) return Promise.resolve();
            if (pulling && !again) return pulling;
            pulling = F.request('GET', '/api/pharmacy').then(function (res) {
                if (res.status === 401) return answer(res);
                if (res.ok) { write('fa_meds', res.meds); write('fa_rx', res.rx); announce(); }
                else if (res.status !== 403) F.notify(res.error + ' Showing the last saved copy.');
            });
            return pulling;
        };
        if (allowed()) {
            F.pullPharmacy();
            setInterval(function () { if (!document.hidden) F.pullPharmacy(true); }, 10000);
        }
        F.addMed      = function (body) { return F.request('POST', '/api/pharmacy/meds', body).then(answer); };
        F.removeMed   = function (id) { return F.request('DELETE', '/api/pharmacy/meds/' + encodeURIComponent(id)).then(answer); };
        F.prescribe   = function (visit, items, override) { var body = { visit: visit, items: items }; if (override) body.override = override; return F.request('POST', '/api/prescriptions', body).then(answer); };
        F.cancelRx    = function (id) { return F.request('POST', '/api/prescriptions/' + encodeURIComponent(id) + '/cancel', {}).then(answer); };
        F.dispenseRx  = function (id) { return F.request('POST', '/api/prescriptions/' + encodeURIComponent(id) + '/dispense', {}).then(answer); };
    })();

    /* ----------------------------------------------------------------------------------------
       Billing and the database
       Invoices, their lines and the payments are saved by the server (invoice, invoice_item,
       payment). This browser keeps a copy (fa_invoices, fa_tobill). Money is in cents and every
       total is calculated by the server.
       An invoice: id, no, who, pid, status (Unpaid, Part paid, Paid, Void), issued, total, paid,
       balance, items [{desc, qty, price}], payments [{amount, method, at}].
       F.toBill(): finished visits without an invoice [{visit, date, reason, who, pid, doctor}].
       ---------------------------------------------------------------------------------------- */
    (function () {
        var pulling = null;
        function read(key) { try { return JSON.parse(sessionStorage.getItem(key)) || []; } catch (e) { return []; } }
        function write(key, v) { try { sessionStorage.setItem(key, JSON.stringify(v)); } catch (e) {} }
        function allowed() {
            var u = window.Auth && Auth.user && Auth.user();
            return !!u && (u.role === 'Admin' || u.role === 'Billing');
        }
        F.invoice = {
            key: 'fa_invoices',
            load: function () { return read('fa_invoices'); },
            clear: function () { try { sessionStorage.removeItem('fa_invoices'); sessionStorage.removeItem('fa_tobill'); } catch (e) {} }
        };
        F.toBill = function () { return read('fa_tobill'); };

        function answer(res) {
            if (res.status === 401) { try { Auth.signOut(); } catch (e) {} location.replace('login.html'); return res; }
            if (res.invoices) { write('fa_invoices', res.invoices); write('fa_tobill', res.toBill || []); }
            if (!res.ok && !res.errors) F.notify(res.error);
            announce();
            return res;
        }
        F.pullBilling = function (again) {
            if (!allowed()) return Promise.resolve();
            if (pulling && !again) return pulling;
            pulling = F.request('GET', '/api/billing').then(function (res) {
                if (res.status === 401) return answer(res);
                if (res.ok) { write('fa_invoices', res.invoices); write('fa_tobill', res.toBill); announce(); }
                else if (res.status !== 403) F.notify(res.error + ' Showing the last saved copy.');
            });
            return pulling;
        };
        if (allowed()) {
            F.pullBilling();
            setInterval(function () { if (!document.hidden) F.pullBilling(true); }, 15000);
        }
        F.createInvoice = function (visit) { return F.request('POST', '/api/billing', { visit: visit }).then(answer); };
        F.payInvoice    = function (id, amount, method) { return F.request('POST', '/api/billing/' + encodeURIComponent(id) + '/pay', { amount: amount, method: method }).then(answer); };
        F.voidInvoice   = function (id) { return F.request('POST', '/api/billing/' + encodeURIComponent(id) + '/void', {}).then(answer); };
    })();

    /* ----------------------------------------------------------------------------------------
       Staff and the database
       Accounts, details, working hours and leave are saved by the server. The administrator gets
       every staff member in full. Everybody else gets only the doctors (id, name, on, leaveNow) and, if they are staff, their own record in mine,
       which is what the booking pages need. This browser keeps a copy (fa_staff_db, fa_dept).
       A staff member: id (DOC-001), name, first, last, role, on, email, phone, dept, specialty,
       licence, counter, section, room, years, leave [{id, from, to, reason}], leaveNow,
       schedule [{day 1-7, start, end}], log [{by, at, changes}], updatedAt.
       ---------------------------------------------------------------------------------------- */
    (function () {
        var pulling = null;
        function read(key, empty) { try { return JSON.parse(sessionStorage.getItem(key)) || empty; } catch (e) { return empty; } }
        function write(key, v) { try { sessionStorage.setItem(key, JSON.stringify(v)); } catch (e) {} }
        function signedIn() { return !!(window.Auth && Auth.user && Auth.user()); }
        F.staff = {
            key: 'fa_staff_db',
            load: function () { return read('fa_staff_db', []); },
            clear: function () { try { ['fa_staff_db', 'fa_dept', 'fa_mine'].forEach(function (k) { sessionStorage.removeItem(k); }); } catch (e) {} }
        };
        F.departments = function () { return read('fa_dept', []); };
        F.mine = function () { return read('fa_mine', null); };      // the signed-in staff member's own record, with their leave

        function keep(res) {
            if (res.staff) { write('fa_staff_db', res.staff); if (res.departments) write('fa_dept', res.departments); write('fa_mine', res.mine || null); }
        }
        function answer(res) {
            if (res.status === 401) { try { Auth.signOut(); } catch (e) {} location.replace('login.html'); return res; }
            keep(res);
            if (!res.ok && !res.errors) F.notify(res.error);
            announce();
            return res;
        }
        F.pullStaff = function (again) {
            if (!signedIn()) return Promise.resolve();
            if (pulling && !again) return pulling;
            pulling = F.request('GET', '/api/staff').then(function (res) {
                if (res.status === 401) return answer(res);
                if (res.ok) { keep(res); announce(); }
                else F.notify(res.error + ' Showing the last saved copy.');
            });
            return pulling;
        };
        if (signedIn()) {
            F.pullStaff();
            setInterval(function () { if (!document.hidden) F.pullStaff(true); }, 30000);
        }
        var base = function (code) { return '/api/staff/' + encodeURIComponent(code); };
        F.createStaff    = function (body) { return F.request('POST', '/api/staff', body).then(answer); };
        F.saveStaff      = function (code, body) { return F.request('PUT', base(code), body).then(answer); };
        F.setPassword    = function (code, password) { return F.request('POST', base(code) + '/password', { password: password }).then(answer); };
        F.setSchedule    = function (code, blocks) { return F.request('PUT', base(code) + '/schedule', { blocks: blocks }).then(answer); };
        F.addLeave       = function (code, body) { return F.request('POST', base(code) + '/leave', body).then(answer); };
        F.removeLeave    = function (code, id) { return F.request('DELETE', base(code) + '/leave/' + encodeURIComponent(id)).then(answer); };
    })();

    F.stores = [F.meds, F.labs, F.invoice, F.patients, F.staff];

    /* Puts the browser-only demo data (staff) back to the start.
       The patients, bookings, today's visits, laboratory, pharmacy and billing are in the database: reset those with the SQL scripts. */
    F.reset = function () {
        F.stores.forEach(function (x) { x.clear(); });
        try {
            sessionStorage.removeItem('fa_visits');
            F.doctorNames().forEach(function (n) { sessionStorage.removeItem('fa_flow_' + n.replace(/[^a-z]/gi, '').toLowerCase()); });
            sessionStorage.removeItem('fa_flow');            // the old browser-only copy of the day
        } catch (e) {}
        F.pullPatients(true); F.pullVisits(true); F.pullLabs(true); F.pullPharmacy(true); F.pullBilling(true); F.pullStaff(true); announce();
    };

    /* Live pages (reception, booked visits) call HMS.flow.autoRefresh(). Today's visits already refresh by themselves;
       this also asks the server again for the patients and the booked visits every 10 seconds, so a patient who signs up
       or books on another computer shows up here without reloading the page. The pages redraw only if something changed. */
    F.autoRefresh = function () {
        if (F.autoRefreshOn) return;
        F.autoRefreshOn = true;
        function snapshot() { return JSON.stringify([F.patients.load(), HMS.bookings.load()]); }
        setInterval(function () {
            if (document.hidden || !(window.Auth && Auth.user())) return;
            var before = snapshot();
            Promise.all([F.pullPatients(true, true), F.pullBookings(true, true)]).then(function () {
                if (snapshot() !== before) announce();
            });
        }, 10000);
    };

    /* Call back when anything changes, here or in another tab. */
    F.on = function (cb) {
        window.addEventListener('hms-flow', cb);
        window.addEventListener('storage', function (e) { if (e.key && e.key.indexOf('fa_') === 0) cb(); });
    };
})();
