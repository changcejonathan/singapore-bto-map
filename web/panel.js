// Panel builder and wording helpers. Every word shown comes from data/wording.json, which
// build-site writes from config/panel_facts.csv; a missing entry throws, so the smoke test
// fails rather than the page inventing text. Every figure comes from the release JSON as
// printed: nothing here combines two facts into one (CLAUDE.md design rule 1).
//
// Layout (redesign 2026-12-03, docs/panel_layout.md Option C): header and status line, three
// key facts, an overview table of every flat type (From / To), then one block per flat type
// holding its sizes, its resale pair and its application rates, then the walk. The policy
// tables live in the exercise sheet (sheetHtml), not in the project panel.

let WORDING = {};
const setWording = w => { WORDING = w; };

function entry(id) {
  const e = WORDING[id];
  if (!e) throw new Error(`wording.json has no entry ${id}`);
  return e;
}
const label = id => entry(id).label;
function fill(text, vars) {
  return text.replace(/\{([a-z_][a-z0-9_]*)\}/g, (m, k) => {
    if (!(k in vars)) throw new Error(`wording placeholder {${k}} not given`);
    return vars[k];
  });
}
// A template's text, filled; a value map's text for `key`, filled.
function say(id, vars = {}, key) {
  const w = entry(id).wording;
  if (w === null) return entry(id).label;
  if (typeof w === 'string') return fill(w, vars);
  if (!(key in w)) throw new Error(`wording ${id} has no value ${key}`);
  return fill(w[key], vars);
}

const FLAT_ORDER = ['2-room Flexi', '3-room', '4-room', '5-room', '3Gen', 'Community Care Apartment'];
const flatRank = t => (FLAT_ORDER.indexOf(t) + 1) || 99;
const byFlat = (a, b) => flatRank(a) - flatRank(b);
// The signature tile: one colour per flat type, a key for telling types apart, never a
// judgement. Always shown beside the type's name, never alone.
const TILE = { '2-room Flexi': 't-2f', '3-room': 't-3', '4-room': 't-4', '5-room': 't-5', '3Gen': 't-3g',
  'Community Care Apartment': 't-cca' };
const tile = t => `<span class="tile ${TILE[t] || 't-x'}" aria-hidden="true"></span>`;
// A flat type's table cell: the tile leads, and the name and size wrap beside it, not under it.
const flatCell = f => `<span class="ft-cell">${tile(f.flat_type)}<span><span class="ft-name">${f.flat_type.split(' ').map(w => `<span class="nb">${esc(w)}</span>`).join(' ')}</span><span class="ft-size">${sizeName(f)}</span></span></span>`;

const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const num = v => d3.format(',')(v);
const money = v => '$' + num(v);
const range = (a, b) => `${money(a)} – ${money(b)}`;
const monthName = ym => d3.timeFormat('%b %Y')(d3.timeParse('%Y-%m')(ym));
const dayName = ymd => d3.timeFormat('%-d %b %Y')(d3.timeParse('%Y-%m-%d')(ymd.slice(0, 10)));
// The launch date in full, "4 November 2026" (user, 2026-12-03).
const longDay = ymd => d3.timeFormat('%-d %B %Y')(d3.timeParse('%Y-%m-%d')(ymd.slice(0, 10)));
const titleCase = s => s.toLowerCase().replace(/\b\w/g, c => c.toUpperCase()).replace(/\b(Mrt|Lrt)\b/g, m => m.toUpperCase());
const colour = c => `var(--${c.toLowerCase()})`;
const isBlank = v => v === null || v === undefined || v === '';
// A blank value never looks empty: its stated reason, or "Not published".
const orNot = (v, show = x => esc(x), reason) =>
  isBlank(v) ? `<span class="blank">${esc(reason || say('not_published'))}</span>` : show(v);

