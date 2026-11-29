// The BTO map: the whole island over URA planning areas at a fixed extent; an exercise toggle;
// a project list (the main way in) and labelled markers; selecting a project zooms to its site
// outline, walking route and MRT exit. Once a project is selected, or the map is zoomed in past
// 3x, a "Show street map" button offers OneMap's Grey tiles; nothing contacts OneMap until the
// visitor presses it (user, 2026-11-26), and the choice lasts only while the page is open
// (nothing is stored). On phones, closing the panel keeps the zoomed map (user, 2026-11-29).
// Ported from the PoC's integrated page (poc_pipeline/web/integrated.js). Reads only the static
// JSON in data/; the only live requests are OneMap tiles and, once a tile has loaded, OneMap's
// logo (LEARNINGS_APPLIED.md Step 6: unmodified Grey tiles, OneMap's attribution verbatim, no
// credentials, no caching, a retry cap, the fallback line and the privacy line).

const W = 900, H = 560;
const FLAT_ORDER = ['2-room Flexi', '3-room', '4-room', '5-room', '3Gen', 'Community Care Apartment'];
const MAX_FAILS = 3;   // consecutive tile failures, with no load in between, before tiles stop
// OneMap's attribution snippet, verbatim from onemap.gov.sg/docs/maps/resources/code-attr.txt
// (checked 2026-10-29).
const ONEMAP_ATTR = '<img src="https://www.onemap.gov.sg/web-assets/images/logo/om_logo.png" style="height:20px;width:20px;"/>&nbsp;<a href="https://www.onemap.gov.sg/" target="_blank" rel="noopener noreferrer">OneMap</a>&nbsp;&copy;&nbsp;contributors&nbsp;&#124;&nbsp;<a href="https://www.sla.gov.sg/" target="_blank" rel="noopener noreferrer">Singapore Land Authority</a>';

function showError(err) {
  console.error(err);
  const e = document.getElementById('error');
  e.hidden = false;
  try { e.textContent = say('load_error'); } catch (_) { e.textContent = ''; }
}

Promise.all(['releases', 'wording', 'planning_areas', 'mrt_exits'].map(n => d3.json(`data/${n}.json`)))
  .then(([releases, wording, areas, exits]) => { setWording(wording); start(releases, areas, exits); })
  .catch(showError);

