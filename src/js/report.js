// ============================== report.js ==============================
// Relatório A4 (logo, filtros por extenso, mapa enquadrado, indicadores, gráficos, tabela) -> impressão / "Salvar como PDF".
const REPORT_MAP = { w: 900, h: 600 };
const REPORT_MAX_ROWS = 100;

function reportFilters(ds) {
  const sc = META.cenarios.find((c) => c.id === state.scn), cs = catSel(ds, state.cat);
  const cat = cs < 0 ? (ds.key === 'pessoas' ? 'todos os modais' : 'todas as categorias de carga') : ds.cats[cs].l;
  const unit = state.unit != null ? ds.name[state.unit] : null;
  const modo = state.mode === 'pontos' ? 'pontos e fluxos' : `coroplético por ${state.mode === 'uf' ? 'UF' : 'município'} (${METRIC_LABEL[state.metric]})`;
  const rota = state.route === 'off' ? 'linhas de desejo (arcos)' : state.route === 'pre' ? 'rotas rodoviárias pré-calculadas' : 'rotas rodoviárias com consulta online';
  const cmp = state.cmp ? META.cenarios.find((c) => c.id === state.cmp) : null;
  const items = [
    ['Base de dados', `${DS_LABEL[ds.key]} (${ds.unitLabel})`],
    [META.rotulo_cenario === 'HORIZONTE' ? 'Horizonte' : 'Cenário', `${META.pnl} · ${sc.label}`],
    ['Unidade selecionada', unit ? `${unit}, como ${state.dir}` : 'nenhuma (Brasil)'],
    [ds.key === 'pessoas' ? 'Modal' : 'Categoria de carga', cat],
    ['UF/região de origem', filterLabel(state.fo)],
    ['UF/região de destino', filterLabel(state.fd)],
    ['Quantidade exibida', String(state.topN)],
    ['Representação', `${modo}; ${rota}`],
  ];
  if (cmp) items.push(['Comparação com', cmp.label]);
  const alvo = unit
    ? `os fluxos de ${DS_LABEL[ds.key].toLowerCase()} ${state.dir === 'origem' ? 'com origem em' : 'com destino a'} ${unit}`
    : `os fluxos de ${DS_LABEL[ds.key].toLowerCase()} no Brasil`;
  const geo = (state.fo || state.fd) ? `, restritos à origem "${filterLabel(state.fo)}" e ao destino "${filterLabel(state.fd)}"` : ', sem restrição geográfica de origem ou destino';
  const text = `Este relatório apresenta ${alvo} no horizonte ${sc.label} (${META.pnl}), considerando ${cat}${geo}. ` +
    `São destacados ${unit ? 'os ' + state.topN + (state.dir === 'origem' ? ' principais destinos' : ' principais origens') : 'os ' + state.topN + ' maiores pares origem–destino'}` +
    `${cmp ? `, com comparação ao horizonte ${cmp.label}` : ''}.`;
  return { items, text, sc };
}

function reportRows(ctx) {
  const ds = ctx.ds, list = state.unit == null ? ctx.topNational : ctx.conns;
  return list.slice(0, Math.min(state.topN, REPORT_MAX_ROWS)).map((t) => ({
    name: state.unit == null ? `${ds.name[t.o]} → ${ds.name[t.d]}` : ds.name[t.other], val: t.val, km: ctx.S.dist[t.e],
  }));
}

function reportBars(rows, color) {
  const W = 700, rh = 20, lw = 270, vw = 90, H = rows.length * rh + 4, mx = Math.max(1, ...rows.map((r) => r.val));
  return `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg">` + rows.map((r, i) => {
    const y = i * rh + 2, w = Math.max(1, r.val / mx * (W - lw - vw));
    const n = r.name.length > 44 ? r.name.slice(0, 43) + '…' : r.name;
    return `<text x="${lw - 8}" y="${y + 13}" text-anchor="end" font-size="11" fill="#1d2b3a">${escapeHtml(n)}</text>
      <rect x="${lw}" y="${y + 3}" width="${w.toFixed(1)}" height="13" rx="2" fill="${r.color || color}"/>
      <text x="${lw + w + 6}" y="${y + 13}" font-size="10.5" fill="#46586b">${r.label || fmtShort(r.val)}</text>`;
  }).join('') + '</svg>';
}