function row(id, valueHtml) {
  return `<div class="dl-row"><dt>${esc(label(id))}</dt><dd>${valueHtml}</dd></div>`;
}
const sqm = v => `${esc(v)} sqm`;
const joinAnd = list => list.length > 1 ? list.slice(0, -1).join(', ') + ' and ' + list[list.length - 1] : list[0];
const badgeFor = final_ => final_ ? `<span class="badge final">${esc(label('rates_final_label'))}</span>`
  : `<span class="badge provisional">${esc(label('rates_provisional_label'))}</span>`;

// The status line under a project's name: its exercise and the stage (critique F4).
function statusHtml(ctx) {
  const parts = [esc(say('panel_exercise', { exercise: ctx.exercise }))];
  // The launch date comes from status.csv (releases.json); with none, the line is left out
  // rather than guessed.
  if (ctx.state === 'launched' && !isBlank(ctx.launch_date)) {
    parts.push(`<span class="badge open">${esc(say('panel_state_launched', { launch_date: longDay(ctx.launch_date) }))}</span>`);
  }
  if (ctx.state === 'closed') parts.push(esc(say('panel_state_closed')));
  return `<p class="status">${parts.join('<span class="sep" aria-hidden="true"> · </span>')}</p>`;
}

// ------------------------------------------------------------------- launched / closed panel

function panelHtml(p, doc, ctx) {
  const proj = p.projects;
  const rates = ratesFor(p, doc);
  const types = [...new Set([...p.flat_types.map(f => f.flat_type), ...p.resale_levels.map(r => r.flat_type)])].sort(byFlat);
  const x = barScale(p.resale_levels);
  const blocks = types.map(t => blockHtml(t, p, rates, x)).join('');
  // Flat type first (user, 2026-12-03: visitors mostly know their flat type). Project facts,
  // then one folded block per type, which doubles as the list of the project's flat types;
  // each block is the type's whole record, with every explanation inside the section it
  // explains.
  return `
    <header class="panel-head">
      <h2 id="panel-title">${esc(proj.project_name)}</h2>
      <p class="tag"><span class="dot" style="background:${colour(proj.classification)}"></span>${esc(proj.classification)}<span class="sep" aria-hidden="true"> · </span>${esc(proj.town)}</p>
      ${statusHtml(ctx)}
    </header>
    ${keyFacts(p)}
    <h3>${esc(say('flats_overview'))}</h3>
    <div id="blocks">${blocks}</div>
    ${walkHtml(p)}
    <p class="panel-foot"><button type="button" class="link-button" data-open-sheet>${esc(say('exercise_reference_link'))}</button></p>`;
}

// Walk, MOP and subsidy recovery: the three whole-project facts most asked, as one ruled strip.
function keyFacts(p) {
  const proj = p.projects, rule = p.classification_rules, w = p.walk_to_mrt;
  const mop = isBlank(rule.mop_years) ? orNot(null) : esc(say('mop', { mop_years: rule.mop_years }));
  const sr = proj.subsidy_recovery_status;
  const recovery = isBlank(sr) || (sr === 'per_project' && isBlank(proj.subsidy_recovery_pct))
    ? orNot(null) : esc(say('subsidy_recovery', { pct: proj.subsidy_recovery_pct }, sr));
  const walk = orNot(w.walk_minutes, v => esc(say('walk_mrt_minutes', { minutes: v })));
  const exit = isBlank(w.station_name) ? '' : `<span class="fact-sub">${esc(say('walk_mrt_exit', { station: titleCase(w.station_name), exit: w.exit_code }))}</span>`;
  return `<dl class="facts">
      <div><dt>${esc(label('walk_mrt_minutes'))}</dt><dd><span class="fact-value">${walk}</span>${exit}</dd></div>
      <div><dt>${esc(label('mop'))}</dt><dd><span class="fact-value">${mop}</span></dd></div>
      <div><dt>${esc(label('subsidy_recovery'))}</dt><dd><span class="fact-value">${recovery}</span></dd></div>
    </dl>
    <p class="small">${esc(say('mop_definition'))} ${esc(say('subsidy_recovery_definition'))}</p>`;
}

