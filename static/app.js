/* ==========================================================================
   Buscador de Documentos - lógica de la interfaz (JavaScript simple)
   Vistas: home -> results -> document. Métricas en un modal con Chart.js.
   ========================================================================== */
(() => {
  'use strict';

  const MIN_BETA = 0.1;
  const MAX_BETA = 10;

  const $ = (selector) => document.querySelector(selector);

  const els = {
    form: $('#search-form'),
    input: $('#search-input'),
    topk: $('#topk-select'),
    testBtn: $('#test-btn'),
    testMenu: $('#test-menu'),
    testList: $('#test-list'),
    metricsBtn: $('#metrics-btn'),
    resultsView: $('#results-view'),
    resultsList: $('#results-list'),
    documentView: $('#document-view'),
    backBtn: $('#back-btn'),
    docTitle: $('#doc-title'),
    docFaculty: $('#doc-faculty'),
    docWords: $('#doc-words'),
    docLinksList: $('#doc-links-list'),
    docLinksEmpty: $('#doc-links-empty'),
    docContent: $('#doc-content'),
    dialog: $('#metrics-dialog'),
    metricsClose: $('#metrics-close'),
    metricsQuery: $('#metrics-query'),
    metricsEmpty: $('#metrics-empty'),
    metricsContent: $('#metrics-content'),
    kpiPrecision: $('#kpi-precision'),
    kpiRecall: $('#kpi-recall'),
    kpiF: $('#kpi-f'),
    kpiFHint: $('#kpi-f-hint'),
    betaInput: $('#beta-input'),
    metricsDetail: $('#metrics-detail'),
    lineCanvas: $('#line-chart'),
    barCanvas: $('#bar-chart'),
    toast: $('#toast'),
  };

  const state = {
    query: '',
    results: [],
    hasMetrics: false,
    metrics: null,
    beta: 1,
    requestId: 0,
    scrollY: 0,
  };

  let lineChart = null;
  let barChart = null;
  let toastTimer = null;

  /* ---------------------------------------------------------------------- */
  /* Utilidades                                                              */
  /* ---------------------------------------------------------------------- */

  async function fetchJSON(url) {
    const response = await fetch(url, { headers: { Accept: 'application/json' } });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  }

  function showToast(message) {
    els.toast.textContent = message;
    els.toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { els.toast.hidden = true; }, 3500);
  }

  function formatValue(value) {
    return Number(value).toFixed(3);
  }

  function fBeta(precision, recall, beta) {
    const b2 = beta * beta;
    const denominator = b2 * precision + recall;
    return denominator === 0 ? 0 : ((1 + b2) * precision * recall) / denominator;
  }

  /** Cambia entre 'home', 'results' y 'document'. */
  function setView(view) {
    document.body.dataset.view = view;
    els.resultsView.hidden = view !== 'results';
    els.documentView.hidden = view !== 'document';
  }

  /* ---------------------------------------------------------------------- */
  /* Consultas de prueba                                                     */
  /* ---------------------------------------------------------------------- */

  function openTestMenu() {
    els.testMenu.hidden = false;
    els.testBtn.setAttribute('aria-expanded', 'true');
  }

  function closeTestMenu() {
    els.testMenu.hidden = true;
    els.testBtn.setAttribute('aria-expanded', 'false');
  }

  function renderTestQueries(queries) {
    els.testList.replaceChildren();
    for (const query of queries) {
      const item = document.createElement('li');
      item.setAttribute('role', 'none');

      const button = document.createElement('button');
      button.type = 'button';
      button.setAttribute('role', 'menuitem');
      button.textContent = query.text;
      button.addEventListener('click', () => {
        els.input.value = query.text; // solo reemplaza el valor del input
        closeTestMenu();
        els.input.focus();
      });

      item.append(button);
      els.testList.append(item);
    }
  }

  async function loadTestQueries() {
    try {
      const data = await fetchJSON('/api/test-queries');
      renderTestQueries(data.queries);
    } catch (error) {
      els.testList.replaceChildren();
      const message = document.createElement('p');
      message.className = 'test-menu-error';
      message.textContent = 'No se pudieron cargar las consultas de prueba.';
      els.testList.append(message);
    }
  }

  els.testBtn.addEventListener('click', (event) => {
    event.stopPropagation();
    if (els.testMenu.hidden) openTestMenu();
    else closeTestMenu();
  });

  document.addEventListener('click', (event) => {
    if (!els.testMenu.hidden && !els.testMenu.contains(event.target)) closeTestMenu();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !els.testMenu.hidden) {
      closeTestMenu();
      els.testBtn.focus();
    }
  });

  /* ---------------------------------------------------------------------- */
  /* Búsqueda y resultados                                                   */
  /* ---------------------------------------------------------------------- */

  function showResultsMessage(text, kind) {
    els.resultsList.replaceChildren();
    const message = document.createElement('p');
    message.className = `results-message ${kind || ''}`.trim();
    message.textContent = text;
    els.resultsList.append(message);
  }

  function renderResults() {
    els.resultsList.replaceChildren();

    if (!state.results.length) {
      showResultsMessage('No se encontraron documentos para esta consulta.');
      return;
    }

    const fragment = document.createDocumentFragment();
    for (const result of state.results) {
      const article = document.createElement('article');
      article.className = 'result';

      const link = document.createElement('a');
      link.className = 'result-title';
      link.href = `#doc-${result.id}`;
      link.textContent = result.title;
      link.addEventListener('click', (event) => {
        event.preventDefault();
        openDocument(result.id);
      });

      const snippet = document.createElement('p');
      snippet.className = 'result-snippet'; // el CSS lo recorta a 2 renglones
      snippet.textContent = result.snippet;

      article.append(link, snippet);
      fragment.append(article);
    }
    els.resultsList.append(fragment);
  }

  async function runSearch() {
    const query = els.input.value.trim();
    if (!query) {
      els.input.focus();
      return;
    }

    const topK = parseInt(els.topk.value, 10) || 10;
    const requestId = ++state.requestId; // descarta respuestas obsoletas
    state.query = query;

    setView('results');
    window.scrollTo(0, 0);
    showResultsMessage('Buscando…');

    try {
      const params = new URLSearchParams({ q: query, top_k: String(topK) });
      const data = await fetchJSON(`/api/search?${params}`);
      if (requestId !== state.requestId) return;

      state.results = data.results || [];
      state.hasMetrics = Boolean(data.has_metrics);
      state.metrics = data.metrics || null;
      renderResults();
    } catch (error) {
      if (requestId !== state.requestId) return;
      state.results = [];
      state.hasMetrics = false;
      state.metrics = null;
      showResultsMessage('No se pudo completar la búsqueda. Inténtalo de nuevo.', 'error');
    }
  }

  els.form.addEventListener('submit', (event) => {
    event.preventDefault();
    runSearch();
  });

  // Si cambia top_k estando en resultados, se repite la búsqueda.
  els.topk.addEventListener('change', () => {
    if (document.body.dataset.view === 'results' && els.input.value.trim()) runSearch();
  });

  /* ---------------------------------------------------------------------- */
  /* Vista de documento                                                      */
  /* ---------------------------------------------------------------------- */

  function renderDocLinks(links) {
    els.docLinksList.replaceChildren();
    els.docLinksEmpty.hidden = links.length > 0;

    for (const link of links) {
      const item = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'doc-link-btn';
      button.textContent = link.title;
      button.addEventListener('click', () => openDocument(link.id));
      item.append(button);
      els.docLinksList.append(item);
    }
  }

  function renderDocument(doc) {
    els.docTitle.textContent = doc.title;
    els.docFaculty.textContent = `Facultad de ${doc.faculty}`;

    const words = Number(doc.word_count) || 0;
    els.docWords.textContent =
      `${words.toLocaleString('es-MX')} ${words === 1 ? 'palabra' : 'palabras'}`;

    els.docContent.replaceChildren();
    const paragraphs = String(doc.content).split(/\n{2,}/);
    for (const text of paragraphs) {
      const p = document.createElement('p');
      p.textContent = text.trim();
      els.docContent.append(p);
    }

    renderDocLinks(doc.links || []);
  }

  async function openDocument(id) {
    // Solo se recuerda el scroll de la lista de resultados; al saltar entre
    // documentos enlazados no se sobrescribe, así "Regresar" vuelve a donde estabas.
    if (document.body.dataset.view === 'results') state.scrollY = window.scrollY;
    try {
      const doc = await fetchJSON(`/api/document/${encodeURIComponent(id)}`);
      renderDocument(doc);
      setView('document');
      window.scrollTo(0, 0);
    } catch (error) {
      showToast('No se pudo abrir el documento.');
    }
  }

  els.backBtn.addEventListener('click', () => {
    setView('results');
    window.scrollTo(0, state.scrollY);
  });

  /* ---------------------------------------------------------------------- */
  /* Modal de métricas                                                       */
  /* ---------------------------------------------------------------------- */

  function destroyCharts() {
    if (lineChart) { lineChart.destroy(); lineChart = null; }
    if (barChart) { barChart.destroy(); barChart = null; }
  }

  function chartTheme() {
    const styles = getComputedStyle(document.documentElement);
    const read = (name) => styles.getPropertyValue(name).trim();
    return {
      text: read('--muted'),
      grid: read('--border'),
      precision: read('--c-precision'),
      recall: read('--c-recall'),
      f: read('--c-f'),
    };
  }

  function fLabel() {
    return `Medida F (β = ${state.beta})`;
  }

  /** Serie acumulada de F_β recalculada con el β elegido. */
  function fSeries() {
    const { precision, recall } = state.metrics.cumulative;
    return precision.map((p, i) => Number(fBeta(p, recall[i], state.beta).toFixed(4)));
  }

  function updateFValue() {
    const { precision, recall } = state.metrics;
    els.kpiF.textContent = formatValue(fBeta(precision, recall, state.beta));
    els.kpiFHint.textContent = `F con β = ${state.beta}`;
  }

  function drawCharts() {
    destroyCharts();

    if (typeof Chart === 'undefined') {
      showToast('No se pudo cargar Chart.js. Revisa la conexión a internet.');
      return;
    }

    const metrics = state.metrics;
    const theme = chartTheme();
    Chart.defaults.color = theme.text;
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;

    lineChart = new Chart(els.lineCanvas, {
      type: 'line',
      data: {
        labels: metrics.cumulative.k,
        datasets: [
          {
            label: 'Precisión',
            data: metrics.cumulative.precision,
            borderColor: theme.precision,
            backgroundColor: theme.precision,
            tension: 0.25,
            pointRadius: 3,
          },
          {
            label: 'Exhaustividad',
            data: metrics.cumulative.recall,
            borderColor: theme.recall,
            backgroundColor: theme.recall,
            tension: 0.25,
            pointRadius: 3,
          },
          {
            label: fLabel(),
            data: fSeries(),
            borderColor: theme.f,
            backgroundColor: theme.f,
            borderDash: [6, 4],
            tension: 0.25,
            pointRadius: 3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        layout: { padding: { top: 8 } },
        scales: {
          x: {
            title: { display: true, text: 'Posición en el ranking (k)' },
            grid: { color: theme.grid },
          },
          y: {
            min: 0,
            max: 1,
            title: { display: true, text: 'Valor' },
            grid: { color: theme.grid },
          },
        },
        plugins: {
          legend: { position: 'bottom' },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.dataset.label}: ${formatValue(ctx.parsed.y)}`,
            },
          },
        },
      },
    });

    barChart = new Chart(els.barCanvas, {
      type: 'bar',
      data: {
        labels: metrics.p_at_k.k.map((k) => `P@${k}`),
        datasets: [
          {
            label: 'Precisión en k',
            data: metrics.p_at_k.values,
            backgroundColor: theme.precision,
            borderRadius: 6,
            maxBarThickness: 48,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        layout: { padding: { top: 8 } },
        scales: {
          x: { grid: { display: false } },
          y: {
            min: 0,
            max: 1,
            title: { display: true, text: 'Precisión' },
            grid: { color: theme.grid },
          },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => `Precisión: ${formatValue(ctx.parsed.y)}`,
            },
          },
        },
      },
    });
  }

  function renderMetrics() {
    const metrics = state.metrics;
    els.kpiPrecision.textContent = formatValue(metrics.precision);
    els.kpiRecall.textContent = formatValue(metrics.recall);
    els.betaInput.value = String(state.beta);
    updateFValue();
    els.metricsDetail.textContent =
      `${metrics.relevant_retrieved} de ${metrics.total_relevant} documentos relevantes ` +
      `recuperados en los primeros ${metrics.k} resultados.`;
    drawCharts();
  }

  function openMetrics() {
    els.metricsQuery.textContent = `Consulta: “${state.query}”`;

    const available = state.hasMetrics && state.metrics;
    els.metricsEmpty.hidden = Boolean(available);
    els.metricsContent.hidden = !available;

    els.dialog.showModal();
    // Las gráficas se crean con el modal ya visible para que midan bien su contenedor.
    if (available) renderMetrics();
  }

  els.metricsBtn.addEventListener('click', openMetrics);
  els.metricsClose.addEventListener('click', () => els.dialog.close());

  // Clic en el fondo oscuro cierra el modal.
  els.dialog.addEventListener('click', (event) => {
    if (event.target === els.dialog) els.dialog.close();
  });

  // Las gráficas no se conservan: se liberan al cerrar.
  els.dialog.addEventListener('close', destroyCharts);

  els.betaInput.addEventListener('input', () => {
    const value = parseFloat(els.betaInput.value);
    if (!Number.isFinite(value) || value < MIN_BETA || value > MAX_BETA) return;
    state.beta = value;
    if (!state.metrics) return;

    updateFValue();
    if (lineChart) {
      lineChart.data.datasets[2].label = fLabel();
      lineChart.data.datasets[2].data = fSeries();
      lineChart.update();
    }
  });

  /* ---------------------------------------------------------------------- */
  /* Inicio                                                                  */
  /* ---------------------------------------------------------------------- */

  setView('home');
  loadTestQueries();
  els.input.focus();
})();
