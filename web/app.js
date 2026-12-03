// The BTO map: the whole island over URA planning areas at a fixed extent; an exercise toggle;
// a project list (the main way in) or the exercise table, and labelled markers; selecting a
// project zooms to its site outline, walking route and MRT exit. Once a project is selected, or
// the map is zoomed in past 3x, a "Show street map" button offers OneMap's Grey tiles; nothing
// contacts OneMap until the visitor presses it (user, 2026-11-26), and the choice lasts only
// while the page is open (nothing is stored). On phones an open project shows the map as a strip
// above its details, and closing the details keeps the zoomed map (user, 2026-11-29).
// Ported from the PoC's integrated page (poc_pipeline/web/integrated.js). Reads only the static
// JSON in data/; the only live requests are OneMap tiles and, once a tile has loaded, OneMap's
// logo (LEARNINGS_APPLIED.md Step 6: unmodified Grey tiles, OneMap's attribution verbatim, no
// credentials, no caching, a retry cap, the fallback line and the privacy line).

const W = 900, H = 560;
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
  d3.select('#prev').attr('aria-label', say('prev_project'));
  d3.select('#next').attr('aria-label', say('next_project'));
  d3.select('#sheet-close').attr('aria-label', say('sheet_close'));
  d3.select('#view-switch').attr('aria-label', say('view_switch'));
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
  // k: the zoom; u: map units per CSS pixel, so markers, labels and tap targets keep their
  // screen size whatever the map's width (on a phone the island is 390 px wide: critique F1).
  let k = 1, u = 1;
  const measure = () => { const w = svg.node().getBoundingClientRect().width; u = w > 0 ? W / w : 1; };
  function restyle() {
    const s = u / k;
    markG.selectAll('circle.marker').attr('r', 7 * s).style('stroke-width', `${2 * s}px`);
    markG.selectAll('circle.hit').attr('r', 12 * s);
    markG.selectAll('circle.ring').attr('r', 11.5 * s).style('stroke-width', `${2.5 * s}px`);
    markG.selectAll('text.label').attr('x', d => d.x + d.dx * u / k).attr('y', d => d.y + d.dy * u / k)
      .style('font-size', `${(u > 1.5 ? 11 : 12.5) * s}px`).style('stroke-width', `${3 * s}px`);
    markG.selectAll('line.leader').attr('x1', d => d.x).attr('y1', d => d.y)
      .attr('x2', d => d.x + (d.dx - 3) * u / k).attr('y2', d => d.y + (d.dy - 4) * u / k).style('stroke-width', `${1 * s}px`);
    exitG.attr('opacity', k > 6 ? 1 : 0).selectAll('circle').attr('r', 4 * s);
    routeG.selectAll('circle').attr('r', 5 * s);
    routeG.selectAll('text.exit-label').style('font-size', `${12 * s}px`).style('stroke-width', `${3 * s}px`).attr('dx', 8 * s).attr('dy', 4 * s);
    routeG.selectAll('text.walk-label').style('font-size', `${14 * s}px`).style('stroke-width', `${4 * s}px`)
      .attr('dx', d => d.side * 10 * s).attr('dy', d => d.up * 14 * s);
  }
  const zoom = d3.zoom().scaleExtent([1, 300]).translateExtent([[0, 0], [W, H]])
    .on('zoom', e => { k = e.transform.k; world.attr('transform', e.transform); restyle(); drawTiles(e.transform);
      d3.select('#reset').attr('hidden', k > 1.01 ? null : true); });
  svg.call(zoom);
  const home = () => svg.transition().duration(700).call(zoom.transform, d3.zoomIdentity);
  // "Whole island" also clears a route left on the map after closing the panel on a phone.
  d3.select('#reset').on('click', () => { if (!selected) clearRoute(); home(); });
  new ResizeObserver(() => {
    const was = u; measure();
    if (Math.abs(was - u) > 0.01) { if (items.length) { drawProjects(); applyFilter(); } restyle(); }
  })
    .observe(svg.node());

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
  // A launched release's option carries no badge: "Applications opened <date>" (user,
  // 2026-12-03) is too long for a toggle pill, so the panel's status line says it instead.

  let current = null, doc = null, selected = null, items = [], view = 'list';
  const panel = d3.select('#panel'), list = d3.select('#list-section'), sheet = d3.select('#sheet');
  const releaseOf = r => releases.find(x => x.release === r);
  const ctx = () => ({ exercise: releaseOf(current).label, state: releaseOf(current).state, launch_date: releaseOf(current).launch_date });

  function itemsFor(d) {
    if (d.preview) return d.preview.map(r => ({ id: r.project_id || `${d.release}_preview_${r.preview_seq}`, name: r.project_name || r.town,
      town: r.town, cls: null, flats: (r.flat_types || '').split(' | ').filter(Boolean), row: r, preview: true }));
    return d.projects.map(p => ({ id: p.project_id, name: p.projects.project_name, town: p.projects.town,
      cls: p.projects.classification, flats: [...new Set(p.flat_types.map(f => f.flat_type))], row: p }));
  }

  function showRelease(r, then) {
    closeSheet(false);
    closePanel(false, false);
    clearRoute();
    current = r;
    d3.selectAll('input[name=exercise]').property('checked', d => d.release === r);
    load(r).then(d => {
      if (current !== r) return;
      doc = d; items = itemsFor(d);
      d3.select('#credits').html(creditsHtml(d));
      d3.select('#sheet-open').attr('hidden', d.preview || !d.reference ? true : null);
      // The table needs prices: a preview has none, so it shows the list only.
      d3.select('#view-switch').attr('hidden', d.preview ? true : null);
      if (d.preview) setView('list');
      drawFilter(); drawProjects(); drawTable(); applyFilter();
      if (then) then();
    }).catch(showError);
  }

  // ---------------------------------------------------------------- list | table
  function setView(v) {
    view = v;
    d3.selectAll('#view-switch button').attr('aria-pressed', function () { return this.dataset.view === v; });
    d3.select('#project-list').attr('hidden', v === 'list' ? null : true);
    d3.select('#table-view').attr('hidden', v === 'table' ? null : true);
    document.body.classList.toggle('table-view', v === 'table');
  }
  d3.selectAll('#view-switch button').on('click', function () { setView(this.dataset.view); });
  function drawTable() {
    if (doc.preview) { d3.select('#table-view').html(''); return; }
    d3.select('#table-view').html(exerciseTableHtml(items));
  }
  d3.select('#table-view').on('click', e => {
    const b = e.target.closest('.table-project');
    if (b) select(items.find(i => i.id === b.dataset.id));
  });

  // ---------------------------------------------------------------- flat-type filter
  const filter = d3.select('#flat-filter').on('change', applyFilter);
  function drawFilter() {
    const was = filter.property('value');
    const types = [...new Set(items.flatMap(i => i.flats))].sort(byFlat);
    filter.selectAll('option').data([''].concat(types)).join('option')
      .attr('value', t => t).text(t => t || say('flat_filter_all'));
    filter.property('value', types.includes(was) ? was : '');
  }
  const matches = i => { const t = filter.property('value'); return !t || i.flats.includes(t); };
  const visible = () => items.filter(matches);
  function applyFilter() {
    const t = filter.property('value');
    d3.select('#filter-tile').attr('class', t ? `tile ${TILE[t] || 't-x'}` : 'tile').attr('hidden', t ? null : true);
    d3.select('#project-list').selectAll('li').attr('hidden', i => matches(i) ? null : true);
    d3.select('#list-count').text(say('list_count', { n: visible().length, total: items.length }));
    markG.selectAll('g.mark').classed('dim', d => !matches(d.i))
      .select('circle.marker').attr('tabindex', d => matches(d.i) ? 0 : -1).attr('aria-hidden', d => matches(d.i) ? null : true);
    outlineG.selectAll('path').classed('dim', i => !matches(i));
    d3.selectAll('#table-view tbody').attr('hidden', function () { const i = items.find(x => x.id === this.dataset.id); return i && matches(i) ? null : true; });
    d3.selectAll('#table-view tr').classed('match', function () { return !!t && this.dataset.flat === t; });
    // The chosen flat type's block moves to the top and opens; the others stay folded to one
    // line. With no type chosen every block starts folded, in flat-type order, so the panel
    // reads as a list of the project's flat types (user, 2026-12-03).
    const host = document.getElementById('blocks');
    if (host) {
      const blocks = [...host.querySelectorAll('.ft-block')].sort((a, b) => byFlat(a.dataset.flat, b.dataset.flat));
      if (t) blocks.sort((a, b) => (b.dataset.flat === t) - (a.dataset.flat === t));
      blocks.forEach(b => {
        host.appendChild(b);
        const m = !!t && b.dataset.flat === t;
        b.classList.toggle('match', m);
        b.querySelector('details').open = m;
      });
    }
    navState();
  }

  // ---------------------------------------------------------------- list and markers
  function drawProjects() {
    // Outlines (launched releases only: previews have no location)
    outlineG.selectAll('path').data(items.filter(i => !i.preview), i => i.id).join('path')
      .classed('outline', true).classed('selected', i => !!selected && i.id === selected.id)
      .attr('d', i => path(forD3(i.row.site_outlines.outline)))
      .attr('fill', i => colour(i.cls)).attr('stroke', i => colour(i.cls));
    const pts = items.filter(i => !i.preview).map(i => {
      const [x, y] = projection([i.row.site_locations.lon, i.row.site_locations.lat]); return { i, x, y };
    });
    placeLabels(pts, u);
    pts.forEach(d => { d.dx = (d.lx - d.x) / u; d.dy = (d.ly - d.y) / u; });
    const marks = markG.selectAll('g.mark').data(pts, d => d.i.id).join(enter => {
      const g = enter.append('g').attr('class', 'mark');
      g.append('line').attr('class', 'leader');
      g.append('circle').attr('class', 'ring');
      g.append('circle').attr('class', 'marker').attr('role', 'button');
      // An invisible 24 px target round each marker (critique F25).
      g.append('circle').attr('class', 'hit').attr('aria-hidden', true);
      g.append('text').attr('class', 'label').attr('aria-hidden', true);
      return g;
    });
    marks.selectAll('circle.ring, circle.marker, circle.hit').attr('cx', d => d.x).attr('cy', d => d.y);
    marks.select('circle.marker').attr('fill', d => colour(d.i.cls))
      .attr('aria-label', d => `${d.i.name}, ${d.i.town}, ${d.i.cls}`)
      .on('click', (e, d) => select(d.i))
      .on('keydown', (e, d) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(d.i); } });
    marks.select('circle.hit').on('click', (e, d) => select(d.i));
    marks.select('text').text(d => d.i.name).on('click', (e, d) => select(d.i));
    marks.classed('selected', d => selected && d.i.id === selected.id);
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
  // History: choosing a project adds an entry, so Back returns to the previous project or
  // closes the details (critique F21); the hash still names the open project.
  function select(i, push = true) {
    if (!i) return;
    closeSheet(false);
    selected = i;
    routeG.selectAll('*').remove();
    siteOn = !i.preview;
    tileState();
    if (i.preview) {
      d3.select('#panel-body').html(previewPanelHtml(i.row, ctx()));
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
      // The walk time, on the route at the halfway point of the whole walk (user, 2026-11-08),
      // set on the side away from the exit so the two labels don't overprint (critique F11).
      if (w.walk_minutes !== null && w.walk_metres !== null) {
        const [mx, my] = halfway([r.start_leg, r.network_route, r.end_leg].flatMap((l, n) =>
          (n ? l.coordinates.slice(1) : l.coordinates).map(c => projection(c))));
        const side = mx < ex ? -1 : 1, up = my < ey ? -1 : 1;
        routeG.append('text').datum({ side, up }).attr('class', 'walk-label').attr('x', mx).attr('y', my)
          .attr('text-anchor', side < 0 ? 'end' : 'start')
          .text(say('walk_map_label', { minutes: w.walk_minutes, metres: d3.format(',')(w.walk_metres) }));
      }
      // Zoom to the site outline, the route and the exit together.
      const [[x0, y0], [x1, y1]] = path.bounds({ type: 'GeometryCollection',
        geometries: [forD3(p.site_outlines.outline), r.start_leg, r.network_route, r.end_leg] });
      // The fit leaves out the strip under the street-map button and its privacy note, so neither
      // covers the site (finish review, 2026-12-03).
      const sm = document.getElementById('street-map');
      const top = sm.hidden ? 0 : Math.min(H / 3, Math.max(0,
        (sm.getBoundingClientRect().bottom - svg.node().getBoundingClientRect().top + 8) * u));
      const avail = H - top;
      const scale = Math.min(300, 0.75 / Math.max((x1 - x0) / W, (y1 - y0) / avail));
      const t = d3.zoomIdentity.translate(W / 2, top + avail / 2).scale(scale).translate(-(x0 + x1) / 2, -(y0 + y1) / 2);
      svg.transition().duration(900).call(zoom.transform, t);
      d3.select('#panel-body').html(panelHtml(p, doc, ctx()));
    }
    d3.select('#panel-bar-name').text(i.name);
    markG.selectAll('g.mark').classed('selected', d => d.i === i);
    outlineG.selectAll('path').classed('selected', o => o.id === i.id);
    svg.classed('has-selection', !i.preview);
    list.attr('hidden', true); panel.attr('hidden', null);
    document.body.classList.add('panel-open');
    if (push && location.hash !== '#' + i.id) history.pushState(null, '', '#' + i.id);
    applyFilter(); restyle(); modal();
    const pn = document.getElementById('panel');
    pn.scrollTop = 0; document.getElementById('side').scrollTop = 0;
    pn.focus({ preventScroll: true });
    watchTitle();
  }
  function clearRoute() {
    routeG.selectAll('*').remove();
    markG.selectAll('g.mark').classed('selected', false);
    outlineG.selectAll('path').classed('selected', false);
    svg.classed('has-selection', false);
    siteOn = false;
    tileState();
  }

  // Previous and next follow the list order of the projects the filter shows (critique F20).
  function neighbour(step) {
    const vis = visible();
    const at = selected ? vis.findIndex(i => i.id === selected.id) : -1;
    return at < 0 ? null : vis[at + step] || null;
  }
  function navState() {
    d3.select('#prev').property('disabled', !neighbour(-1));
    d3.select('#next').property('disabled', !neighbour(1));
  }
  d3.select('#prev').on('click', () => select(neighbour(-1)));
  d3.select('#next').on('click', () => select(neighbour(1)));

  // The name repeats in the sticky bar once the heading has scrolled away.
  let titleWatch = null;
  function watchTitle() {
    if (titleWatch) titleWatch.disconnect();
    const h = document.getElementById('panel-title');
    if (!h) return;
    titleWatch = new IntersectionObserver(([e]) => document.getElementById('panel-bar').classList.toggle('scrolled', !e.isIntersecting),
      { root: narrow.matches ? document.getElementById('panel') : document.getElementById('side'), rootMargin: '-56px 0px 0px 0px' });
    titleWatch.observe(h);
  }

  // Phones: an open project fills the screen below a map strip, so the rest of the page is
  // taken out of the keyboard order while it is open (critique F3); the map strip stays usable.
  const narrow = window.matchMedia('(max-width: 760px)');
  function modal() {
    const on = narrow.matches && !!selected;
    ['header', 'list-section', 'sources', 'street-map-note-below'].forEach(id => {
      const e = document.getElementById(id); if (e) e.inert = on;
    });
    document.querySelector('.skip').inert = on;
  }
  narrow.addEventListener('change', () => { modal(); watchTitle(); });

  // Phones: closing the details keeps the map zoomed into the project, with its route and the
  // street-map button in view; "Whole island" goes back (user, 2026-11-29). Wider screens show
  // the map beside the details and zoom home.
  function closePanel(zoomHome = true, push = true) {
    if (!selected) return;
    const was = selected;
    selected = null;
    panel.attr('hidden', true); list.attr('hidden', null);
    document.body.classList.remove('panel-open');
    modal();
    if (push && location.hash) history.pushState(null, '', location.pathname + location.search);
    navState();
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

  // ---------------------------------------------------------------- exercise sheet
  let sheetFrom = null;
  function openSheet() {
    if (!doc || doc.preview) return;
    sheetFrom = document.activeElement;
    d3.select('#sheet-body').html(sheetHtml(doc, ctx()));
    list.attr('hidden', true); panel.attr('hidden', true); sheet.attr('hidden', null);
    document.body.classList.add('sheet-open');
    document.getElementById('side').scrollTop = 0;
    document.getElementById('sheet').focus({ preventScroll: true });
  }
  function closeSheet(restore = true) {
    if (sheet.attr('hidden') !== null) return;
    sheet.attr('hidden', true);
    document.body.classList.remove('sheet-open');
    if (selected) panel.attr('hidden', null); else list.attr('hidden', null);
    if (restore && sheetFrom && document.contains(sheetFrom)) sheetFrom.focus();
  }
  d3.select('#sheet-open').on('click', openSheet);
  d3.select('#sheet-close').on('click', () => closeSheet());

  d3.select(document).on('keydown', e => {
    if (e.key !== 'Escape') return;
    if (sheet.attr('hidden') === null) closeSheet();
    else if (selected) closePanel();
  });
  // "Show full range" buttons and the exercise-sheet link in the details.
  d3.select('#panel-body').on('click', e => {
    if (e.target.closest('[data-open-sheet]')) { openSheet(); return; }
    const b = e.target.closest('.link-button[aria-controls]');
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
    if (rel.release === current && items.length) { select(items.find(x => x.id === id), false); return true; }
    showRelease(rel.release, () => select(items.find(x => x.id === id), false));
    return true;
  }
  // Back and Forward (and a hash typed into the address bar) open or close the details.
  window.addEventListener('popstate', () => {
    if (location.hash) { if (!selected || location.hash !== '#' + selected.id) fromHash(); }
    else closePanel(true, false);
  });
  measure();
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
// with a leader line back to the marker (PoC). No clustering. u: map units per screen pixel,
// so the spacing holds at any map width.
// Labels also keep clear of every marker, so no label hides another project's dot (finish
// review, 2026-12-03). Widths are estimated from the name's length at the label's font size.
function placeLabels(pts, u = 1) {
  const fs = u > 1.5 ? 11 : 12.5;
  const lineH = 15 * u, gap = 12 * u, r = 9 * u, up = fs * 0.85 * u, down = 3 * u;
  const width = d => (d.i.name.length * fs * 0.5 + 4) * u;
  [...pts].sort((a, b) => a.y - b.y).forEach((d, i, arr) => {
    d.lx = d.x + gap; d.ly = d.y + 4 * u;
    const w = width(d);
    for (let moved = true, guard = 0; moved && guard < 60; guard++) {
      moved = false;
      for (const o of arr.slice(0, i)) {
        if (d.lx < o.lx + width(o) && o.lx < d.lx + w && d.ly - o.ly < lineH && o.ly - d.ly < lineH) { d.ly = o.ly + lineH; moved = true; }
      }
      for (const m of arr) {
        if (m !== d && m.x + r > d.lx && m.x - r < d.lx + w && m.y + r > d.ly - up && m.y - r < d.ly + down) { d.ly = m.y + r + up; moved = true; }
      }
    }
  });
}
