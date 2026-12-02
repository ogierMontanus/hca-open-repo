/* category-catalogue.js — appends a complete, browsable work catalogue to a
 * works-category landing page (billedkunst.html / teater-musik.html /
 * bibliotek.html), below its hand-curated showcase.
 *
 * The page selects its slice by setting two globals before loading this file:
 *   window.CATEGORY_WING   — 'billedkunst.html' | 'teater-musik.html' | 'bibliotek.html'
 *   window.CATEGORY_LABEL  — human label for the result count ('Billedkunst', …)
 *
 * Optional: window.CATEGORY_I18N overrides the UI-copy strings this file
 * generates at runtime (confirm dialogs, empty state, table headers, facet
 * overlay controls, …) — everything that ISN'T already sitting in the
 * page's own markup and therefore isn't fixed by translating the HTML
 * alone. Same per-page-override pattern as CATEGORY_H3_SLUGS. Danish
 * defaults below reproduce today's three pages byte-for-byte when the
 * global is absent; the three _en.html wing pages set it before this file
 * loads. See I18N/t() just below for the exact key list.
 *
 * It expects these containers somewhere on the page:
 *   #js-cat-alpha-bar  — alphabet bar (chips generated here)
 *   #js-cat-results    — list container
 *   #js-cat-more       — "Vis flere" button
 *   #js-cat-count      — result-count element
 *
 * Data comes from WORKS_EXTRA (data/works-extra.js). If that global is absent
 * (fresh clone, no build) the script is a no-op and the showcase stands alone.
 */
