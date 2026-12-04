/* kort-works.js — BILLEDKUNST works on kort.html, at the coordinates of
 * Søren Dall-Hansen's kunstnerregister (data/works-geo.js, built by
 * scripts/build_mockup/build_works_extra.py).
 *
 * Two optional layers (checkboxes, off by default so the ~2,400 place pins stay
 * readable): "Værker" (the artworks) and "Museer og kunstsamlinger" (the
 * museum/collection entries of the work register, same Søren coordinates).
 * One marker per distinct coordinate; the popup lists every work
 * hanging there. Square pins, so they are never mistaken for the round place
 * pins: solid = status "Identificeret", dashed = any approximate status
 * (Ca. placering, Bypunkt, På Andersens tid …). Works with a second position
 * (lat2/lon2, "To steder") get a marker at both.
 *
 * Deep link: kort.html#work=Reg002595 switches the layer on, zooms to the
 * work's marker and opens its popup (work.html → "Vis på kortet").
 *
 * Museums get diamond pins (kind "museum" in works-geo.js).
 *
 * Public API: KortWorks.init(map) → { focus(rid) } | null. Without
 * WORKS_GEO or the control span #kort-works-ctl the page is unchanged.
 */
window.KortWorks = (function () {
  'use strict';

  var EN = document.documentElement.lang === 'en';
  var T = EN
    ? { layer: 'Visual art', museums: 'Museums and art collections', works: 'works', museum: 'museum / art collection', collections: 'collections', sure: 'identified position', approx: 'approximate position',
        second: 'second position', open: 'Open work page →', refs: 'refs.', at: 'at' }
    : { layer: 'Billedkunst', museums: 'Museer og kunstsamlinger', works: 'værker', museum: 'museum / kunstsamling', collections: 'samlinger', sure: 'sikker placering', approx: 'omtrentlig placering',
        second: 'anden placering', open: 'Åbn værkside →', refs: 'refs.', at: 'på' };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function pinIcon(approx, museum) {
    return L.divIcon({
      className: '', html: '<i class="kort-pin kort-pin--' + (museum ? 'museum' : 'work' + (approx ? ' kort-pin--work-approx' : '')) + '"></i>',
      iconSize: [14, 14], iconAnchor: [7, 7], popupAnchor: [0, -9]
    });
  }

  function clusterIcon(museum) {
    return function (c) {
      var n = c.getAllChildMarkers().length;
      var size = n < 10 ? 32 : (n < 100 ? 38 : 44);
      return L.divIcon({
        className: '',
        html: '<div class="kort-cluster kort-cluster--' + (museum ? 'museum' : 'work') + '" style="width:' + size + 'px;height:' + size + 'px"><span>' + n + '</span></div>',
        iconSize: [size, size]
      });
    };
  }

  function init(map) {
    var ctl = document.getElementById('kort-works-ctl');
    if (!ctl || typeof WORKS_GEO === 'undefined' || !WORKS_GEO.length) return null;
    var fmt = function (n) { return n.toLocaleString(EN ? 'en-GB' : 'da-DK'); };

    // One layer per kind. Group by coordinate (5 decimals ≈ 1 m): every site
    // becomes one marker.
    function makeLayer(museum) {
      var sites = Object.create(null), order = [], n = 0;
      function add(w, lat, lon, second) {
        var key = lat.toFixed(5) + ',' + lon.toFixed(5);
        if (!sites[key]) { sites[key] = { lat: lat, lon: lon, items: [] }; order.push(key); }
        sites[key].items.push({ w: w, second: second });
      }
      WORKS_GEO.forEach(function (w) {
        if ((w.kind === 'museum') !== museum) return;
        n++;
        add(w, w.lat, w.lon, false);
        if (typeof w.lat2 === 'number' && typeof w.lon2 === 'number') add(w, w.lat2, w.lon2, true);
      });

      function popupHtml(site, targetRid) {
        var items = site.items.slice().sort(function (a, b) {
          if (a.w.rid === targetRid) return -1;
          if (b.w.rid === targetRid) return 1;
          return (b.w.refs || 0) - (a.w.refs || 0);
        });
        var multi = items.length > 1;
        var head = multi
          ? '<strong>' + esc(items[0].w.city || '') + '</strong> <span class="kort-works-pop__n">· ' + items.length + ' ' + (museum ? T.collections : T.works) + '</span>'
          : '<strong>' + esc(museum ? (items[0].w.city || items[0].w.title) : (items[0].w.venue || items[0].w.title)) + '</strong>';
        var html = '<div class="kort-works-pop">' + head + '<ul class="kort-works-pop__list">';
        items.forEach(function (it) {
          var w = it.w;
          html += '<li' + (w.rid === targetRid ? ' class="is-target"' : '') + '>' +
            (w.image ? '<img src="' + esc(w.image) + '" alt="" width="40" height="40" loading="lazy">' : '') +
            '<span><a href="work.html?reg=' + esc(w.rid) + '">' + esc(w.title) + '</a>' +
            (w.artist ? '<br><span class="kort-works-pop__meta">' + esc(w.artist) + '</span>' : '') +
            (multi && w.venue ? '<br><span class="kort-works-pop__meta">' + esc(w.venue) + '</span>' : '') +
            '<br><span class="kort-works-pop__meta">' + esc(museum ? T.museum : (w.status || '')) +
            (it.second ? ' · ' + T.second : '') +
            (w.refs ? ' · ' + w.refs + ' ' + T.refs : '') + '</span></span></li>';
        });
        return html + '</ul></div>';
      }

      var group = L.markerClusterGroup({
        showCoverageOnHover: false, spiderfyOnMaxZoom: true, maxClusterRadius: 40, iconCreateFunction: clusterIcon(museum)
      });
      var markerByRid = Object.create(null);
      order.forEach(function (key) {
        var site = sites[key];
        var approx = site.items.every(function (it) { return it.w.status !== 'Identificeret'; });
        var m = L.marker([site.lat, site.lon], { title: site.items[0].w.venue || site.items[0].w.title, icon: pinIcon(approx, museum) });
        m.bindPopup(function () { return popupHtml(site, m._targetRid); }, { maxWidth: 320, minWidth: 220 });
        group.addLayer(m);
        site.items.forEach(function (it) { if (!markerByRid[it.w.rid]) markerByRid[it.w.rid] = m; });
      });
      return { group: group, markerByRid: markerByRid, n: n };
    }

    var layers = { work: makeLayer(false), museum: makeLayer(true) };
    var ids = { work: 'kort-works-on', museum: 'kort-museums-on' };

    function check(kind, label, legend) {
      return '<label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="' + ids[kind] + '"> ' +
        label + ' (' + fmt(layers[kind].n) + ')</label>' + legend;
    }
    var pin = function (cls) { return '<i class="kort-pin ' + cls + '" aria-hidden="true"></i>'; };
    ctl.innerHTML =
      '<span>·</span><strong style="font-weight:600">' + T.layer + ':</strong>' +
      check('work', T.works.charAt(0).toUpperCase() + T.works.slice(1),
        '<span class="kort-legend" aria-label="' + (EN ? 'Key, artworks' : 'Forklaring, værker') + '">' +
        '<span class="kort-legend__item">' + pin('kort-pin--work') + T.sure + '</span>' +
        '<span class="kort-legend__item">' + pin('kort-pin--work kort-pin--work-approx') + T.approx + '</span></span>') +
      check('museum', T.museums, '<span class="kort-legend"><span class="kort-legend__item">' + pin('kort-pin--museum') + '</span></span>');
    ctl.hidden = false;

    function setOn(kind, on) {
      var box = document.getElementById(ids[kind]), g = layers[kind].group;
      box.checked = on;
      if (on && !map.hasLayer(g)) map.addLayer(g);
      if (!on && map.hasLayer(g)) map.removeLayer(g);
    }
    Object.keys(ids).forEach(function (kind) {
      var box = document.getElementById(ids[kind]);
      box.addEventListener('change', function () { setOn(kind, box.checked); });
    });

    function focus(rid) {
      for (var kind in layers) {
        var m = layers[kind].markerByRid[rid];
        if (!m) continue;
        setOn(kind, true);
        m._targetRid = rid;
        layers[kind].group.zoomToShowLayer(m, function () { m.openPopup(); });
        return true;
      }
      return false;
    }

    function fromHash() {
      var mt = /(?:^|&)work=([A-Za-z0-9]+)/.exec((location.hash || '').replace(/^#/, ''));
      if (mt) focus(mt[1]);
    }
    fromHash();
    window.addEventListener('hashchange', fromHash);

    return { focus: focus };
  }

  return { init: init };
})();