// The size line of an Annex A row: printed floor area (internal area), and a printed variant.
// A row whose printed variant names a balcony has its own size wording: Annex A's footnote
// doesn't say whether its larger area counts the balcony (user, 2026-12-03).
const hasBalcony = f => /balcon/i.test(f.flat_variant || '');
function sizeName(f) {
  const area = isBlank(f.floor_area_sqm) ? null : isBlank(f.internal_floor_area_sqm) ? `${f.floor_area_sqm} sqm`
    : say(hasBalcony(f) ? 'size_heading_balcony' : 'size_heading', { area: f.floor_area_sqm, internal: f.internal_floor_area_sqm });
  return [f.flat_variant, area].filter(Boolean).map(esc).join(', ') || orNot(null);
}
const priceCell = v => `<td class="num price">${orNot(v, money)}</td>`;
const sortedFlats = p => [...p.flat_types].sort((a, b) => byFlat(a.flat_type, b.flat_type));

function blockHtml(t, p, rates, x) {
  const rows = sortedFlats(p).filter(f => f.flat_type === t);
  const sizes = rows.map(f => {
    const notes = [];
    if (!isBlank(f.lease_years) && f.lease_years !== 99) notes.push(say('lease', { years: f.lease_years }));
    if (f.white_option) notes.push(isBlank(f.white_price_reduction_sgd) ? label('white_option')
      : say('white_option', { reduction: money(f.white_price_reduction_sgd) }));
    return `<div class="size">
        <p class="size-name">${sizeName(f)}</p>
        <dl class="stats">
          <div><dt>${esc(say('price_from'))}</dt><dd class="price">${orNot(f.price_min, money)}</dd></div>
          <div><dt>${esc(say('price_to'))}</dt><dd class="price">${orNot(f.price_max, money)}</dd></div>
          <div><dt>${esc(label('units'))}</dt><dd>${orNot(f.units, num)}</dd></div>
          <div><dt>${esc(label('est_wait'))}</dt><dd>${orNot(f.est_wait_months, v => esc(say('est_wait', { months: v })))}</dd></div>
        </dl>
        ${notes.map(n => `<p class="note">${esc(n)}</p>`).join('')}
      </div>`;
  }).join('');
  const resale = p.resale_levels.find(r => r.flat_type === t);
  // The summary names the sizes HDB prints, labelled first so the label covers each one; a
  // block with a balcony row shows the sizes alone (user, 2026-12-03). No price, since a range
  // across rows would combine figures (design rule 1).
  const summarySizes = rows.map(f => isBlank(f.floor_area_sqm) ? null : `${f.floor_area_sqm} sqm`).filter(Boolean);
  return `<section class="ft-block" data-flat="${esc(t)}"><details>
      <summary>${tile(t)}<span class="sum-text"><h3>${esc(t)}</h3>
        ${summarySizes.length ? `<span class="sum-sizes">${esc(rows.some(hasBalcony) ? summarySizes.join(', ')
          : say('size_summary', { sizes: summarySizes.join(', ') }))}</span>` : ''}
        <span class="match-tag">${esc(say('filter_match'))}</span></span>
        <svg class="chevron" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="m6 9 6 6 6-6"/></svg></summary>
      <div class="block-body">
        <h4>${esc(say('block_flats'))}</h4>
        ${sizes}
        <p class="small">${esc(say('price_note'))}</p>
        ${rates.block(t)}
        ${resale ? resaleHtml(resale, p, x) : ''}
      </div></details></section>`;
}

// One scale for every middle-half bar in the panel, so bars can be compared by eye. With fewer
// than two tiered flat types there is nothing to compare, and no bar (critique F13).
function barScale(levels) {
  const tiered = levels.filter(r => r.tier === '85+' || r.tier === '75+');
  if (tiered.length < 2) return null;
  const lo = d3.min(tiered, r => r.q1), hi = d3.max(tiered, r => r.q3);
  const pad = (hi - lo) * 0.08 || hi * 0.05;
  return d3.scaleLinear().domain([lo - pad, hi + pad]).range([4, 236]);
}