(function () {
  'use strict';
  // Mount the cart badge before the early-return guards below — it should
  // reflect the cart even on a page whose own catalogue can't render, since
  // the cart may already hold items added from a different page.
  if (typeof Cart !== 'undefined') Cart.mountBadge(document.getElementById('js-cart-badge'));

  var grid = document.getElementById('js-cat-results');
  var wing = window.CATEGORY_WING;
  if (!grid || !wing || typeof WORKS_EXTRA === 'undefined') return;

  // {placeholder} substitution, e.g. t('emptyBody', {label: 'Bibliotek'}).
  var I18N = window.CATEGORY_I18N || {};
  var LOCALE = I18N.locale || 'da-DK';
  function t(key, fallback, vars) {
    var s = I18N[key] != null ? I18N[key] : fallback;
    if (vars) {
      for (var k in vars) if (vars.hasOwnProperty(k)) {
        s = s.replace('{' + k + '}', vars[k]);
      }
    }
    return s;
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }

  // First letter of the title, skipping leading punctuation/quotes/asterisks
  // common in the register ("*»Bring Hilsen …" → B). "Aa" folds to Å.
  // Diacritics fold so accented forms file under the right bucket instead
  // of falling into "#":
  //   ä→æ, ö→ø, ü→y (Danish convention; ü is articulated as y in Danish)
  //   ß→s; generic accents (é, à, ñ, ç, î …) collapse to their base letter
  //   via NFD strip of combining marks. æ/ø/å have no decomposition and
  //   pass through.
  function initialOf(label) {
    var s = (label || '')
      .replace(/ä/g, 'æ').replace(/Ä/g, 'Æ')
      .replace(/ö/g, 'ø').replace(/Ö/g, 'Ø')
      .replace(/ü/g, 'y').replace(/Ü/g, 'Y')
      .replace(/ß/g, 's');
    // Keep Latin-1 accented letters (À–ÿ) in the keep-set so the
    // punctuation strip doesn't also eat a leading accented char like
    // "*»École" → that would lose the É before the NFD fold below.
    s = s.replace(/^[^0-9A-Za-zÆØÅæøåÀ-ÿ]+/, '').trim();
    if (!s) return '#';
    if (/^aa/i.test(s)) return 'Å';
    var c = s.charAt(0).toUpperCase();
    if (/[A-ZÆØÅ]/.test(c)) return c;
    // Generic accents fall through to NFD strip: é→E, ç→C, ñ→N, î→I, …
    // Å/å are handled above — they NFD-decompose to A/a + combining ring.
    if (c.normalize) {
      var folded = c.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
      if (/[A-Z]/.test(folded.charAt(0))) return folded.charAt(0);
    }
    return '#';
  }

  // A person's resolved rid when EntityRefs can find one, the raw name
  // string otherwise — used to group/filter the Forfatter facet by
  // IDENTITY rather than exact string, so spelling variants that already
  // resolve to the same person via EntityRefs.personRid()'s own
  // diacritic-fold/genitive/married-name fallbacks ("Bj. Bjørnson" / "Bj.
  // Björnson") collapse into one facet row instead of two, each only
  // ever matching the works that happen to spell the name that one way.
  function authorKey(name) {
    if (typeof EntityRefs !== 'undefined') {
      var r = EntityRefs.personRid(name);
      if (r) return r;
    }
    return name;
  }

  var ALL = Object.keys(WORKS_EXTRA).reduce(function (acc, rid) {
    var w = WORKS_EXTRA[rid];
    if (w.wing !== wing) return acc;
    var authors = w.authors && w.authors.length ? w.authors : (w.author ? [w.author] : []);
    acc.push({
      rid: rid, title: w.title || rid,
      meta: [w.author, w.h3, w.year].filter(Boolean).join(' · '),
      refs: w.refs || 0, init: initialOf(w.title),
      h2: w.h2 || '', h3: w.h3 || '', author: w.author || '',
      authors: authors, authorKeys: authors.map(authorKey),
      place: w.place || '', placeRid: w.placeRid || '', venueRid: w.venueRid || '',
      // Illustration facet (data-media): a picture shown on the site, and/or
      // the kunstnerregister's link to a photo or description at the museum.
      image: w.image || '',
      media: {
        image: !!w.image,
        foto: !!(w.link && w.link.kind === 'foto'),
        beskrivelse: !!(w.link && w.link.kind !== 'foto')
      }
    });
    return acc;
  }, []);

  // Faceted filtering — read state from the sibling .facet-panel on every
  // render. Each H2/H3/author/rid/place checkbox carries the matching
  // data-* attribute naming the exact WORKS_EXTRA value it filters on.
  // By default the predicates of a .facet-group combine with OR and groups
  // with AND; the reader can switch any pair to AND/OR in the active-filter
  // bar. Order, operators and evaluation live in js/filter-logic.js
  // (HcaFilter, must load first; docs/filter-logic.md). An empty group (no
  // boxes ticked) imposes no constraint.
  var FACET_SEL =
    'input[type=checkbox][data-h2], input[type=checkbox][data-h3], ' +
    'input[type=checkbox][data-author], input[type=checkbox][data-rid], ' +
    'input[type=checkbox][data-place], input[type=checkbox][data-media]';

  function predOf(b) {
    return {
      h2: b.getAttribute('data-h2') || null,
      h3: b.getAttribute('data-h3') || null,
      author: b.getAttribute('data-author') || null,
      rid: b.getAttribute('data-rid') || null,
      place: b.getAttribute('data-place') || null,
      media: b.getAttribute('data-media') || null
    };
  }

  function matchesPred(w, p) {
    return (p.h2 == null || w.h2 === p.h2) &&
           (p.h3 == null || w.h3 === p.h3) &&
           (p.author == null || w.authorKeys.indexOf(p.author) !== -1) &&
           (p.rid == null || w.rid === p.rid) &&
           (p.place == null || w.place === p.place) &&
           (p.media == null || !!w.media[p.media]);
  }

  // The facet selection as one HcaFilter expression. Every ticked box is a
  // term, the boxes of one .facet-group form a group; the order and operators
  // are kept in HcaFilter.shared, which the active-filter bar displays — so
  // what is shown is what is evaluated. model.groups also lists every box of
  // every group (ticked or not) for the availability counts.
  function readFacetModel() {
    var active = [], preds = {}, groups = [];
    document.querySelectorAll('.facet-panel .facet-group').forEach(function (g) {
      var boxes = g.querySelectorAll(FACET_SEL);
      if (!boxes.length) return;
      var gkey = HcaFilter.groupKeyOf(g);
      var entry = { el: g, key: gkey, boxes: boxes };
      groups.push(entry);
      for (var i = 0; i < boxes.length; i++) {
        if (!boxes[i].checked) continue;
        var key = HcaFilter.termKeyOfBox(boxes[i]);
        active.push({ key: key, group: gkey });
        preds[key] = predOf(boxes[i]);
      }
    });
    HcaFilter.shared.sync(active);
    return { groups: groups, preds: preds, expr: HcaFilter.shared.expr(), terms: active.length };
  }

  // Does work w pass the whole selection? `force` is HcaFilter.evalExpr's
  // override of one group's truth (used for the facet counts).
  function passesFacets(w, model, force) {
    return HcaFilter.evalExpr(model.expr, function (key) {
      return matchesPred(w, model.preds[key]);
    }, force ? { force: force } : undefined);
  }

  var collator = (typeof Intl !== 'undefined' && Intl.Collator)
    ? new Intl.Collator('da') : null;
  function byTitle(a, b) {
    return collator ? collator.compare(a.title, b.title)
                    : (a.title < b.title ? -1 : a.title > b.title ? 1 : 0);
  }
  function byRefs(a, b) { return b.refs - a.refs || byTitle(a, b); }

  var PAGE = 60;
  var letter = null;
  var shown = 0;
  var filtered = ALL.slice().sort(byRefs);
  var label = window.CATEGORY_LABEL || 'registret';
  var countEl = document.getElementById('js-cat-count');
  var moreBtn = document.getElementById('js-cat-more');

  // "Liste" (cards, paginated via Vis flere) vs "Tabel" (flat, sortable,
  // every filtered row at once) — same switcher pattern as cart.html's own
  // Liste/Tabel toggle. Shared localStorage key across all three wings
  // (billedkunst/teater-musik/bibliotek): they're separate page loads of
  // the same catalogue concept, so one Tabel preference should carry over
  // once the reader has actually chosen one.
  //
  // The *default* before any choice is saved differs by wing: Tabel for
  // bibliotek/teater-musik, but billedkunst keeps Liste — its cards are the
  // one place on the register where a reader browses by cover thumbnail
  // rather than by row, so collapsing straight to a flat table by default
  // would hide that. See docs/data-model/detail-page-redundancy.md's
  // "Gitter"-removal note for why every OTHER Liste/Grid toggle on the site
  // lost its Grid option in favor of Tabel — billedkunst.html was never one
  // of those (it had no Grid to begin with) and is deliberately exempted
  // from the Tabel-default sweep too.
  var layout = (function () {
    try {
      var saved = localStorage.getItem('works-layout');
      if (saved) return saved;
    } catch (e) { /* ignore */ }
    return wing === 'billedkunst.html' ? 'list' : 'table';
  })();
  // Sted cell: "City" or "City — Venue" (build_works_extra.py), the city linked
  // to its place page and the venue too where the register holds the building
  // (venueRid); other venues stay plain text — the register has few buildings.
  function placeLink(rid, text) {
    return rid ? '<a href="place.html?reg=' + esc(rid) + '">' + esc(text) + '</a>' : esc(text);
  }
  function placeCellHtml(w) {
    if (!w.place) return '';
    var i = w.place.indexOf(' — ');
    if (i < 0) return placeLink(w.placeRid, w.place);
    return placeLink(w.placeRid, w.place.slice(0, i)) + ' — ' +
      placeLink(w.venueRid, w.place.slice(i + 3));
  }

  var tableView = (typeof TableView !== 'undefined') ? TableView.create(grid, [
    { key: 'select', label: '', sortable: false,
      html: function (w) { return '<label class="result-card__select"><input type="checkbox" data-cart-type="work" data-cart-rid="' +
        esc(w.rid) + '" data-cart-label="' + esc(w.title) + '"></label>'; } },
    { key: 'rid', label: 'ID',
      html: function (w) { return '<a class="data-table__id-link" href="work.html?reg=' +
        esc(w.rid) + '">' + esc(w.rid) + '</a>'; } },
    { key: 'title', label: t('colTitle', 'Titel'), value: function (w) { return w.title; } },
    { key: 'author', label: t('colAuthor', 'Forfatter'), value: function (w) { return w.author || ''; },
      sortValue: function (w) { return surnameKey(w.author || ''); } },
    { key: 'category', label: t('colCategory', 'Kategori'), value: function (w) { return w.h3 || w.h2 || ''; } },
    { key: 'place', label: t('colPlace', 'Sted'), value: function (w) { return w.place || ''; },
      html: placeCellHtml },
    { key: 'refs', label: t('colRefs', 'Refs.'), numeric: true, value: function (w) { return w.refs; } }
  ], { initialSort: 'refs', initialDir: 'desc',
       afterRender: function (c) { if (typeof Cart !== 'undefined') Cart.syncCheckboxes(c); } }) : null;

  // Billedkunst cards carry a small thumbnail column (blank when the work
  // has no picture, so titles stay aligned). Other wings are unchanged.
  var THUMBS = wing === 'billedkunst.html';
  function thumbHtml(w) {
    if (!THUMBS) return '';
    return '<div class="result-card__mini-thumb">' +
      (w.image ? '<img src="' + esc(w.image) + '" alt="" loading="lazy">' : '') + '</div>';
  }

  function card(w) {
    return '<div class="result-row">' +
      '<label class="result-card__select"><input type="checkbox" ' +
      'data-cart-type="work" data-cart-rid="' + esc(w.rid) + '" data-cart-label="' + esc(w.title) + '"></label>' +
      '<a href="work.html?reg=' + esc(w.rid) + '" class="result-card result-card--list" ' +
      'style="display:flex;align-items:baseline;gap:var(--sp4);padding:var(--sp4)">' +
      '<div style="min-width:90px;font-size:0.72rem;font-weight:600;color:var(--color-text-muted);font-family:monospace">' + esc(w.rid) + '</div>' +
      // The thumbnail sits INSIDE the title cell, so the card keeps its three
      // children (ID · title · refs) — mobile.css places them by nth-child.
      '<div style="flex:1">' + (THUMBS ? '<div style="display:flex;gap:var(--sp4);align-items:center">' + thumbHtml(w) + '<div>' : '') +
      '<div class="result-card__title" style="font-size:0.95rem">' + esc(w.title) + '</div>' +
      (w.meta ? '<div class="result-card__meta">' + esc(w.meta) + '</div>' : '') +
      (THUMBS ? '</div></div>' : '') + '</div>' +
      '<div style="min-width:70px;text-align:right;font-size:0.78rem;color:var(--color-text-muted)">' + w.refs + ' refs.</div></a>' +
      '</div>';
  }

  function renderMore() {
    var next = filtered.slice(shown, shown + PAGE);
    grid.insertAdjacentHTML('beforeend', next.map(card).join(''));
    shown += next.length;
    moreBtn.style.display = shown < filtered.length ? '' : 'none';
    if (typeof Cart !== 'undefined') Cart.syncCheckboxes(grid);
  }

  // The "Vælg alle" checkbox means every currently FILTERED work, not just
  // the ones paginated onto the screen — same convention as persons.html /
  // places.html's cart wiring (see docs/data-model/cart-and-export.md).
  var selectAllCb = document.getElementById('js-cat-select-all');
  function updateSelectAll() {
    if (!selectAllCb || typeof Cart === 'undefined') return;
    if (!filtered.length) { selectAllCb.checked = false; selectAllCb.indeterminate = false; return; }
    var inCount = 0;
    for (var i = 0; i < filtered.length; i++) if (Cart.has('work', filtered[i].rid)) inCount++;
    selectAllCb.checked = inCount === filtered.length;
    selectAllCb.indeterminate = inCount > 0 && inCount < filtered.length;
  }
  if (selectAllCb) {
    selectAllCb.addEventListener('change', function () {
      // Each work with its bundle (diary pages) — the same rule as a
      // single tick; Cart.selectBundles counts and confirms above 100 new items.
      var ents = filtered.map(function (w) { return { type: 'work', rid: w.rid, label: w.title }; });
      if (!Cart.selectBundles(ents, selectAllCb.checked)) { updateSelectAll(); return; }
      Cart.syncCheckboxes(grid);
    });
  }
  if (typeof Cart !== 'undefined') { Cart.wireCheckboxes(); Cart.subscribe(updateSelectAll); }

  // Empty-state markup shown inside #js-cat-results when filtered.length === 0.
  // The "Nulstil filter" button delegates to the panel's own Nulstil control
  // so we don't duplicate reset logic. See clearBtn wiring below.
  function emptyStateHtml() {
    return '<div class="empty-state" style="padding:var(--sp7) var(--sp5);text-align:center;' +
      'background:var(--color-surface-2);border:1px dashed var(--color-border);border-radius:var(--radius)">' +
      '<div style="font-size:1.05rem;font-weight:500;margin-bottom:var(--sp3)">' +
      esc(t('emptyTitle', 'Ingen resultater matcher de valgte filtre.')) + '</div>' +
      '<div style="font-size:0.85rem;color:var(--color-text-muted);margin-bottom:var(--sp4)">' +
      esc(t('emptyBody', 'Prøv at fjerne et af filtrene — eller nulstil for at se hele {label}-registret.', { label: label })) +
      '</div>' +
      '<button type="button" class="chip" id="js-empty-reset" ' +
      'style="cursor:pointer;background:var(--color-accent);color:#fff;border-color:var(--color-accent);padding:6px 14px">' +
      esc(t('emptyResetBtn', 'Nulstil alle filtre')) + '</button></div>';
  }

  // For each facet checkbox: count the works that would remain if that value
  // were the facet's only selection, with the letter filter and every other
  // filter AND operator as the reader set them (with default operators:
  // works passing all OTHER groups' ticks AND this option's pred). Options
  // with 0 reach get disabled + dimmed; their .facet-item__count is also
  // updated so the sidebar mirrors the live state. Checked boxes are never
  // disabled — they are contributing to the current set and unticking them
  // is the way out.
  function updateFacetAvailability() {
    var model = readFacetModel();
    var pool = ALL.filter(function (w) { return !letter || w.init === letter; });
    var base = null;   // pool entries passing the whole selection (lazy)
    model.groups.forEach(function (entry) {
      var inExpr = HcaFilter.hasGroup(model.expr, entry.key);
      // Once per work and group (not per box): does it pass if this facet
      // matches it (r1) / does not match it (r0)? A facet that is not part of
      // the selection yet joins with AND, so r0 is false.
      var pass1 = [], pass0 = [];
      if (inExpr) {
        pool.forEach(function (w) {
          if (passesFacets(w, model, { key: entry.key, value: true })) pass1.push(w);
          if (passesFacets(w, model, { key: entry.key, value: false })) pass0.push(w);
        });
      } else {
        if (!base) base = pool.filter(function (w) { return passesFacets(w, model); });
        pass1 = base;
      }
      entry.boxes.forEach(function (b) {
        var optPred = predOf(b);
        var count = 0, i;
        for (i = 0; i < pass1.length; i++) if (matchesPred(pass1[i], optPred)) count++;
        for (i = 0; i < pass0.length; i++) if (!matchesPred(pass0[i], optPred)) count++;
        var item = b.closest ? b.closest('.facet-item') : null;
        var countEl2 = item ? item.querySelector('.facet-item__count') : null;
        if (countEl2) countEl2.textContent = count;
        var dim = count === 0 && !b.checked;
        b.disabled = dim;
        if (item) {
          item.style.opacity = dim ? '0.4' : '';
          item.style.cursor = dim ? 'not-allowed' : '';
          item.title = dim ? t('noReachOtherFilters', 'Ingen resultater under de øvrige filtre') : '';
        }
      });
    });
  }

  // Dim alphabet chips whose letter has 0 hits under the current facet
  // selection. The "Alle" chip (no data-letter) is left alone.
  function updateLetterAvailability() {
    if (!bar) return;
    var model = readFacetModel();
    var counts = {};
    for (var i = 0; i < ALL.length; i++) {
      var w = ALL[i];
      if (!passesFacets(w, model)) continue;
      counts[w.init] = (counts[w.init] || 0) + 1;
    }
    bar.querySelectorAll('a.chip').forEach(function (chip) {
      var l = chip.getAttribute('data-letter');
      if (!l) return;
      var has = !!counts[l];
      chip.style.opacity = has ? '' : '0.35';
      chip.style.pointerEvents = has ? '' : 'none';
      chip.title = has ? '' : t('noReachFacets', 'Ingen resultater under de valgte facetter');
    });
  }

  function apply() {
    var model = readFacetModel();
    filtered = ALL.filter(function (w) {
      if (letter && w.init !== letter) return false;
      return passesFacets(w, model);
    });
    filtered.sort(letter ? byTitle : byRefs);
    var activeFacets = model.terms;
    var anyActive = activeFacets > 0 || letter !== null;
    showcaseEls.forEach(function (el) { el.style.display = anyActive ? 'none' : ''; });
    if (countEl) {
      var note = '';
      if (letter) note += ' &nbsp;<span style="font-weight:400;font-size:0.8rem;color:var(--color-text-muted)">— ' +
        esc(t('letterNote', 'bogstav {letter}', { letter: letter })) + '</span>';
      if (activeFacets) note += ' &nbsp;<span style="font-weight:400;font-size:0.8rem;color:var(--color-text-muted)">— ' +
        esc(t(activeFacets === 1 ? 'facetCountOne' : 'facetCountMany', activeFacets === 1 ? '{n} facet' : '{n} facetter',
          { n: activeFacets })) + '</span>';
      countEl.innerHTML = '<strong>' + filtered.length.toLocaleString(LOCALE) + '</strong> ' +
        esc(t('resultsIn', 'poster i {label}', { label: label })) + note;
    }
    grid.innerHTML = '';
    shown = 0;
    if (filtered.length === 0) {
      grid.innerHTML = emptyStateHtml();
      moreBtn.style.display = 'none';
      var resetBtn = document.getElementById('js-empty-reset');
      if (resetBtn) {
        resetBtn.addEventListener('click', function () {
          var cb = document.querySelector('.facet-panel__clear');
          if (cb) cb.click();
        });
      }
    } else if (layout === 'table' && tableView) {
      moreBtn.style.display = 'none';
      tableView.render(filtered);
    } else {
      renderMore();
    }
    updateFacetAvailability();
    updateLetterAvailability();
    updateSelectAll();
  }

  var bar = document.getElementById('js-cat-alpha-bar');
  if (bar) {
    var present = {};
    ALL.forEach(function (w) { present[w.init] = true; });
    var order = 'ABCDEFGHIJKLMNOPQRSTUVWXYZÆØÅ#'.split('').filter(function (l) { return present[l]; });
    var chips = [{ l: null, t: t('allChip', 'Alle') }].concat(order.map(function (l) { return { l: l, t: l }; }));
    chips.forEach(function (ch) {
      var a = document.createElement('a');
      a.href = '#';
      a.className = 'chip';
      a.textContent = ch.t;
      if (ch.l) a.setAttribute('data-letter', ch.l);
      a.addEventListener('click', function (ev) {
        ev.preventDefault();
        letter = ch.l;
        bar.querySelectorAll('a.chip').forEach(function (x) { x.style.background = ''; x.style.color = ''; });
        a.style.background = 'var(--color-accent)';
        a.style.color = '#fff';
        apply();
      });
      if (ch.l === null) { a.style.background = 'var(--color-accent)'; a.style.color = '#fff'; }
      bar.appendChild(a);
    });
  }

  moreBtn.addEventListener('click', renderMore);

  var layoutSwitcher = document.getElementById('js-cat-layout-switcher');
  function syncLayoutButtons() {
    if (!layoutSwitcher) return;
    layoutSwitcher.querySelectorAll('[data-layout]').forEach(function (b) {
      b.classList.toggle('layout-switcher__btn--active', b.getAttribute('data-layout') === layout);
    });
  }
  syncLayoutButtons();
  if (layoutSwitcher) {
    layoutSwitcher.addEventListener('click', function (ev) {
      var btn = ev.target.closest('[data-layout]');
      if (!btn) return;
      layout = btn.getAttribute('data-layout');
      try { localStorage.setItem('works-layout', layout); } catch (e) {}
      syncLayoutButtons();
      apply();
    });
  }

  // Extract a person's surname for alphabetic sorting. The register's
  // person labels are already "Surname, Given names" (Collin, Edvard),
  // so the part before the first comma IS the surname. WORKS_EXTRA.author
  // is the looser "Given Surname" / "X. Surname" form (Lorenz Frølich,
  // V. Pedersen) — fall back to the last whitespace-separated token in
  // that case. Project preference: sort persons by surname wherever the
  // label format permits (see CLAUDE.md).
  function surnameKey(label) {
    var s = (label || '').trim();
    if (!s) return '';
    var c = s.indexOf(',');
    if (c >= 0) return s.slice(0, c).trim();
    var parts = s.split(/\s+/);
    return parts[parts.length - 1];
  }

  // Shared by the author/place blocks below: caps a sorted row list at
  // FACET_LIMIT and hands off to FacetOverlay (js/facet-overlay.js) for the
  // "Vis alle" -> full-viewport-overlay treatment once a wing has more
  // distinct values than that — bibliotek.html alone has 331 authors, all
  // shown unbounded before this, same problem places.html's Land facet had
  // with 79 countries. rows: [{value, label, count, sortKey}], already
  // sorted in the caller's own default order (used as-is for which N are
  // visible when collapsed — author's is count-ranked, place's is
  // alphabetical, and that choice stays exactly as before); a value ticked
  // while the overlay was open stays visible in the folded list afterwards
  // even below the cutoff, same guarantee facet-engine.js makes. sortKey
  // defaults to label when the caller doesn't need a different one (e.g.
  // author's own surname-based key).
  var FACET_LIMIT = 20;
  function buildCappedFacetHtml(host, dataAttr, rows, expanded, sortMode) {
    var checkedVals = {};
    var existing = host.querySelectorAll('input[' + dataAttr + ']');
    for (var e = 0; e < existing.length; e++) {
      if (existing[e].checked) checkedVals[existing[e].getAttribute(dataAttr)] = true;
    }

    var total = rows.length;
    var visibleRows = rows;
    if (!expanded && total > FACET_LIMIT) {
      visibleRows = rows.slice(0, FACET_LIMIT);
      var shown = {};
      for (var r = 0; r < visibleRows.length; r++) shown[visibleRows[r].value] = true;
      for (var r2 = 0; r2 < rows.length; r2++) {
        if (checkedVals[rows[r2].value] && !shown[rows[r2].value]) visibleRows.push(rows[r2]);
      }
    }

    // sortMode only ever changes the *display order* of whichever rows
    // were already selected above (see the count/alpha toggle in the
    // expanded header below) — never which ones, and it's a no-op while
    // collapsed, same as facet-engine.js's own capped facets.
    var renderRows = visibleRows;
    if (expanded && sortMode) {
      renderRows = visibleRows.slice().sort(sortMode === 'alpha'
        ? function (a, b) { return String(a.sortKey || a.label).localeCompare(String(b.sortKey || b.label), 'da') || b.count - a.count; }
        : function (a, b) { return b.count - a.count || String(a.sortKey || a.label).localeCompare(String(b.sortKey || b.label), 'da'); });
    }

    var html = renderRows.map(function (row) {
      var v = esc(row.value);
      var checked = checkedVals[row.value] ? ' checked' : '';
      return '<label class="facet-item"><input type="checkbox" ' + dataAttr + '="' + v + '"' + checked + '>' +
        '<span class="facet-item__label">' + esc(row.label) +
        '</span><span class="facet-item__count">' + row.count + '</span></label>';
    }).join('');

    if (total <= FACET_LIMIT) return html;

    if (!expanded) {
      return html + '<button type="button" class="facet-more-toggle" data-facet-more>' +
        esc(t('facetMore', 'Vis alle ({n}) ▾', { n: total })) + '</button>';
    }
    var sortToggle =
      '<div class="facet-sort-toggle">' +
        '<button type="button" class="facet-sort-toggle__btn' +
          (sortMode === 'alpha' ? '' : ' facet-sort-toggle__btn--active') +
          '" data-facet-sort="count">' + esc(t('facetSortCount', 'Antal')) + '</button>' +
        '<button type="button" class="facet-sort-toggle__btn' +
          (sortMode === 'alpha' ? ' facet-sort-toggle__btn--active' : '') +
          '" data-facet-sort="alpha">' + esc(t('facetSortAlpha', 'A-Å')) + '</button>' +
      '</div>';
    var fewerToggle = '<button type="button" class="facet-more-toggle" data-facet-more>✕ ' +
      esc(t('facetFewer', 'Vis færre')) + '</button>';
    return '<div class="facet-overlay-header">' + fewerToggle + sortToggle + '</div>' + html;
  }

  var placeCollator = (typeof Intl !== 'undefined' && Intl.Collator)
    ? new Intl.Collator('da') : null;

  // Renders both dynamic facet lists from the current DOM checked state.
  // Called once at setup, and again by the Nulstil handler below *after* it
  // clears every checkbox — re-rendering is what actually drops a value
  // that was only shown past the top-20 cutoff because it was ticked (see
  // buildCappedFacetHtml); calling FacetOverlay.collapseAll() alone is not
  // enough, since that repaints from whatever is *still* checked at the
  // moment it runs.
  function renderFacetLists() {
    // Forfatter/Kunstner/Komponist — data-facet-source="author", one row
    // per distinct author in the wing (data-author=…), sorted by works
    // descending. Same pattern can later carry data-facet-source="h3" /
    // "rid" if a page wants every value enumerated automatically.
    document.querySelectorAll('.facet-panel [data-facet-source="author"]').forEach(function (host) {
      // Grouped by authorKey (resolved rid, or the raw string when
      // unresolved — see authorKey() above), NOT by the raw name itself:
      // "E. G. Geijer og A. A. Afzelius" contributes two separate,
      // independently clickable rows instead of one joined one that only
      // ever matches a work crediting BOTH of them together, AND a
      // resolvable spelling variant ("Bj. Bjørnson" / "Bj. Björnson")
      // collapses onto the same row as its sibling instead of splitting
      // its count across two. labelCounts tracks every raw spelling seen
      // per group so the most-used one can be shown, rather than
      // whichever happened to be seen first.
      var groups = {};
      ALL.forEach(function (w) {
        w.authors.forEach(function (a, i) {
          // Skip wing fallthroughs — the literal H2 strings the parser
          // leaves behind when no individual author can be extracted —
          // and a value that's actually a work's own title, not a person
          // (e.g. "Geijer og Afzelius: Svenska folkvisor Nr. 26", a
          // source-publication citation the parser mis-captured as a
          // creator rather than a source note; caught generically by
          // checking whether the string resolves as a real work title).
          if (!a || a === w.h2) return;
          if (typeof EntityRefs !== 'undefined' && EntityRefs.workRid(a)) return;
          var key = w.authorKeys[i];
          var g = groups[key] || (groups[key] = { count: 0, labelCounts: {} });
          g.count++;
          g.labelCounts[a] = (g.labelCounts[a] || 0) + 1;
        });
      });
      var rows = Object.keys(groups).map(function (key) {
        var g = groups[key], bestLabel = null, bestN = -1;
        for (var lbl in g.labelCounts) {
          if (g.labelCounts[lbl] > bestN) { bestLabel = lbl; bestN = g.labelCounts[lbl]; }
        }
        return { value: key, label: bestLabel, count: g.count, sortKey: surnameKey(bestLabel) };
      }).sort(function (a, b) {
        // Primary: works descending. Secondary: surname collation (da).
        return b.count - a.count || a.sortKey.localeCompare(b.sortKey, 'da');
      });
      FacetOverlay.attach(
        host,
        function (expanded, sortMode) { return buildCappedFacetHtml(host, 'data-author', rows, expanded, sortMode); },
        updateFacetAvailability
      );
    });

    // Sted — data-facet-source="place", populated from WORKS_EXTRA.place
    // (build_works_extra.py's place_from_billedkunst_title() /
    // place_from_teater_title() — "City" or "City — Venue"). Sorted purely
    // alphabetically (da collator) on the label itself, per CLAUDE.md-adjacent
    // convention set for this facet: because every value starts with its
    // city, a plain alphabetical sort already clusters every venue directly
    // under its city ("Firenze" next to "Firenze — Uffizi" next to
    // "Firenze — Pitti", then "München", …) with no separate city/venue sort
    // key needed — unlike Kunstner/Komponist above, this is NOT ranked by
    // count, so the top-20-before-"Vis alle" cutoff is the first 20
    // alphabetically rather than the 20 most-used places.
    document.querySelectorAll('.facet-panel [data-facet-source="place"]').forEach(function (host) {
      var counts = {};
      ALL.forEach(function (w) {
        if (!w.place) return;
        counts[w.place] = (counts[w.place] || 0) + 1;
      });
      var rows = Object.keys(counts)
        .map(function (p) { return { value: p, label: p, count: counts[p] }; })
        .sort(function (a, b) {
          return placeCollator ? placeCollator.compare(a.value, b.value)
                                : (a.value < b.value ? -1 : a.value > b.value ? 1 : 0);
        });
      FacetOverlay.attach(
        host,
        function (expanded, sortMode) { return buildCappedFacetHtml(host, 'data-place', rows, expanded, sortMode); },
        updateFacetAvailability
      );
    });
  }

  renderFacetLists();

  // Cross-page/URL-hash facet activation — the subsection cards (and
  // bibliotek.html's H2/H3 overview rows) link to "#h3-skulptur" and the
  // like, and both a bare visit to that URL *and* a click on the card
  // should land with the matching H3 facet ticked, not just scroll.
  // window.CATEGORY_H3_SLUGS (declared per-page, alongside
  // CATEGORY_WING/CATEGORY_LABEL) maps each slug to the facet it names —
  // the slugs aren't a mechanical transform of the H3 label (they're
  // hand-picked short names), so this is a lookup table, not a slugify
  // function. A value is either the H3 label on its own, or {h2, h3} where
  // the label alone is ambiguous (bibliotek.html carries "Digte" and
  // "Samlede og blandede Skrifter" under both H2s).
  var h3Slugs = window.CATEGORY_H3_SLUGS;

  function boxForSlug(slug) {
    var v = h3Slugs && h3Slugs[slug];
    if (!v) return null;
    var h3 = (typeof v === 'string') ? v : v.h3;
    var h2 = (typeof v === 'string') ? null : v.h2;
    var sel = '.facet-panel input[data-h3="' + CSS.escape(String(h3)) + '"]';
    if (h2) sel += '[data-h2="' + CSS.escape(String(h2)) + '"]';
    return document.querySelector(sel);
  }

  // The subsection cards, and bibliotek.html's H2/H3 overview, quote their
  // own subtotals above the catalogue. Those were hand-typed and had drifted
  // from the data — the overview claimed 288 Eventyr where WORKS_EXTRA holds
  // 286, and both its H2 group totals were out by dozens — so they are
  // filled from the same array the facets count, for the same reason facet
  // counts are never typed by hand: a number that can drift, will.
  //
  //   <span data-count-for="h3-eventyr">        ← slug, via CATEGORY_H3_SLUGS
  //     <strong data-count="works">286</strong> poster ·
  //     <span data-count="refs">2.804</span> refs.
  //   </span>
  //   <span data-count-for-h2="H. C. ANDERSEN">  ← a whole H2, for a header
  //   <div data-count-for-wing>                  ← the wing total, for the hero
  //
  // Only the numerals are replaced: the wording around them stays in the
  // markup, per page and per language, and the numbers committed there are
  // the no-JS fallback.
  function countsFor(h2, h3) {
    var works = 0, refs = 0;
    for (var i = 0; i < ALL.length; i++) {
      if (h2 && ALL[i].h2 !== h2) continue;
      if (h3 && ALL[i].h3 !== h3) continue;
      works++;
      refs += ALL[i].refs;
    }
    return { works: works, refs: refs };
  }

  function renderStaticCounts() {
    var sel = '[data-count-for], [data-count-for-h2], [data-count-for-wing]';
    document.querySelectorAll(sel).forEach(function (host) {
      var wingWide = host.hasAttribute('data-count-for-wing');
      var h2 = host.getAttribute('data-count-for-h2');
      var h3 = null;
      var slug = host.getAttribute('data-count-for');
      if (slug) {
        var v = h3Slugs && h3Slugs[slug];
        if (!v) return;                       // unknown slug: leave the fallback alone
        h3 = (typeof v === 'string') ? v : v.h3;
        h2 = (typeof v === 'string') ? null : v.h2;
      }
      // No h2 and no h3 means "every work in this wing" — but only when the
      // page asked for that, not because a hook was left empty by mistake.
      if (!wingWide && !h2 && !h3) return;
      var c = countsFor(h2, h3);
      var wEl = host.querySelector('[data-count="works"]');
      var rEl = host.querySelector('[data-count="refs"]');
      if (wEl) wEl.textContent = c.works.toLocaleString(LOCALE);
      if (rEl) rEl.textContent = c.refs.toLocaleString(LOCALE);
    });
  }

  renderStaticCounts();

  // Same clearing the Nulstil button does, minus the letter reset — pulled
  // out so a card click can reuse it (see activateSlug).
  function clearFacetBoxes() {
    FacetOverlay.collapseAll();
    (facetPanel ? facetPanel.querySelectorAll(FACET_SEL) : []).forEach(function (cb) { cb.checked = false; });
    // Re-render the capped lists so a value only on screen because it was
    // ticked (see buildCappedFacetHtml) drops back out of the top-N.
    renderFacetLists();
  }

  // Ticks the facet a slug names. `replace` clears every other ticked facet
  // first: clicking a subsection card means "show me this subcategory", not
  // "add it to whatever I already had ticked". An unrecognised slug changes
  // nothing at all — checked before the clear, so a stray hash can't wipe
  // the reader's filters.
  function activateSlug(slug, replace) {
    if (!boxForSlug(slug)) return false;
    if (replace) clearFacetBoxes();
    // Re-resolved after the clear: clearFacetBoxes() repaints the capped
    // facet bodies, which would leave a pre-clear reference detached.
    var box = boxForSlug(slug);
    if (box) box.checked = true;
    return !!box;
  }

  // Activate, re-filter, and bring the reader down to the results the click
  // was asking for. (The slugs have no matching element id on the page, so
  // the browser's own fragment scroll is a no-op — this is what moves.)
  function runSlug(slug) {
    if (!activateSlug(slug, true)) return;
    apply();
    var target = document.getElementById('js-cat-results');
    if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  if (h3Slugs && location.hash) activateSlug(location.hash.replace(/^#/, ''), false);

  if (h3Slugs) {
    // Clicking a card while already on the page only changes the hash — no
    // reload — so the load-time activation above never runs again. That is
    // why those cards did nothing when clicked from the page's own overview.
    window.addEventListener('hashchange', function () {
      runSlug(location.hash.replace(/^#/, ''));
    });

    // ...and a click on the card for the hash already in the URL changes
    // nothing, so no hashchange fires at all. That is a live dead-click
    // (open #h3-balletter, press Nulstil, click Balletter again), so handle
    // it here. Clicks that *do* change the hash are left to the listener
    // above rather than being handled twice.
    document.addEventListener('click', function (ev) {
      var a = ev.target.closest ? ev.target.closest('a[href^="#h3-"]') : null;
      if (!a) return;
      var slug = a.getAttribute('href').slice(1);
      if (!boxForSlug(slug)) return;
      if (location.hash.replace(/^#/, '') !== slug) return;
      ev.preventDefault();
      runSlug(slug);
    });
  }

  // The curated showcase sits directly inside the browse-layout main column,
  // above the catalogue block. When the reader narrows by H2/H3 or by letter,
  // the showcase becomes noise (it doesn't react to facets) and pushes the
  // filtered list below the fold. Hide the showcase header + grid (direct
  // children of the main column) whenever any filter is active; the
  // catalogue's own .cat-block wrapper stays visible alongside the sticky
  // facet-panel.
  var showcaseEls = document.querySelectorAll(
    '.browse-layout > div > .results-header, .browse-layout > div > .result-grid'
  );

  // Wire facet checkboxes for live filtering. Delegated on .facet-panel
  // (rather than bound once per checkbox) because the author/place bodies
  // below are re-rendered by FacetOverlay whenever their "Vis alle" toggle
  // fires — a one-time NodeList.forEach binding would only ever cover the
  // checkboxes that existed at page load, silently going dead on every row
  // FacetOverlay redraws afterwards.
  var facetPanel = document.querySelector('.facet-panel');
  if (facetPanel) {
    facetPanel.addEventListener('change', function (ev) {
      if (ev.target && ev.target.matches && ev.target.matches(FACET_SEL)) apply();
    });
    // The reader switched an AND/OR in the active-filter bar.
    facetPanel.addEventListener('hca:filters-op-change', function () { apply(); });
  }

  // Wire the Nulstil button to clear all facet checkboxes + reset to "Alle".
  // Queried fresh (not the stale NodeList a one-time querySelectorAll would
  // give) for the same reason the change listener above is delegated.
  var clearBtn = document.querySelector('.facet-panel__clear');
  if (clearBtn) {
    clearBtn.addEventListener('click', function () {
      clearFacetBoxes();
      letter = null;
      if (bar) {
        bar.querySelectorAll('a.chip').forEach(function (x, i) {
          x.style.background = i === 0 ? 'var(--color-accent)' : '';
          x.style.color = i === 0 ? '#fff' : '';
        });
      }
      apply();
    });
  }

  apply();
})();