// composição por modal/categoria do recorte atual (unidade selecionada ou Brasil filtrado)
function reportComposition(ctx) {
  const ds = ctx.ds, S = ctx.S, mo = maskFor(ds, state.fo), md = maskFor(ds, state.fd), tot = ds.cats.map(() => 0);
  const add = (e) => { for (let k = 0; k < tot.length; k++) tot[k] += S.v[k][e] / ds.scale; };
  if (state.unit != null) ctx.conns.forEach((t) => add(t.e));
  else for (let e = 0; e < S.n; e++) if ((!mo || mo[S.o[e]]) && (!md || md[S.d[e]])) add(e);
  const all = tot.reduce((a, b) => a + b, 0);
  return ds.cats.map((c, k) => ({ name: c.l, val: tot[k], color: c.c, label: `${fmtShort(tot[k])} (${all > 0 ? nf1.format(tot[k] / all * 100) : 0}%)` }));
}

// mapa em tamanho fixo, tema claro e enquadrado no que está sendo analisado
async function reportCapture() {
  const el = $('leaflet-map'), m = MAP.map, keep = { theme: state.theme, w: el.style.width, h: el.style.height, c: m.getCenter(), z: m.getZoom() };
  const out = {};
  try {
    state.theme = 'light'; document.documentElement.dataset.theme = 'light'; styleBase();
    el.style.width = REPORT_MAP.w + 'px'; el.style.height = REPORT_MAP.h + 'px';
    m.invalidateSize({ animate: false });
    await render();
    const ds = curDs(), pts = [];
    const push = (i) => { if (isFinite(ds.la[i]) && isFinite(ds.lo[i]) && ds.uf[i] >= 0) pts.push([ds.la[i], ds.lo[i]]); };
    if (state.unit != null) { push(state.unit); CTX.top.forEach((t) => push(t.other)); }
    else if (state.fo || state.fd) {
      const mo = maskFor(ds, state.fo), md = maskFor(ds, state.fd);
      for (let i = 0; i < ds.n; i++) if ((mo && mo[i]) || (md && md[i])) push(i);
    }
    m.invalidateSize({ animate: false });
    if (pts.length > 1) m.fitBounds(L.latLngBounds(pts), { padding: [50, 50], maxZoom: 8.5, animate: false }); else fitBrazil();
    MAP.fitPending = false;
    await render(); await tick();
    out.ctx = CTX;
    out.map = mapSvg(false).svg;
    out.mapLegend = $('map-legend-row').innerHTML;
    out.cards = $('ind-grid').innerHTML;
    out.note = $('ind-note').textContent;
    const sk = $('sankey-svg').cloneNode(true); sk.removeAttribute('id'); sk.setAttribute('viewBox', `0 -34 ${SK_W} ${SK_H + 40}`);
    out.sankey = sk.outerHTML; out.skTitle = $('sankey-title').textContent; out.skSub = $('sankey-sub').textContent;
    out.catLegend = $('cat-legend').innerHTML;
  } finally {
    state.theme = keep.theme; document.documentElement.dataset.theme = keep.theme;
    el.style.width = keep.w; el.style.height = keep.h; styleBase();
    m.invalidateSize({ animate: false }); m.setView(keep.c, keep.z, { animate: false });
    await render();
  }
  return out;
}

function closeReport() { const r = $('report'); if (r) r.remove(); document.body.classList.remove('report-open'); document.title = META.titulo; }