function middleHalfBar(r, x) {
  if (!x) return '';
  const [a, b, m] = [x(r.q1), x(r.q3), x(r.median)];
  return `<svg class="bar" viewBox="0 0 240 18" aria-hidden="true" focusable="false">
    <line class="bar-axis" x1="4" x2="236" y1="9" y2="9"/>
    <rect class="bar-mid" x="${a}" y="3" width="${Math.max(2, b - a)}" height="12" rx="2"/>
    <line class="bar-median" x1="${m}" x2="${m}" y1="0" y2="18"/></svg>`;
}
// Typical price and middle half are shown to the nearest $1,000 (display only; user, block 6).
const money1k = v => money(Math.round(v / 1000) * 1000);

// HDB's printed comparables beside the level calculated here, each labelled with its basis.
function resaleHtml(r, p, x) {
  const c = (p.hdb_resale_comparables || []).find(h => h.flat_type === r.flat_type);
  let hdb;
  if (!c) hdb = `<p class="pair-value">${orNot(null)}</p>`;
  else if (c.no_comparables) hdb = `<p class="pair-value"><span class="blank">${esc(say('hdb_comparables_none'))}</span></p>`;
  else hdb = `<p class="pair-value">${range(c.resale_price_min, c.resale_price_max)}</p>
      <p class="basis">${esc(say('hdb_comparables_basis', { area: c.resale_floor_area_sqm, lease: c.comparable_remaining_lease_years }))}</p>`;
  let ours = '';
  const id = `full-${TILE[r.flat_type] || 'x'}`;
  // A stated reason replaces every other line (build-site checks such a row has no figures).
  if (!isBlank(r.blank_reason)) {
    ours = `<p class="ref">${orNot(null, null, r.blank_reason)}</p>`;
  } else if (r.tier === '85+' || r.tier === '75+') {
    const window_ = `${monthName(r.window_start)} to ${monthName(r.window_end)}`;
    ours = `<p class="basis">${esc(say('resale_tier_label', { tier: r.tier, town: titleCase(r.resale_town), window: window_ }))}</p>
      <dl>${row('resale_median', `<strong>${money1k(r.median)}</strong>`)}
      ${row('resale_middle_half', `${money1k(r.q1)} – ${money1k(r.q3)}`)}</dl>
      ${middleHalfBar(r, x)}
      <p class="small">${esc(say('resale_n', { n: num(r.n) }))}</p>
      <button type="button" class="link-button" aria-expanded="false" aria-controls="${id}"
        data-show="${esc(say('resale_range_show'))}" data-hide="${esc(say('resale_range_hide'))}">${esc(say('resale_range_show'))}</button>
      <div id="${id}" class="full-range" hidden><dl>${row('resale_range', range(r.min, r.max))}</dl>
        <p class="small">${esc(say('resale_range_note'))}</p></div>`;
  } else if (r.tier === 'reference' || r.tier === 'none') {
    const parts = [say('resale_too_few', { town: titleCase(r.resale_town) })];
    const k = r.comparable_k;
    if (k >= 2) parts.push(say('resale_comparable_sales', { k: num(k), min: money(r.comparable_min), max: money(r.comparable_max) }, 'many'));
    else if (k === 1) parts.push(say('resale_comparable_sales', { min: money(r.comparable_min) }, 'one'));
    if (r.tier === 'reference') parts.push(say('resale_reference', { n: num(r.ref_n), median: money(r.ref_median), lease: r.ref_median_lease_years }));
    ours = `<p class="ref">${parts.map(esc).join(' ')}</p>`;
  } else {
    ours = `<p class="ref">${orNot(null)}</p>`;
  }
  const note = r.note ? `<p class="note">${esc(r.note)}</p>` : '';
  // This section's explanations sit under it, not in a notes block at the panel's foot.
  const tiered = r.tier === '85+' || r.tier === '75+';
  const hdbNote = c && !isBlank(c.comparable_lease_note)
    ? `<p class="small"><strong>${esc(label('hdb_comparables_note'))}:</strong> ${esc(c.comparable_lease_note)}</p>` : '';
  return `<div class="resale-pair" data-flat="${esc(r.flat_type)}">
      <h4>${esc(say('section_resale'))}</h4>${note}
      <div class="pair">
        <div class="pair-col"><p class="basis-head">${esc(label('hdb_comparables'))}</p>${hdb}</div>
        <div class="pair-col"><p class="basis-head">${esc(say('resale_basis'))}</p>${ours}</div>
      </div>
      <p class="small">${esc(say('resale_two_sources'))}</p>
      ${tiered ? `<p class="small">${esc(say('resale_middle_half_gloss'))} ${esc(say('resale_rounded'))}</p>` : ''}
      ${hdbNote}</div>`;
}

