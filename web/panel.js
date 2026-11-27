// Panel builder and wording helpers. Every word shown comes from data/wording.json, which
// build-site writes from config/panel_facts.csv; a missing entry throws, so the smoke test
// fails rather than the page inventing text. Every figure comes from the release JSON as
// printed: nothing here combines two facts into one (CLAUDE.md design rule 1).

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

const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const num = v => d3.format(',')(v);
const money = v => '$' + num(v);
const range = (a, b) => `${money(a)} – ${money(b)}`;
const monthName = ym => d3.timeFormat('%b %Y')(d3.timeParse('%Y-%m')(ym));
const dayName = ymd => d3.timeFormat('%-d %b %Y')(d3.timeParse('%Y-%m-%d')(ymd.slice(0, 10)));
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

// ------------------------------------------------------------------- launched / closed panel

function panelHtml(p, doc) {
  const proj = p.projects;
  return `
    <h2 id="panel-title">${esc(proj.project_name)}</h2>
    <p class="tag"><span class="dot" style="background:${colour(proj.classification)}"></span>${esc(proj.classification)} · ${esc(proj.town)}</p>
    ${saleConditions(p)}
    ${flatsHtml(p)}
    ${resaleHtml(p)}
    ${walkHtml(p)}
    ${ratesHtml(p, doc)}
    ${policyHtml(doc)}`;
}

function saleConditions(p) {
  const proj = p.projects, rule = p.classification_rules;
  const mop = isBlank(rule.mop_years) ? orNot(null) : esc(say('mop', { mop_years: rule.mop_years }));
  const sr = proj.subsidy_recovery_status;
  const recovery = isBlank(sr) || (sr === 'per_project' && isBlank(proj.subsidy_recovery_pct))
    ? orNot(null) : esc(say('subsidy_recovery', { pct: proj.subsidy_recovery_pct }, sr));
  return `<h3>${esc(say('section_sale_conditions'))}</h3>
    <dl>${row('classification', esc(proj.classification))}${row('mop', mop)}${row('subsidy_recovery', recovery)}</dl>
    <p class="small">${esc(say('mop_definition'))} ${esc(say('subsidy_recovery_definition'))}</p>`;
}

// The card title carries the printed floor area, so rows of one flat type (e.g. the two
// 2-room Flexi sizes) can be told apart: "2-room Flexi (40 sqm)", "4-room (with balcony, 93 sqm)".
function flatName(f) {
  const extra = [f.flat_variant, isBlank(f.floor_area_sqm) ? null : `${f.floor_area_sqm} sqm`].filter(Boolean);
  return esc(f.flat_type) + (extra.length ? ` (${extra.map(esc).join(', ')})` : '');
}
// Typical price and middle half are shown to the nearest $1,000 (display only; user, block 6).
const money1k = v => money(Math.round(v / 1000) * 1000);

function flatsHtml(p) {
  const cards = p.flat_types.map(f => {
    const notes = [];
    if (!isBlank(f.lease_years) && f.lease_years !== 99) notes.push(say('lease', { years: f.lease_years }));
    if (f.white_option) notes.push(isBlank(f.white_price_reduction_sgd) ? label('white_option')
      : say('white_option', { reduction: money(f.white_price_reduction_sgd) }));
    const price = isBlank(f.price_min) || isBlank(f.price_max) ? orNot(null) : range(f.price_min, f.price_max);
    return `<div class="card" data-flat="${esc(f.flat_type)}">
      <h4>${flatName(f)}</h4>
      <dl>${row('price_range', `<strong>${price}</strong>`)}
        ${row('floor_area', orNot(f.floor_area_sqm, sqm))}
        ${row('internal_floor_area', orNot(f.internal_floor_area_sqm, sqm))}
        ${row('units', orNot(f.units, num))}
        ${row('est_wait', orNot(f.est_wait_months, v => esc(say('est_wait', { months: v }))))}</dl>
      ${notes.map(n => `<p class="note">${esc(n)}</p>`).join('')}
    </div>`;
  }).join('');
  return `<h3>${esc(say('section_flats'))}</h3>${cards}<p class="small">${esc(say('price_note'))}</p>`;
}

// One scale for every middle-half bar in the panel, so bars can be compared by eye.
function barScale(levels) {
  const tiered = levels.filter(r => r.tier === '85+' || r.tier === '75+');
  if (!tiered.length) return null;
  const lo = d3.min(tiered, r => r.q1), hi = d3.max(tiered, r => r.q3);
  const pad = (hi - lo) * 0.08 || hi * 0.05;
  return d3.scaleLinear().domain([lo - pad, hi + pad]).range([4, 236]);
}

function middleHalfBar(r, x) {
  const [a, b, m] = [x(r.q1), x(r.q3), x(r.median)];
  return `<svg class="bar" viewBox="0 0 240 18" aria-hidden="true" focusable="false">
    <line class="bar-axis" x1="4" x2="236" y1="9" y2="9"/>
    <rect class="bar-mid" x="${a}" y="3" width="${Math.max(2, b - a)}" height="12" rx="2"/>
    <line class="bar-median" x1="${m}" x2="${m}" y1="0" y2="18"/></svg>`;
}