function start(meta, areaRows, exitRows) {
  document.title = say('page_title');
  d3.selectAll('[data-w]').each(function () { this.textContent = say(this.dataset.w); });
  d3.select('#map').attr('aria-label', say('page_title'));
  d3.select('#close').attr('aria-label', say('close_panel'));
  const link = meta.site_links.find(l => l.link_id === 'eligibility');
  d3.select('#eligibility').attr('href', link.url).text(say('site_link_eligibility'));
  // "© OpenStreetMap contributors" in the attribution links to OSM's copyright page (user,
  // 2026-11-12); the approved wording stays verbatim, only that part becomes the link.
  const osm = meta.site_links.find(l => l.link_id === 'osm_copyright');
  const credit = '© OpenStreetMap contributors', attrib = say('page_attribution');
  const at = attrib.indexOf(credit);
  if (!osm || at < 0) throw new Error('page_attribution: no OpenStreetMap credit to link');
  const attribP = d3.select('[data-w=page_attribution]').text(attrib.slice(0, at));
  attribP.append('a').attr('href', osm.url).attr('target', '_blank').attr('rel', 'noopener noreferrer').text(credit);
  attribP.append('span').text(attrib.slice(at + credit.length));

  // ---------------------------------------------------------------- map, fixed extent
  const areas = { type: 'FeatureCollection', features: areaRows.map(a => ({ type: 'Feature', properties: { name: a.name }, geometry: a.outline })) };
  const bad = areas.features.filter(f => d3.geoArea(f) > 2 * Math.PI);
  if (bad.length) throw new Error('Planning areas with wrong winding: ' + bad.map(f => f.properties.name));
  // Fitted once to the planning areas, never to a release's projects: the extent stays fixed.
  const projection = d3.geoMercator().fitExtent([[8, 8], [W - 8, H - 8]], areas);
  const path = d3.geoPath(projection);
  const svg = d3.select('#map').attr('viewBox', `0 0 ${W} ${H}`);
  const world = svg.append('g');
  const tileG = world.append('g').attr('class', 'tiles');
  world.append('g').selectAll('path').data(areas.features).join('path')
    .attr('class', 'area').attr('d', path).append('title').text(f => titleCase(f.properties.name));
  const outlineG = world.append('g');
  const routeG = world.append('g');
  const exitG = world.append('g').attr('opacity', 0);
  exitG.selectAll('circle').data(exitRows).join('circle').attr('class', 'mrt')
    .attr('cx', e => projection([e.lon, e.lat])[0]).attr('cy', e => projection([e.lon, e.lat])[1])
    .append('title').text(e => `${titleCase(e.station_name)}, ${e.exit_code}`);
  const markG = world.append('g');

  // ---------------------------------------------------------------- tiles (Step 6)
  // tilesShown: zoomed in far enough for tiles; optIn: the visitor pressed "Show street map";
  // siteOn: a project's site and route are drawn. The button shows as soon as a project is
  // selected, before the zoom gets past 3x (user, 2026-11-29); tiles still draw only past 3x.
  let fails = 0, tilesOff = false, tilesLoaded = false, tilesShown = false, attrIn = false, optIn = false, siteOn = false;
  function tileState() {
    const ok = optIn && tilesShown && !tilesOff && tilesLoaded;
    const offered = (tilesShown || siteOn) && !tilesOff;
    svg.classed('tiled', ok);
    d3.select('#om-credit').attr('hidden', ok ? null : true);
    d3.select('#tiles-off').attr('hidden', optIn && tilesShown && tilesOff ? null : true);
    d3.select('#street-map').attr('hidden', offered ? null : true);
    d3.select('#street-map-btn').attr('aria-pressed', optIn);
    d3.select('#street-map-label').text(say(optIn ? 'tiles_hide' : 'tiles_show'));
    // The privacy line, beside the button (wide screens) or below the map (narrow: style.css).
    d3.select('#street-map-note').attr('hidden', optIn ? true : null);
    d3.select('#street-map-note-below').attr('hidden', offered && !optIn ? null : true);
  }
  d3.select('#street-map-btn').on('click', () => {
    optIn = !optIn;
    if (!optIn) tilesLoaded = false;
    drawTiles(d3.zoomTransform(svg.node()));
  });
  // Only tiles still on the map count: zooming removes tiles mid-load, and Chrome then fires
  // error (a cancelled load, not a failure) or load on the detached element.
  function tileLoaded() {
    if (!this.isConnected) return;
    d3.select(this).attr('visibility', null);
    if (!attrIn) {   // OneMap's snippet (and its logo request) only once a tile has loaded
      d3.select('#om-credit').append('div').attr('id', 'om-attr').html(ONEMAP_ATTR);
      attrIn = true;
    }
    fails = 0; tilesLoaded = true; tileState();
  }
  function tileFailed() {
    if (!this.isConnected) return;
    d3.select(this).attr('visibility', 'hidden');
    if (++fails >= MAX_FAILS && !tilesOff) { tilesOff = true; tileG.selectAll('image').remove(); }
    tileState();
  }
  const tileLon = (x, z) => x / 2 ** z * 360 - 180;
  const tileLat = (y, z) => Math.atan(Math.sinh(Math.PI * (1 - 2 * y / 2 ** z))) * 180 / Math.PI;
  function drawTiles(t) {
    const zExact = Math.log2(projection.scale() * t.k * 2 * Math.PI / 256);
    const z = Math.max(11, Math.min(19, Math.round(zExact)));
    tilesShown = t.k > 3;
    tileState();
    if (!tilesShown || tilesOff || !optIn) { tileG.selectAll('image').remove(); return; }
    const [lon0, lat0] = projection.invert(t.invert([0, 0]));
    const [lon1, lat1] = projection.invert(t.invert([W, H]));
    const n = 2 ** z, tx = lon => Math.floor((lon + 180) / 360 * n);
    const ty = lat => { const r = lat * Math.PI / 180; return Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n); };
    const tiles = [];
    for (let x = tx(lon0); x <= tx(lon1); x++) for (let y = ty(lat0); y <= ty(lat1); y++) {
      const [x0, y0] = projection([tileLon(x, z), tileLat(y, z)]);
      const [x1, y1] = projection([tileLon(x + 1, z), tileLat(y + 1, z)]);
      tiles.push({ key: `${z}/${x}/${y}`, x0, y0, w: x1 - x0, h: y1 - y0 });
    }
    const pad = 1 / t.k;  // overlap hides hairline seams
    tileG.selectAll('image').data(tiles, d => d.key).join(enter => enter.append('image')
        .on('load', tileLoaded).on('error', tileFailed))
      .attr('href', d => `https://www.onemap.gov.sg/maps/tiles/Grey/${d.key}.png`)
      .attr('x', d => d.x0).attr('y', d => d.y0)
      .attr('width', d => d.w + pad).attr('height', d => d.h + pad);
  }

  // ---------------------------------------------------------------- zoom
  let k = 1;
  function restyle() {
    markG.selectAll('circle.marker').attr('r', 7 / k).style('stroke-width', `${2 / k}px`);
    markG.selectAll('text.label').attr('x', d => d.x + d.dx / k).attr('y', d => d.y + d.dy / k)
      .style('font-size', `${12 / k}px`).style('stroke-width', `${3 / k}px`);
    markG.selectAll('line.leader').attr('x1', d => d.x).attr('y1', d => d.y)
      .attr('x2', d => d.x + (d.dx - 3) / k).attr('y2', d => d.y + (d.dy - 4) / k).style('stroke-width', `${1 / k}px`);
    exitG.attr('opacity', k > 6 ? 1 : 0).selectAll('circle').attr('r', 4 / k);
    routeG.selectAll('circle').attr('r', 5 / k);
    routeG.selectAll('text.exit-label').style('font-size', `${12 / k}px`).style('stroke-width', `${3 / k}px`).attr('dx', 8 / k).attr('dy', 4 / k);
    routeG.selectAll('text.walk-label').style('font-size', `${14 / k}px`).style('stroke-width', `${4 / k}px`).attr('dx', 10 / k).attr('dy', 5 / k);
  }
  const zoom = d3.zoom().scaleExtent([1, 300]).translateExtent([[0, 0], [W, H]])
    .on('zoom', e => { k = e.transform.k; world.attr('transform', e.transform); restyle(); drawTiles(e.transform);
      d3.select('#reset').attr('hidden', k > 1.01 ? null : true); });
  svg.call(zoom);
  const home = () => svg.transition().duration(700).call(zoom.transform, d3.zoomIdentity);
  // "Whole island" also clears a route left on the map after closing the panel on a phone.
  d3.select('#reset').on('click', () => { if (!selected) clearRoute(); home(); });

  // ---------------------------------------------------------------- releases and toggle
  const releases = meta.releases;
  const cache = {};
  const load = r => cache[r] || (cache[r] = d3.json(`data/${r}.json`));
  const launched = releases.filter(r => r.state !== 'preview');
  const defaultRelease = (launched[0] || releases[0]).release;   // newest launched (user, 2026-11-07)
  const opts = d3.select('#toggle-options').selectAll('label').data(releases).join('label').attr('class', 'toggle-option');
  opts.append('input').attr('type', 'radio').attr('name', 'exercise').attr('value', r => r.release)
    .on('change', (e, r) => showRelease(r.release));
  opts.append('span').text(r => r.label);
  opts.filter(r => r.state === 'preview').append('span').attr('class', 'badge preliminary').text(label('preliminary_label'));

  let current = null, doc = null, selected = null, items = [];
  const panel = d3.select('#panel'), list = d3.select('#list-section');

  function itemsFor(d) {
    if (d.preview) return d.preview.map(r => ({ id: r.project_id || `${d.release}_preview_${r.preview_seq}`, name: r.project_name || r.town,
      town: r.town, cls: null, flats: (r.flat_types || '').split(' | ').filter(Boolean), row: r, preview: true }));
    return d.projects.map(p => ({ id: p.project_id, name: p.projects.project_name, town: p.projects.town,
      cls: p.projects.classification, flats: [...new Set(p.flat_types.map(f => f.flat_type))], row: p }));
  }

  function showRelease(r, then) {
    closePanel(false);
    clearRoute();
    current = r;
    d3.selectAll('input[name=exercise]').property('checked', d => d.release === r);
    load(r).then(d => {
      if (current !== r) return;
      doc = d; items = itemsFor(d);
      d3.select('#credits').html(creditsHtml(d));
      drawFilter(); drawProjects(); applyFilter();
      if (then) then();
    }).catch(showError);
  }

  // ---------------------------------------------------------------- flat-type filter
  const filter = d3.select('#flat-filter').on('change', applyFilter);
  function drawFilter() {
    const was = filter.property('value');
    const types = [...new Set(items.flatMap(i => i.flats))]
      .sort((a, b) => (FLAT_ORDER.indexOf(a) + 1 || 99) - (FLAT_ORDER.indexOf(b) + 1 || 99));
    filter.selectAll('option').data([''].concat(types)).join('option')
      .attr('value', t => t).text(t => t || say('flat_filter_all'));
    filter.property('value', types.includes(was) ? was : '');
  }
  const matches = i => { const t = filter.property('value'); return !t || i.flats.includes(t); };
  function applyFilter() {
    const t = filter.property('value');
    d3.select('#project-list').selectAll('li').attr('hidden', i => matches(i) ? null : true);
    markG.selectAll('g.mark').classed('dim', d => !matches(d.i))
      .select('circle').attr('tabindex', d => matches(d.i) ? 0 : -1).attr('aria-hidden', d => matches(d.i) ? null : true);
    d3.selectAll('#panel-body .card').classed('match', function () { return !!t && this.dataset.flat.split('|').includes(t); });
  }

  // ---------------------------------------------------------------- list and markers
  function drawProjects() {
    const byId = Object.fromEntries(items.map(i => [i.id, i]));
    // Outlines (launched releases only: previews have no location)
    outlineG.selectAll('path').data(items.filter(i => !i.preview), i => i.id).join('path')
      .attr('class', 'outline').attr('d', i => path(forD3(i.row.site_outlines.outline)))
      .attr('fill', i => colour(i.cls)).attr('stroke', i => colour(i.cls));
    const pts = items.filter(i => !i.preview).map(i => {
      const [x, y] = projection([i.row.site_locations.lon, i.row.site_locations.lat]); return { i, x, y };
    });
    placeLabels(pts);
    pts.forEach(d => { d.dx = d.lx - d.x; d.dy = d.ly - d.y; });
    const marks = markG.selectAll('g.mark').data(pts, d => d.i.id).join(enter => {
      const g = enter.append('g').attr('class', 'mark');
      g.append('line').attr('class', 'leader');
      g.append('circle').attr('class', 'marker').attr('role', 'button');
      g.append('text').attr('class', 'label');
      return g;
    });
    marks.select('circle').attr('cx', d => d.x).attr('cy', d => d.y).attr('fill', d => colour(d.i.cls))
      .attr('aria-label', d => `${d.i.name}, ${d.i.town}, ${d.i.cls}`)
      .on('click', (e, d) => select(d.i))
      .on('keydown', (e, d) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(d.i); } });
    marks.select('text').text(d => d.i.name).on('click', (e, d) => select(d.i));
    restyle();

    const lis = d3.select('#project-list').selectAll('li').data(items, i => i.id).join(enter => {
      const li = enter.append('li');
      li.append('button').attr('type', 'button');
      return li;
    });
    lis.select('button').attr('data-id', i => i.id).on('click', (e, i) => select(i)).html(i => `
      <span class="dot ${i.preview ? 'dot-preview' : ''}" style="${i.cls ? `background:${colour(i.cls)}` : ''}"></span>
      <span class="name">${esc(i.name)}</span>
      <span class="town">${esc(i.town)}${i.cls ? ' · ' + esc(i.cls) : ''}${i.preview ? ` <span class="badge preliminary">${esc(label('preliminary_label'))}</span>` : ''}</span>`);
    lis.order();
    return byId;
  }

  // Arrow keys move through the list; Home and End jump to its ends.
  d3.select('#project-list').on('keydown', e => {
    const buttons = [...document.querySelectorAll('#project-list li:not([hidden]) button')];
    const at = buttons.indexOf(document.activeElement);
    if (at < 0) return;
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: buttons.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    buttons[Math.max(0, Math.min(buttons.length - 1, to))].focus();
  });

  // ---------------------------------------------------------------- selection
  function select(i) {
    selected = i;
    routeG.selectAll('*').remove();
    siteOn = !i.preview;
    tileState();
    if (i.preview) {
      d3.select('#panel-body').html(previewPanelHtml(i.row));
    } else {
      const p = i.row, r = p.walk_routes, w = p.walk_to_mrt;
      routeG.append('path').attr('class', 'gap').attr('d', path(r.start_leg));
      routeG.append('path').attr('class', 'route').attr('d', path(r.network_route));
      routeG.append('path').attr('class', 'gap').attr('d', path(r.end_leg));
      const exit = r.end_leg.coordinates[1];
      const [ex, ey] = projection(exit);
      routeG.append('circle').attr('class', 'mrt chosen').attr('cx', ex).attr('cy', ey);
      routeG.append('text').attr('class', 'exit-label').attr('x', ex).attr('y', ey)
        .text(`${titleCase(w.station_name).replace(' MRT Station', '')} ${w.exit_code}`);
      // The walk time, on the route at the halfway point of the whole walk (user, 2026-11-08).
      if (w.walk_minutes !== null && w.walk_metres !== null) {
        const [mx, my] = halfway([r.start_leg, r.network_route, r.end_leg].flatMap((l, n) =>
          (n ? l.coordinates.slice(1) : l.coordinates).map(c => projection(c))));
        routeG.append('text').attr('class', 'walk-label').attr('x', mx).attr('y', my)
          .text(say('walk_map_label', { minutes: w.walk_minutes, metres: d3.format(',')(w.walk_metres) }));
      }
      // Zoom to the site outline, the route and the exit together.
      const [[x0, y0], [x1, y1]] = path.bounds({ type: 'GeometryCollection',
        geometries: [forD3(p.site_outlines.outline), r.start_leg, r.network_route, r.end_leg] });
      const scale = Math.min(300, 0.75 / Math.max((x1 - x0) / W, (y1 - y0) / H));
      const t = d3.zoomIdentity.translate(W / 2, H / 2).scale(scale).translate(-(x0 + x1) / 2, -(y0 + y1) / 2);
      svg.transition().duration(900).call(zoom.transform, t);
      d3.select('#panel-body').html(panelHtml(p, doc));
    }
    markG.selectAll('g.mark').classed('selected', d => d.i === i);
    list.attr('hidden', true); panel.attr('hidden', null);
    document.body.classList.add('panel-open');
    history.replaceState(null, '', '#' + i.id);
    applyFilter(); restyle();
    document.getElementById('panel').focus({ preventScroll: true });
  }
  function clearRoute() {
    routeG.selectAll('*').remove();
    markG.selectAll('g.mark').classed('selected', false);
    siteOn = false;
    tileState();
  }
  // Phones: the panel is a full-screen sheet over the map, so closing it keeps the map zoomed
  // into the project, with its route and the street-map button in view; "Whole island" goes
  // back (user, 2026-11-29). Wider screens show the map beside the panel and zoom home.
  const narrow = window.matchMedia('(max-width: 760px)');
  function closePanel(zoomHome = true) {
    if (!selected) return;
    const was = selected;
    selected = null;
    panel.attr('hidden', true); list.attr('hidden', null);
    document.body.classList.remove('panel-open');
    history.replaceState(null, '', location.pathname + location.search);
    const b = document.querySelector(`#project-list button[data-id="${CSS.escape(was.id)}"]`);
    if (zoomHome && narrow.matches && !was.preview) {
      if (b) b.focus({ preventScroll: true });
      document.getElementById('map-box').scrollIntoView({ block: 'start' });
      return;
    }
    clearRoute();
    if (zoomHome) {
      home();
      if (b) b.focus();
    } else {
      svg.call(zoom.transform, d3.zoomIdentity);
    }
  }
  d3.select('#close').on('click', () => closePanel());
  d3.select(document).on('keydown', e => { if (e.key === 'Escape' && selected) closePanel(); });
  // "Show full range" buttons in the resale section.
  d3.select('#panel-body').on('click', e => {
    const b = e.target.closest('.link-button');
    if (!b) return;
    const open = b.getAttribute('aria-expanded') !== 'true';
    b.setAttribute('aria-expanded', open);
    b.textContent = open ? b.dataset.hide : b.dataset.show;
    document.getElementById(b.getAttribute('aria-controls')).hidden = !open;
  });

  // ---------------------------------------------------------------- start: hash or default
  function fromHash() {
    const id = decodeURIComponent(location.hash.slice(1));
    const rel = releases.find(r => id.startsWith(r.release + '_'));
    if (!id || !rel) return false;
    showRelease(rel.release, () => { const i = items.find(x => x.id === id); if (i) select(i); });
    return true;
  }
  window.addEventListener('hashchange', fromHash);
  if (!fromHash()) showRelease(defaultRelease);
}