function walkHtml(p) {
  const w = p.walk_to_mrt;
  // The minutes and the exit lead the project facts at the top; this section holds the rest.
  return `<h3>${esc(say('section_walk'))}</h3>
    <dl>${row('walk_mrt_metres', orNot(w.walk_metres, v => esc(say('walk_mrt_metres', { metres: num(v) }))))}
      ${row('walk_mrt_start', orNot(w.start_point_basis, v => esc(say('walk_mrt_start', {}, v))))}</dl>
    <p class="note">${esc(say('walk_speed'))}</p>
    <div class="key">
      <svg viewBox="0 0 28 12" aria-hidden="true"><path d="M2 6H26" stroke="currentColor" stroke-width="3" stroke-linecap="round"/></svg><span>${esc(say('walk_key_route'))}</span>
      <svg viewBox="0 0 28 12" aria-hidden="true"><path d="M2 6H26" stroke="currentColor" stroke-width="2" stroke-dasharray="2 5" stroke-linecap="round"/></svg><span>${esc(say('walk_key_gap'))}</span>
      <svg viewBox="0 0 28 12" aria-hidden="true"><circle cx="14" cy="6" r="4" fill="currentColor"/></svg><span>${esc(say('walk_key_exit'))}</span>
    </div>`;
}

// Application rates: one line with the label and the one as-at date above the blocks; in each
// flat type's block, the HDB rows that cover it. A row HDB pools over two types (5-Room/ 3Gen)
// shows in both blocks, with HDB's own "counts together" line.
function ratesFor(p, doc) {
  const none = msg => ({ any: false, block: () => `<h4>${esc(say('section_rates'))}</h4><p class="blank">${esc(msg)}</p>` });
  if (doc.releases.rates_status === 'unpublished') return none(label('rates_unpublished'));
  const pools = (doc.rate_pools || []).filter(r => r.project_ids.includes(p.project_id));
  if (!pools.length) return none(say('not_published'));
  const names = Object.fromEntries(doc.projects.map(q => [q.project_id, q.projects.project_name]));
  const rates = doc.application_rates;
  const sameRow = (a, b) => a.as_at === b.as_at && a.section === b.section && a.town === b.town
    && (a.flat_type_printed || null) === (b.flat_type_printed || null);
  // build-site writes one as-at date: a closed release's final rows, a launched release's
  // newest. The label comes from those rows.
  const asAt = [...new Set(rates.map(r => r.as_at))];
  if (asAt.length !== 1) throw new Error(`rates for ${asAt.length} as-at dates, expected 1`);
  const final_ = rates.every(r => r.final === true);
  const line = `<p class="rates-line">${badgeFor(final_)} ${esc(label('application_rate_as_at'))}: ${dayName(asAt[0])}</p>`;
  const explain = `<p class="small">${esc(say('rates_gloss'))}</p>
    <p class="small"><strong>${esc(label('application_rate_definition'))}:</strong> ${esc(say('application_rate_definition'))}</p>`;
  const poolHtml = pool => {
    const rows = rates.filter(r => sameRow(r, pool));
    const first = rows[0];
    const source = [pool.section, pool.flat_type_printed].filter(Boolean).join(' · ');
    const lines = [];
    if (pool.project_ids.length > 1) lines.push(say('application_rate_pool', { projects: joinAnd(pool.project_ids.map(id => names[id])) }));
    if (pool.flat_types.length > 1) lines.push(say('application_rate_types_pooled', { types: joinAnd(pool.flat_types) }));
    const groups = rows.map(r => `<tr><th scope="row">${isBlank(r.applicant_group) ? esc(say('application_rate_no_group')) : esc(r.applicant_group)}</th>
      <td class="num rate">${orNot(r.rate, v => v.toFixed(1))}</td></tr>`).join('');
    return `<div class="rate-pool">
      <p class="basis">${esc(label('application_rate_section'))}: ${esc(source)}</p>
      ${lines.map(l => `<p class="note">${esc(l)}</p>`).join('')}
      <dl>${row('application_rate_units', orNot(first.units, num))}${row('application_rate_applicants', orNot(first.applicants, num))}</dl>
      <table><thead><tr><th scope="col">${esc(say('application_rate_group_heading'))}</th><th scope="col" class="num">${esc(label('application_rate'))}</th></tr></thead>
      <tbody>${groups}</tbody></table></div>`;
  };
  return {
    any: true,
    block: t => {
      const mine = pools.filter(pool => pool.flat_types.includes(t));
      return `<div class="rates-section"><h4>${esc(say('section_rates'))}</h4>`
        + (mine.length ? line + mine.map(poolHtml).join('') + explain : `<p class="blank">${esc(say('not_published'))}</p>`)
        + '</div>';
    },
  };
}