async function openReport() {
  if (state.view === 'agg') { toast('Abra a aba Pessoas ou Cargas para gerar o relatório'); return; }
  closeReport(); toast('Montando o relatório…');
  const cap = await reportCapture(), ctx = cap.ctx, ds = ctx.ds, f = reportFilters(ds), rows = reportRows(ctx);
  const now = new Date(), quando = now.toLocaleDateString('pt-BR') + ' ' + now.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
  const unit = state.unit != null ? ds.name[state.unit] : 'Brasil';
  const sec = (title, tag, body) => `<section class="r-card"><div class="r-head"><span>${title}</span><span>${escapeHtml(tag || '')}</span></div><div class="r-body">${body}</div></section>`;
  const div = document.createElement('div');
  div.id = 'report';
  div.innerHTML = `
  <div class="r-toolbar"><button type="button" class="r-btn primary" id="r-print">Imprimir / salvar em PDF</button><button type="button" class="r-btn" id="r-close">Fechar</button></div>
  <div class="r-page">
    <header class="r-top"><img src="${$('antt-logo-src').src}" alt="ANTT — Agência Nacional de Transportes Terrestres">
      <div><b>Matriz Origem–Destino · ${escapeHtml(META.pnl)}</b><span>Inteligência de Planejamento · gerado em ${quando}</span></div></header>
    <div class="r-note"><b>NOTA TÉCNICA:</b> os valores são <b>projeções</b> do ${escapeHtml(META.pnl)} (EPL/Infra S.A.), não dados observados. Distâncias em linha reta entre pontos de referência; o traçado no mapa não representa afetação nem decisão sobre empreendimentos.</div>
    ${sec('RECORTE DA ANÁLISE', unit, `<p class="r-text">${escapeHtml(f.text)}</p><dl class="r-filters">${f.items.map(([k, v]) => `<div><dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}</dd></div>`).join('')}</dl>`)}
    <figure class="r-map">${cap.map}<div class="r-legend">${cap.mapLegend}</div></figure>
    ${sec('INDICADORES', f.sc.label, `<div class="r-ind">${cap.cards}</div><p class="r-small">${escapeHtml(cap.note)}</p>`)}
    ${sec('COMPOSIÇÃO POR ' + (ds.key === 'pessoas' ? 'MODAL' : 'CATEGORIA DE CARGA'), ds.unitLabel, reportBars(reportComposition(ctx), '#00509a'))}
    ${sec(escapeHtml(cap.skTitle).toUpperCase(), cap.skSub, `<div class="r-sankey">${cap.sankey}</div><div class="r-legend">${cap.catLegend}</div>`)}
    ${rows.length ? sec(state.unit == null ? 'MAIORES PARES ORIGEM–DESTINO' : (state.dir === 'origem' ? 'PRINCIPAIS DESTINOS' : 'PRINCIPAIS ORIGENS'), `${rows.length} itens`,
      reportBars(rows.slice(0, 20), '#227a43') + `<table class="r-table"><thead><tr><th>#</th><th>${state.unit == null ? 'Origem → destino' : 'Município / zona'}</th><th>${escapeHtml(ds.unitLabel)}</th><th>km (linha reta)</th></tr></thead><tbody>` +
      rows.map((r, i) => `<tr><td>${i + 1}</td><td>${escapeHtml(r.name)}</td><td>${fmtInt(r.val)}</td><td>${r.km >= 0 ? fmtInt(r.km) : '–'}</td></tr>`).join('') + '</tbody></table>') : ''}
    <footer class="r-foot"><b>Fontes:</b> matrizes OD ${escapeHtml(META.pnl)} — EPL/Infra S.A.; malhas municipais e estaduais — IBGE; demais países — Natural Earth. Documento gerado automaticamente pelo painel; não constitui manifestação oficial da Agência.</footer>
  </div>`;
  document.body.appendChild(div);
  document.body.classList.add('report-open');
  document.title = `ANTT - Matriz OD ${META.pnl} - ${unit} - ${f.sc.label}`;   // vira o nome sugerido do PDF
  $('r-close').addEventListener('click', closeReport);
  $('r-print').addEventListener('click', () => window.print());
  div.scrollTop = 0;
}