// d3-geo reads an anticlockwise ring as the whole globe minus the shape. OSM outlines come in
// either order, so a ring whose area exceeds a hemisphere is drawn reversed: same points,
// opposite order (presentation only; the data is unchanged).
function forD3(geom) {
  const fix = poly => poly.map(ring => d3.geoArea({ type: 'Polygon', coordinates: [ring] }) > 2 * Math.PI ? [...ring].reverse() : ring);
  if (geom.type === 'Polygon') return { type: 'Polygon', coordinates: fix(geom.coordinates) };
  if (geom.type === 'MultiPolygon') return { type: 'MultiPolygon', coordinates: geom.coordinates.map(fix) };
  return geom;
}

// The point halfway along a projected polyline, by length.
function halfway(pts) {
  const seg = pts.slice(1).map((p, i) => Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1]));
  let left = d3.sum(seg) / 2;
  for (let i = 0; i < seg.length; i++) {
    if (left <= seg[i] && seg[i] > 0) {
      const t = left / seg[i];
      return [pts[i][0] + t * (pts[i + 1][0] - pts[i][0]), pts[i][1] + t * (pts[i + 1][1] - pts[i][1])];
    }
    left -= seg[i];
  }
  return pts[pts.length - 1];
}

// Labels sit to the right of their marker; any that would overlap one above are pushed down,
// with a leader line back to the marker (PoC). No clustering.
function placeLabels(pts) {
  const lineH = 15;
  [...pts].sort((a, b) => a.y - b.y).forEach((d, i, arr) => {
    d.lx = d.x + 12; d.ly = d.y + 4;
    for (const o of arr.slice(0, i)) {
      if (Math.abs(o.lx - d.lx) < 140 && d.ly - o.ly < lineH) d.ly = o.ly + lineH;
    }
  });
}