// ------------------------------------------------------------------- exercise sheet

function sourceLinks(reg) {
  const urls = (reg.source_url || '').split(';').map(s => s.trim()).filter(Boolean);
  const dates = (reg.retrieved_at || '').split(';').map(s => s.trim()).filter(Boolean);
  return urls.map((u, i) => esc(say('policy_source', { link: '\u0000' + i, date: dates[i] ? dayName(dates[i]) : say('not_published') }))
    .replace('\u0000' + i, `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(new URL(u).hostname)}</a>`)).join('<br>');
}

function policyMeta(ref) {
  const reg = ref.policy_registry, map_ = ref.policy_mapping;
  const when = d => d.length === 7 ? monthName(d) : dayName(d);
  const from = isBlank(reg.effective_from) ? say('policy_effective_unknown') : say('policy_effective_from', { date: when(reg.effective_from) });
  const exception = isBlank(map_.exception_note) ? '' : `<p class="small"><strong>${esc(label('policy_exception'))}:</strong> ${esc(map_.exception_note)}</p>`;
  // policy_id stays in the data but isn't shown: its month suffix reads as a date (user, block 6).
  return `<p class="small">${esc(from)}</p><p class="small">${sourceLinks(reg)}</p>${exception}`;
}

// The policy tables: the same for every project in a release, so shown once per exercise.
function sheetHtml(doc, ctx) {
  const ic = (doc.reference || {}).income_ceilings, gt = (doc.reference || {}).grant_tiers;
  const parts = [];
  if (ic) {
    parts.push(`<h3>${esc(label('income_ceiling'))}</h3>
      <p class="note">${esc(say('income_ceiling_household'))}</p>${policyMeta(ic)}
      <table><thead><tr><th scope="col">${esc(label('income_ceiling_category'))}</th><th scope="col" class="num">${esc(label('income_ceiling_amount'))}</th></tr></thead>
      <tbody>${ic.rows.map(r => `<tr><th scope="row">${esc(r.category)}</th><td class="num">${orNot(r.ceiling_sgd, money)}</td></tr>`).join('')}</tbody></table>`);
  }
  if (gt) {
    const schemes = d3.groups(gt.rows, r => r.scheme);
    parts.push(`<h3>${esc(label('grant_tiers'))}</h3>${policyMeta(gt)}` + schemes.map(([scheme, rows]) => `
      <table><caption>${esc(say('grant_scheme_heading', {}, scheme))}</caption><thead><tr><th scope="col">${orNot(rows[0].income_basis)}</th>
        <th scope="col" class="num">${esc(say('grant_amount', { scheme }))}</th></tr></thead>
      <tbody>${rows.map(r => `<tr><th scope="row">${esc(isBlank(r.income_min_sgd)
        ? say('grant_band', { max: money(r.income_max_sgd) }, 'open')
        : say('grant_band', { min: money(r.income_min_sgd), max: money(r.income_max_sgd) }, 'min'))}</th>
        <td class="num">${orNot(r.amount_sgd, money)}</td></tr>`).join('')}</tbody></table>`).join(''));
  }
  return `<p class="status">${esc(say('panel_exercise', { exercise: ctx.exercise }))}</p>
    <p class="small">${esc(say('policy_reference_note'))}</p>${parts.join('') || `<p class="blank">${esc(say('not_published'))}</p>`}`;
}

