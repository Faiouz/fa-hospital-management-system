/* Condition guides: the content, the pictures and the cards. Used by guides.html, the patient home and the visitor home.
   General information only. It is written for the prototype and a clinician should review it before launch. */
(function () {
    var HMS = window.HMS = window.HMS || {};
    function art(inner) { return '<svg viewBox="0 0 200 120" aria-hidden="true" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round">' + inner + '</svg>'; }

    var LIST = [
        { id: 'lung-cancer', name: 'Lung cancer', tone: 'a',
          lead: 'Smoking is the biggest cause, but not the only one. Knowing the signs helps you act early.',
          art: art('<path d="M100 22v34M100 56c-8 6-14 10-20 10M100 56c8 6 14 10 20 10"/><path d="M80 40c-22 4-38 28-38 52 0 8 6 12 14 10 10-2 22-8 24-20 2-10 0-30 0-42z" fill="rgba(255,255,255,.18)"/><path d="M120 40c22 4 38 28 38 52 0 8-6 12-14 10-10-2-22-8-24-20-2-10 0-30 0-42z" fill="rgba(255,255,255,.18)"/>'),
          what: 'Lung cancer starts when cells in the lungs grow in an uncontrolled way. It is often found late because early signs are easy to put down to a cold or smoking.',
          signs: ['A cough that lasts more than three weeks or keeps getting worse', 'Coughing up blood', 'Feeling short of breath', 'Chest pain, or an ache that does not go away', 'Tiredness and weight loss with no clear reason'],
          help: 'See a doctor if a cough lasts three weeks. Get urgent help if you cough up blood or struggle to breathe.',
          care: ['Stop smoking. Support makes it much more likely to work', 'Stay away from other people\'s smoke', 'If you are older and have smoked, ask whether lung screening is offered'] },
        { id: 'depression', name: 'Depression', tone: 'b',
          lead: 'More than a passing low mood. It is common, and it can be treated.',
          art: art('<path d="M62 84h78a20 20 0 0 0 2-40 28 28 0 0 0-54-6 22 22 0 0 0-26 46z" fill="rgba(255,255,255,.18)"/><path d="M78 98l-4 10M100 98l-4 10M122 98l-4 10"/>'),
          what: 'Depression is a health condition that changes how you feel, think and cope day to day. It is not weakness and it does not just go away by trying harder.',
          signs: ['Feeling low, empty or hopeless for most of the day, for two weeks or more', 'No interest or pleasure in things you used to enjoy', 'Changes in sleep or appetite', 'Feeling tired, or finding it hard to concentrate', 'Feeling worthless or guilty'],
          help: 'Talk to a doctor if this lasts two weeks or more. If you have thoughts of harming yourself, tell someone near you now and call your local emergency number.',
          care: ['Talk to someone you trust', 'Keep a simple routine for sleep, meals and a short walk', 'Ask a doctor about talking therapy and other treatment'] },
        { id: 'diabetes', name: 'Diabetes', tone: 'c',
          lead: 'Many people have it without knowing. A simple blood test can find it.',
          art: art('<path d="M70 18c14 20 28 34 28 52a28 28 0 0 1-56 0c0-18 14-32 28-52z" fill="rgba(255,255,255,.18)"/><rect x="118" y="50" width="48" height="56" rx="8"/><path d="M130 66h24M130 80h24" stroke-width="4"/>'),
          what: 'Diabetes means there is too much sugar in your blood, because your body does not make enough insulin or cannot use it well. Over time it can harm the eyes, nerves, kidneys and heart.',
          signs: ['Feeling very thirsty', 'Passing urine more often, especially at night', 'Feeling tired all the time', 'Blurred eyesight', 'Cuts that heal slowly, or weight loss you cannot explain'],
          help: 'See a doctor for a blood sugar test if you have these signs, or if diabetes runs in your family.',
          care: ['Eat regular, balanced meals', 'Be active most days', 'Take medicines and check your sugar as your doctor advises', 'Have your eyes and feet checked every year'] },
        { id: 'colon-cancer', name: 'Colon cancer', tone: 'a',
          lead: 'Found early it is often treatable. Learn the signs and ask about screening.',
          art: art('<path d="M52 100V50a16 16 0 0 1 16-16h64a16 16 0 0 1 16 16v50"/><path d="M76 100V64h24v22h24V64h0" stroke-width="4"/><path d="M124 64v36" stroke-width="4"/>'),
          what: 'Colon (bowel) cancer begins in the large bowel, often from small growths called polyps. Screening can find them before they become cancer.',
          signs: ['Blood in your stool, or bleeding from the back passage', 'A change in your bowel habits that lasts three weeks or more', 'Stomach pain or bloating that keeps coming back', 'Weight loss you cannot explain', 'Feeling very tired or looking pale'],
          help: 'See a doctor if any of these last three weeks, and straight away if you see blood.',
          care: ['Eat more fibre, fruit and vegetables and less processed meat', 'Stay active and avoid smoking', 'Ask about screening from the age your country advises'] },
        { id: 'high-blood-pressure', name: 'High blood pressure', tone: 'b',
          lead: 'It usually has no symptoms. Checking it is the only way to know.',
          art: art('<path d="M100 104C54 76 38 56 38 38a24 24 0 0 1 62-8 24 24 0 0 1 62 8c0 18-16 38-62 66z" fill="rgba(255,255,255,.18)"/><path d="M52 62h28l8-16 14 32 10-16h28" stroke-width="4"/>'),
          what: 'High blood pressure means your blood pushes too hard against the walls of your arteries. Left alone, it raises the risk of stroke, heart attack and kidney disease.',
          signs: ['Most people feel nothing at all', 'Very high pressure can cause a severe headache, chest pain, blurred sight or confusion, which need urgent help'],
          help: 'Have your blood pressure checked at least once a year. Get urgent help for chest pain, a severe headache or sudden changes in sight or speech.',
          care: ['Eat less salt', 'Be active and keep a healthy weight', 'Limit alcohol and avoid smoking', 'Take any prescribed medicine every day'] },
        { id: 'asthma', name: 'Asthma', tone: 'c',
          lead: 'Breathing tightens when something triggers it. With a plan, most people live fully.',
          art: art('<rect x="70" y="14" width="34" height="46" rx="8" fill="rgba(255,255,255,.18)"/><path d="M70 60h34v28a12 12 0 0 1-12 12H82a12 12 0 0 1-12-12z"/><path d="M104 88h38a6 6 0 0 1 6 6v0a6 6 0 0 1-6 6h-38" stroke-width="4"/><circle cx="160" cy="80" r="3" fill="#fff"/><circle cx="172" cy="92" r="3" fill="#fff"/><circle cx="160" cy="104" r="3" fill="#fff"/>'),
          what: 'Asthma makes the airways swollen and narrow, so breathing becomes hard. It comes and goes, and triggers include colds, dust, smoke, pollen and exercise.',
          signs: ['Wheezing, a whistling sound when you breathe', 'Coughing, often at night or when you exercise', 'A tight chest', 'Shortness of breath'],
          help: 'See a doctor if these keep coming back. Get emergency help if you cannot speak a full sentence, your lips look blue or your reliever inhaler is not helping.',
          care: ['Learn your triggers and avoid them where you can', 'Use your preventer and reliever inhalers as prescribed', 'Keep your reliever with you', 'Have a yearly asthma review'] }
    ];

    function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
    function byId(id) { for (var i = 0; i < LIST.length; i++) if (LIST[i].id === id) return LIST[i]; return null; }

    /* Optional photo for each guide. Put a file named after the guide ID in static/photos/guides/
       (for example lung-cancer.jpg). If the file is missing, the drawn picture shows instead. */
    function photo(g) { return '<img class="gd-photo" src="static/photos/guides/' + g.id + '.jpg" alt="" loading="lazy" onerror="this.remove()">'; }

    /* Cards. href: where a card goes, given the guide. */
    function cards(limit, href) {
        return LIST.slice(0, limit || LIST.length).map(function (g) {
            return '<a class="gd-card" href="' + href(g) + '" data-guide="' + g.id + '"><span class="gd-art tone-' + g.tone + '">' + g.art + photo(g) + '</span>' +
                   '<span class="gd-body"><strong>' + esc(g.name) + '</strong><span>' + esc(g.lead) + '</span><span class="gd-more">Read the guide</span></span></a>';
        }).join('');
    }

    function detail(g, cta) {
        function ul(a) { return '<ul>' + a.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>'; }
        return '<div class="gd-hd tone-' + g.tone + '">' + g.art + photo(g) + '</div><div class="gd-in">' +
               '<h2 id="gdTitle">' + esc(g.name) + '</h2><p class="gd-lead">' + esc(g.what) + '</p>' +
               '<h3>Common signs</h3>' + ul(g.signs) +
               '<div class="gd-help"><strong>When to get help</strong>' + esc(g.help) + '</div>' +
               '<h3>Looking after yourself</h3>' + ul(g.care) +
               '<p class="gd-note">This is general information, not a diagnosis. A doctor can tell you what applies to you.</p>' +
               '<div class="gd-act">' + cta + '<button class="btn-quiet" type="button" data-close>Close</button></div></div>';
    }

    HMS.guides = { list: LIST, byId: byId, cards: cards, detail: detail };
})();