function resaleHtml(p) {
  const town = p.projects.town;
  const x = barScale(p.resale_levels);
  const comps = Object.fromEntries((p.hdb_resale_comparables || []).map(c => [c.flat_type, c]));
  const blocks = p.resale_levels.map((r, i) => {
    const c = comps[r.flat_type];
    // HDB's printed comparables, labelled with their basis.
    let hdb;
    if (!c) hdb = row('hdb_comparables', orNot(null));
    else if (c.no_comparables) hdb = row('hdb_comparables', `<span class="blank">${esc(say('hdb_comparables_none'))}</span>`);
    else hdb = row('hdb_comparables', `<strong>${range(c.resale_price_min, c.resale_price_max)}</strong>`)
      + `<p class="basis">${esc(say('hdb_comparables_basis', { area: c.resale_floor_area_sqm, lease: c.comparable_remaining_lease_years }))}</p>`;
    // The computed level, labelled with its basis (LEARNINGS_APPLIED Step 3).
    let ours = `<p class="basis-head">${esc(say('resale_basis'))}</p>`;
    if (r.tier === '85+' || r.tier === '75+') {
      const window_ = `${monthName(r.window_start)} to ${monthName(r.window_end)}`;
      const id = `full-${i}`;
      ours += `<p class="basis">${esc(say('resale_tier_label', { tier: r.tier, town: titleCase(r.resale_town), window: window_ }))}</p>
        <dl>${row('resale_median', `<strong class="big">${money1k(r.median)}</strong>`)}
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
      ours += `<p class="ref">${parts.map(esc).join(' ')}</p>`;
    } else {
      ours += `<p class="ref">${orNot(null, null, r.blank_reason)}</p>`;
    }
    const note = r.note ? `<p class="note">${esc(r.note)}</p>` : '';
    return `<div class="card" data-flat="${esc(r.flat_type)}"><h4>${esc(r.flat_type)}</h4>${note}<dl>${hdb}</dl>${ours}</div>`;
  }).join('');
  const notes = [...new Set((p.hdb_resale_comparables || []).map(c => c.comparable_lease_note).filter(Boolean))];
  const hdbNote = notes.map(n => `<p class="small"><strong>${esc(label('hdb_comparables_note'))}:</strong> ${esc(n)}</p>`).join('');
  const rounded = x ? `<p class="small">${esc(say('resale_rounded'))}</p>` : '';
  return `<h3>${esc(say('section_resale'))}</h3>${blocks}${rounded}${hdbNote}`;
}

function walkHtml(p) {
  const w = p.walk_to_mrt;
  const exit = isBlank(w.station_name) ? orNot(null) : esc(say('walk_mrt_exit', { station: titleCase(w.station_name), exit: w.exit_code }));
  return `<h3>${esc(say('section_walk'))}</h3>
    <dl>${row('walk_mrt_minutes', orNot(w.walk_minutes, v => `<strong>${esc(say('walk_mrt_minutes', { minutes: v }))}</strong>`))}
      ${row('walk_mrt_metres', orNot(w.walk_metres, v => esc(say('walk_mrt_metres', { metres: num(v) }))))}
      ${row('walk_mrt_exit', exit)}
      ${row('walk_mrt_start', orNot(w.start_point_basis, v => esc(say('walk_mrt_start', {}, v))))}</dl>
    <p class="note">${esc(say('walk_speed'))}</p>
    <div class="key">
      <svg viewBox="0 0 28 12" aria-hidden="true"><path d="M2 6H26" stroke="currentColor" stroke-width="3" stroke-linecap="round"/></svg><span>${esc(say('walk_key_route'))}</span>
      <svg viewBox="0 0 28 12" aria-hidden="true"><path d="M2 6H26" stroke="currentColor" stroke-width="2" stroke-dasharray="2 5" stroke-linecap="round"/></svg><span>${esc(say('walk_key_gap'))}</span>
      <svg viewBox="0 0 28 12" aria-hidden="true"><circle cx="14" cy="6" r="4" fill="currentColor"/></svg><span>${esc(say('walk_key_exit'))}</span>
    </div>`;
}

function ratesHtml(p, doc) {
  const head = `<h3>${esc(say('section_rates'))}</h3>`;
  if (doc.releases.rates_status === 'unpublished') return head + `<p class="blank">${esc(label('rates_unpublished'))}</p>`;
  const pools = (doc.rate_pools || []).filter(r => r.project_ids.includes(p.project_id));
  if (!pools.length) return head + `<p class="blank">${esc(say('not_published'))}</p>`;
  const names = Object.fromEntries(doc.projects.map(q => [q.project_id, q.projects.project_name]));
  const rates = doc.application_rates;
  const sameRow = (a, b) => a.as_at === b.as_at && a.section === b.section && a.town === b.town
    && (a.flat_type_printed || null) === (b.flat_type_printed || null);
  const asAt = [...new Set(pools.map(r => r.as_at))].sort();
  const final_ = rates.find(r => sameRow(r, pools[0])).final;
  const badge = final_ ? `<span class="badge final">${esc(label('rates_final_label'))}</span>`
    : `<span class="badge provisional">${esc(label('rates_provisional_label'))}</span>`;
  const blocks = pools.map(pool => {
    const rows = rates.filter(r => sameRow(r, pool));
    const first = rows[0];
    const title = [pool.section, pool.flat_type_printed].filter(Boolean).map(esc).join(' · ');
    const lines = [];
    if (pool.project_ids.length > 1) {
      const list = pool.project_ids.map(id => names[id]);
      lines.push(say('application_rate_pool', { projects: list.slice(0, -1).join(', ') + ' and ' + list[list.length - 1] }));
    }
    if (pool.flat_types.length > 1) {
      lines.push(say('application_rate_types_pooled', { types: pool.flat_types.slice(0, -1).join(', ') + ' and ' + pool.flat_types[pool.flat_types.length - 1] }));
    }
    const groups = rows.map(r => `<tr><th scope="row">${isBlank(r.applicant_group) ? esc(say('application_rate_no_group')) : esc(r.applicant_group)}</th>
      <td class="num">${orNot(r.rate, v => v.toFixed(1))}</td></tr>`).join('');
    return `<div class="card" data-flat="${esc(pool.flat_types.join('|'))}"><h4>${title}</h4>
      ${lines.map(l => `<p class="note">${esc(l)}</p>`).join('')}
      <dl>${row('application_rate_units', orNot(first.units, num))}${row('application_rate_applicants', orNot(first.applicants, num))}</dl>
      <table><thead><tr><th scope="col">${esc(say('application_rate_group_heading'))}</th><th scope="col" class="num">${esc(label('application_rate'))}</th></tr></thead>
      <tbody>${groups}</tbody></table></div>`;
  }).join('');
  return `${head}<p>${badge} ${esc(label('application_rate_as_at'))}: ${asAt.map(dayName).join(', ')}</p>
    ${blocks}<p class="small">${esc(say('application_rate_definition'))}</p>`;
}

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

function policyHtml(doc) {
  const ic = doc.reference.income_ceilings, gt = doc.reference.grant_tiers;
  const parts = [];
  if (ic) {
    parts.push(`<h4>${esc(label('income_ceiling'))}</h4>
      <p class="note">${esc(say('income_ceiling_household'))}</p>${policyMeta(ic)}
      <table><thead><tr><th scope="col">${esc(label('income_ceiling_category'))}</th><th scope="col" class="num">${esc(label('income_ceiling_amount'))}</th></tr></thead>
      <tbody>${ic.rows.map(r => `<tr><th scope="row">${esc(r.category)}</th><td class="num">${orNot(r.ceiling_sgd, money)}</td></tr>`).join('')}</tbody></table>`);
  }
  if (gt) {
    const schemes = d3.groups(gt.rows, r => r.scheme);
    parts.push(`<h4>${esc(label('grant_tiers'))}</h4>${policyMeta(gt)}` + schemes.map(([scheme, rows]) => `
      <table><caption>${esc(say('grant_scheme_heading', {}, scheme))}</caption><thead><tr><th scope="col">${orNot(rows[0].income_basis)}</th>
        <th scope="col" class="num">${esc(say('grant_amount', { scheme }))}</th></tr></thead>
      <tbody>${rows.map(r => `<tr><th scope="row">${esc(isBlank(r.income_min_sgd)
        ? say('grant_band', { max: money(r.income_max_sgd) }, 'open')
        : say('grant_band', { min: money(r.income_min_sgd), max: money(r.income_max_sgd) }, 'min'))}</th>
        <td class="num">${orNot(r.amount_sgd, money)}</td></tr>`).join('')}</tbody></table>`).join(''));
  }
  return `<details class="policy"><summary><h3>${esc(say('section_policy'))}</h3></summary>
    <p class="small">${esc(say('policy_reference_note'))}</p>${parts.join('')}</details>`;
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

function previewPanelHtml(r) {
  const name = isBlank(r.project_name) ? esc(r.town) : esc(r.project_name);
  return `<h2 id="panel-title">${name}</h2>
    <p><span class="badge preliminary">${esc(label('preliminary_label'))}</span> ${esc(say('preliminary_label'))}</p>
    <h3>${esc(say('section_preview'))}</h3>
    <dl>${row('preview_project_name', orNot(r.project_name))}
      ${row('preview_town', orNot(r.town))}
      ${row('preview_flat_types', orNot(r.flat_types, v => esc(v.split(' | ').join(', '))))}
      ${row('preview_approx_units', orNot(r.approx_units))}
      ${row('preview_location_note', orNot(r.approx_location_note))}</dl>
    <p class="small">${esc(say('preview_not_on_map'))}</p>`;
}