// ------------------------------------------------------------------- exercise table

// Every project's Annex A rows in list order: displayed facts side by side, nothing ranked.
function exerciseTableHtml(items) {
  const body = items.filter(i => !i.preview).map(i => {
    const flats = sortedFlats(i.row);
    // The project names its group in a full-width row, so the table keeps the overview's four
    // columns and fits a phone (finish review, 2026-12-03).
    return `<tbody data-id="${esc(i.id)}"><tr class="group"><th scope="rowgroup" colspan="4">
        <button type="button" class="table-project" data-id="${esc(i.id)}">${esc(i.name)}</button>
        <span class="group-town">${esc(i.town)} · ${esc(i.cls)}</span></th></tr>
      ${flats.map(f => `<tr data-flat="${esc(f.flat_type)}">
        <td>${flatCell(f)}</td>
        ${priceCell(f.price_min)}${priceCell(f.price_max)}<td class="num">${orNot(f.units, num)}</td></tr>`).join('')}</tbody>`;
  }).join('');
  return `<table class="exercise"><caption>${esc(say('table_caption'))}</caption>
    <thead><tr><th scope="col">${esc(label('flat_type'))}</th>
      <th scope="col" class="num">${esc(say('price_from'))}</th><th scope="col" class="num">${esc(say('price_to'))}</th>
      <th scope="col" class="num">${esc(label('units'))}</th></tr></thead>${body}</table>`;
}

// ------------------------------------------------------------------- footer credits

// One Singapore Open Data Licence notice per data.gov.sg dataset the release reads.
function creditsHtml(doc) {
  return (doc.dataset_credits || []).map(c => {
    const mark = '\u0000';
    const text = esc(say('dataset_credit', { dataset: c.dataset_name, date: dayName(c.accessed_on), source: c.source, licence: mark }));
    return `<p class="attrib">${text.replace(mark, `<a href="${esc(c.licence_url)}" target="_blank" rel="noopener noreferrer">${esc(c.licence_url.replace(/^https:\/\//, ''))}</a>`)}</p>`;
  }).join('');
}

// ------------------------------------------------------------------- preview panel

function previewPanelHtml(r, ctx) {
  const name = isBlank(r.project_name) ? esc(r.town) : esc(r.project_name);
  return `<header class="panel-head"><h2 id="panel-title">${name}</h2>
      <p class="status">${esc(say('panel_exercise', { exercise: ctx.exercise }))}</p>
      <p class="status"><span class="badge preliminary">${esc(label('preliminary_label'))}</span> ${esc(say('preliminary_label'))}</p></header>
    <h3>${esc(say('section_preview'))}</h3>
    <dl>${row('preview_town', orNot(r.town))}
      ${row('preview_flat_types', orNot(r.flat_types, v => v.split(' | ').map(t => `${tile(t)}${esc(t)}`).join('<br>')))}
      ${row('preview_approx_units', orNot(r.approx_units))}
      ${row('preview_location_note', orNot(r.approx_location_note))}</dl>
    <p class="small">${esc(say('preview_not_on_map'))}</p>`;
}
