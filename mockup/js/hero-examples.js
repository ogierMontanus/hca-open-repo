/* hero-examples.js — the illustrated example pane at the top of a wing page.
 *
 * Renders one card per work that HAS a hero image, most-referenced first,
 * `limit` at a time with a "Vis flere" button for the rest. Driven entirely
 * by WORKS_EXTRA, so the pane cannot drift out of
 * sync with the data the way the previous hand-written cards did.
 *
 * Two rules this enforces that the hand-written markup could not:
 *
 *   1. Only works with a hero image appear. A card with no picture was
 *      rendering as an empty grey box with the Reg-id in it — visually the
 *      loudest thing on the page while carrying the least. Images are local
 *      thumbnails (img/works/, scripts/build_mockup/fetch_work_images.py)
 *      from the hand-verified data/curated/works_wikidata.csv and from
 *      Søren Dall Hansen's kunstnerregister links (exact museum/Wikidata
 *      ids — data/curated/work_image_sources.csv).
 *   2. If a hero image fails to load (a Commons file renamed or deleted), the
 *      card removes itself rather than leaving a broken frame behind.
 *
 * Markup note: the card is a <div> with a stretched <a class="result-card__link">
 * behind it, not an <a> wrapping everything. An <a> may not contain another
 * <a> — the previous markup nested the Wikidata badge inside the card link,
 * and the HTML parser resolved that by closing the card early, which is what
 * tore the grid apart (image in one cell, title in the next). Chip links sit
 * above the stretched link via .result-card__chip-link. Same technique as
 * .landing-card__link on the front page.
 */
window.HeroExamples = (function () {
  'use strict';

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }

  function card(w) {
    var chips = '';
    if (w.wd) {
      chips += '<a href="https://www.wikidata.org/wiki/' + esc(w.wd) + '" ' +
        'class="chip result-card__chip-link" ' +
        'style="font-size:0.65rem;background:#edf4fb;border-color:#93bcd9;color:#2a5e8a" ' +
        'target="_blank" rel="noopener noreferrer">wd:' + esc(w.wd) + '</a>';
    }
    if (w.refs) {
      chips += '<span style="font-size:0.7rem;color:var(--color-text-muted)">' +
        w.refs + ' ref' + (w.refs === 1 ? '.' : 's.') + '</span>';
    }
    var meta = [w.author, w.h3].filter(Boolean).map(esc).join(' · ');
    return '<div class="result-card">' +
      '<a href="work.html?reg=' + esc(w.rid) + '" class="result-card__link" ' +
      'title="' + esc(w.title) + '"></a>' +
      '<div class="result-card__thumb" style="padding:0;overflow:hidden">' +
      '<img src="' + esc(w.image) + '" alt="' + esc(w.title) + '" loading="lazy"></div>' +
      '<div class="result-card__body">' +
      '<div class="result-card__title">' + esc(w.title) + '</div>' +
      '<div class="result-card__meta">' + meta + '</div>' +
      '<div class="result-card__chips">' + chips + '</div></div></div>';
  }

  function render(container, opts) {
    opts = opts || {};
    if (!container || typeof WORKS_EXTRA === 'undefined') return null;
    var wing = opts.wing;
    var limit = opts.limit || 12;

    var all = [];
    for (var rid in WORKS_EXTRA) {
      if (!WORKS_EXTRA.hasOwnProperty(rid)) continue;
      var w = WORKS_EXTRA[rid];
      if (!w.image) continue;                       // rule 1
      if (wing && w.wing !== wing) continue;
      all.push({ rid: rid, title: w.title, author: w.author, h3: w.h3,
                 image: w.image, wd: w.wd, refs: w.refs || 0 });
    }
    if (!all.length) { container.innerHTML = ''; return { shown: 0, groups: 0 }; }

    all.sort(function (a, b) { return b.refs - a.refs; });

    // Shown `limit` cards at a time (most-referenced first); a "Vis flere"
    // button below the grid appends the next batch until all are shown.
    var shown = 0, more = null;
    function report() {
      if (opts.onChange) opts.onChange({ shown: shown, total: all.length });
    }
    function showNext() {
      var next = all.slice(shown, shown + limit);
      var wrap = document.createElement('div');
      wrap.innerHTML = next.map(card).join('');
      Array.prototype.slice.call(wrap.children).forEach(function (el) {
        // Rule 2 — a hero image that 404s takes its card with it.
        var img = el.querySelector('img');
        if (img) img.addEventListener('error', function () {
          el.remove();
          if (!container.querySelector('.result-card') && opts.onEmpty) opts.onEmpty();
        });
        container.appendChild(el);
      });
      shown += next.length;
      if (more) more.style.display = shown < all.length ? '' : 'none';
      report();
    }

    container.innerHTML = '';
    var oldMore = container.nextElementSibling;
    if (oldMore && oldMore.hasAttribute('data-hero-more')) oldMore.remove();
    more = document.createElement('div');
    more.setAttribute('data-hero-more', '');
    more.style.cssText = 'display:flex;justify-content:center;margin-top:var(--sp5)';
    more.innerHTML = '<button type="button" class="layout-switcher__btn" style="padding:7px 20px">' +
      esc(opts.moreLabel || 'Vis flere') + '</button>';
    more.firstChild.addEventListener('click', showNext);
    container.insertAdjacentElement('afterend', more);
    showNext();

    return { shown: shown, total: all.length };
  }

  return { render: render };
})();
