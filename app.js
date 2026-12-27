/* ==========================================================================
   Post-AI 6대 섹터 투자동향 대시보드 — Frontend Application Logic
   ========================================================================== */

(() => {
  "use strict";

  const REGION_LABELS = {
    global: "글로벌 전체",
    na: "북미 (North America)",
    eu: "유럽 (Europe)",
    asia: "아시아 (Asia)",
    kr: "한국 (South Korea)",
  };

  const REGION_SHORT = {
    global: "글로벌",
    na: "북미",
    eu: "유럽",
    asia: "아시아",
    kr: "한국",
  };

  const API_LABELS = {
    yahoo_finance: "Yahoo Finance 시세",
    portfolios_5y: "5년 포트폴리오 백테스트",
    clinical_trials: "ClinicalTrials.gov v2",
    arxiv: "arXiv 학술 논문",
    nih_reporter: "NIH RePORTER v2",
    sec_edgar: "SEC EDGAR 공시",
    rss_news: "글로벌·한국 RSS 뉴스",
  };

  const state = {
    data: null,
    tab: "overview",
    region: "global",
    currency: "USD", // "USD" | "KRW"
    comparePeriod: "1y", // "1y" | "3m" | "1m" | "1d"
    linePreset: "global",
    activeLineSymbols: new Set(["MOO", "XBI", "QTUM", "URA", "UFO", "BOTZ", "CIBR", "QQQ"]),
    portfolioHorizon: "5y", // "1y" | "3y" | "5y"
    portfolioDetailHorizon: "5y",
    portfolioSector: "ai_security",
    portfolioOverlays: new Set(["QQQ"]),
    ctFilter: "all",
    nihCategory: "all",
    secForm: "ALL",
    secSector: "all",
    arxivSector: "robotics",
    hubSector: "all",
    hubLang: "all",
    hubSource: "all",
    hubQuery: "",
    charts: {},
    deferredPrompt: null,
  };

  // ------------------------------------------------------------------------
  // Formatting & Currency Utilities
  // ------------------------------------------------------------------------
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const getFxRate = () => (state.data && state.data.fx && state.data.fx.usd_krw) || 1350;

  function fmtPct(v, digits = 1) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    const num = Number(v);
    const sign = num > 0 ? "+" : "";
    return `${sign}${num.toFixed(digits)}%`;
  }

  function pctClass(v) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "muted";
    return Number(v) >= 0 ? "pos" : "neg";
  }

  // Format a value stored in USD into active display currency (USD or KRW)
  function fmtUsdAmount(usdVal, compact = false) {
    if (usdVal === null || usdVal === undefined) return "—";
    const fx = getFxRate();
    if (state.currency === "KRW") {
      const krw = usdVal * fx;
      if (compact) {
        if (Math.abs(krw) >= 1e12) return `₩${(krw / 1e12).toFixed(1)}조`;
        if (Math.abs(krw) >= 1e8) return `₩${Math.round(krw / 1e8).toLocaleString("ko-KR")}억`;
        if (Math.abs(krw) >= 1e4) return `₩${Math.round(krw / 1e4).toLocaleString("ko-KR")}만`;
      }
      return `₩${Math.round(krw).toLocaleString("ko-KR")}`;
    }
    if (compact) {
      if (Math.abs(usdVal) >= 1e12) return `$${(usdVal / 1e12).toFixed(2)}T`;
      if (Math.abs(usdVal) >= 1e9) return `$${(usdVal / 1e9).toFixed(1)}B`;
      if (Math.abs(usdVal) >= 1e6) return `$${(usdVal / 1e6).toFixed(1)}M`;
      if (Math.abs(usdVal) >= 1e3) return `$${(usdVal / 1e3).toFixed(1)}K`;
    }
    return `$${Number(usdVal).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }

  // Format a value stored in KRW into active display currency (USD or KRW)
  function fmtKrwAmount(krwVal) {
    if (krwVal === null || krwVal === undefined) return "—";
    const fx = getFxRate();
    if (state.currency === "USD") {
      const usd = krwVal / fx;
      return `$${usd.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    }
    return `₩${Math.round(krwVal).toLocaleString("ko-KR")}`;
  }

  // Format billions of USD (e.g. market size 295.0B) in USD or KRW
  function fmtUsdBillions(billions) {
    if (billions === null || billions === undefined) return "—";
    const fx = getFxRate();
    if (state.currency === "KRW") {
      const jo = (billions * 1e9 * fx) / 1e12;
      if (jo >= 10) return `₩${jo.toFixed(1)}조`;
      if (jo >= 1) return `₩${jo.toFixed(2)}조`;
      return `₩${Math.round(jo * 10000).toLocaleString("ko-KR")}억`;
    }
    if (billions >= 1000) return `$${(billions / 1000).toFixed(2)}T`;
    if (billions >= 10) return `$${billions.toFixed(0)}B`;
    return `$${billions.toFixed(2)}B`;
  }

  function getSectorMeta(sectorId) {
    return (state.data?.sectors || []).find((s) => s.id === sectorId) || {
      id: sectorId,
      name_ko: sectorId,
      short_ko: sectorId,
      color: "#475569",
    };
  }

  function destroyChart(key) {
    if (state.charts[key]) {
      state.charts[key].destroy();
      delete state.charts[key];
    }
  }

  // ------------------------------------------------------------------------
  // Bootstrap & Data Loading
  // ------------------------------------------------------------------------
  async function init() {
    bindGlobalEvents();
    registerPwa();

    try {
      const resp = await fetch("./data/dashboard_data.json", { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.data = await resp.json();

      document.getElementById("loadingState").hidden = true;
      document.getElementById("tab-overview").hidden = false;

      renderHeaderAndStatus();
      populateHubSourceDropdown();
      renderAll();
    } catch (err) {
      document.getElementById("loadingState").innerHTML =
        `데이터를 불러오지 못했습니다 (${esc(err.message)}). 잠시 후 새로고침해 주세요.`;
    }
  }

  function renderAll() {
    if (!state.data) return;
    renderOverviewTab();
    if (state.tab === "portfolio") renderPortfolioTab();
    if (state.tab === "compare") renderCompareTab();
    if (state.tab === "research") renderResearchTab();
    if (state.tab === "filings") renderFilingsTab();
    if (state.tab === "hub") renderHubTab();
  }

  function switchTab(tabId, scrollTargetId = null) {
    state.tab = tabId;
    document.querySelectorAll(".tab-panel").forEach((el) => {
      const active = el.id === `tab-${tabId}`;
      el.classList.toggle("active", active);
      el.hidden = !active;
    });
    document.querySelectorAll(".nav-btn, .m-nav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabId);
    });
    if (state.data) {
      if (tabId === "overview") renderOverviewTab();
      if (tabId === "portfolio") renderPortfolioTab();
      if (tabId === "compare") renderCompareTab();
      if (tabId === "research") renderResearchTab();
      if (tabId === "filings") renderFilingsTab();
      if (tabId === "hub") renderHubTab();
    }
    if (scrollTargetId) {
      requestAnimationFrame(() => {
        const el = document.getElementById(scrollTargetId);
        if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    } else {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  // ------------------------------------------------------------------------
  // Header & API Pipeline Status Drawer
  // ------------------------------------------------------------------------
  function renderHeaderAndStatus() {
    const { meta, fx } = state.data;
    document.getElementById("headerUpdateText").textContent =
      `최근 갱신 ${meta.generated_at_kst} · 매일 07:00 KST 자동 업데이트`;

    const fxRate = Number(fx.usd_krw || 0);
    const fxChg = fmtPct(fx.change_1d_pct, 2);
    document.getElementById("fxRateLabel").textContent = `1$ = ₩${fxRate.toLocaleString("ko-KR", { maximumFractionDigits: 1 })}`;
    document.getElementById("fxMobileHint").textContent = `USD/KRW ₩${fxRate.toFixed(1)} (${fxChg})`;

    const statuses = Object.entries(meta.api_status || {});
    const okCount = statuses.filter(([, v]) => v.ok).length;
    const dot = document.getElementById("apiOverallDot");
    dot.classList.toggle("warn", okCount < statuses.length);
    document.getElementById("apiOverallText").textContent = `공개 API ${okCount}/${statuses.length} 정상`;

    const grid = document.getElementById("apiDrawerGrid");
    grid.innerHTML = statuses
      .map(([key, val]) => {
        const badge = val.ok
          ? `<span class="badge badge-pos">정상</span>`
          : `<span class="badge badge-warn">폴백</span>`;
        return `
          <div class="api-status-item">
            <div class="api-status-head">
              <span>${esc(API_LABELS[key] || key)}</span>
              ${badge}
            </div>
            <div class="muted">${esc(val.detail || "")}</div>
          </div>`;
      })
      .join("");
  }

  // ------------------------------------------------------------------------
  // TAB 1: Overview (Briefing, Featured News, Macro, Region KPIs, 6 Sectors)
  // ------------------------------------------------------------------------
  function renderOverviewTab() {
    const { briefing, news, markets, sectors } = state.data;
    const region = state.region;

    // 1. Briefing Card
    document.getElementById("briefingDateKst").textContent = briefing.generated_date_kst || "";
    document.getElementById("briefingHeadline").textContent = briefing.headline || "";
    document.getElementById("briefingBullets").innerHTML = (briefing.bullets || [])
      .map(
        (b) => `
        <li class="briefing-item">
          <span class="briefing-tag">${esc(b.tag)}</span>
          <span>${esc(b.text)}</span>
        </li>`
      )
      .join("");

    // 2. Featured News (filter smoothly if region != global)
    let featPool = news.featured || [];
    if (region !== "global") {
      const regMatches = (news.items || []).filter((n) =>
        region === "asia" ? n.region === "asia" || n.region === "kr" : n.region === region
      );
      if (regMatches.length >= 3) {
        featPool = regMatches.slice(0, 6);
        document.getElementById("featuredNewsMeta").textContent = `${REGION_SHORT[region]} 중심 ${featPool.length}건`;
      } else {
        document.getElementById("featuredNewsMeta").textContent = `글로벌·한국 핵심 ${featPool.length}건`;
      }
    } else {
      document.getElementById("featuredNewsMeta").textContent = `글로벌·한국 핵심 ${Math.min(6, featPool.length)}건`;
    }

    document.getElementById("featuredNewsList").innerHTML = featPool
      .slice(0, 6)
      .map((item) => {
        const sec = getSectorMeta(item.sector_id);
        return `
          <a class="news-mini" href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">
            <div class="news-mini-meta">
              <span class="sector-dot" style="background:${esc(sec.color)}; width:7px; height:7px;"></span>
              <strong>${esc(sec.short_ko)}</strong>
              <span>·</span>
              <span>${esc(item.source)}</span>
              <span>·</span>
              <span class="num">${esc(item.date_kst)}</span>
            </div>
            <div class="news-mini-title">${esc(item.title)}</div>
          </a>`;
      })
      .join("");

    // 3. Macro Benchmark Strip
    const bms = markets.benchmarks || {};
    const macroList = [
      { sym: "QQQ", label: "Nasdaq-100 (QQQ)", kind: "usd" },
      { sym: "NVDA", label: "NVIDIA (AI 기준)", kind: "usd" },
      { sym: "^KS11", label: "KOSPI 지수", kind: "idx" },
      { sym: "^TNX", label: "미국 10년물 금리", kind: "pct" },
      { sym: "KRW=X", label: "USD/KRW 환율", kind: "fx" },
    ];
    document.getElementById("macroStrip").innerHTML = macroList
      .map((m) => {
        const d = bms[m.sym];
        if (!d) return "";
        let priceTxt = "—";
        if (m.kind === "usd") priceTxt = fmtUsdAmount(d.price);
        else if (m.kind === "idx") priceTxt = Number(d.price).toLocaleString("ko-KR", { maximumFractionDigits: 1 });
        else if (m.kind === "pct") priceTxt = `${Number(d.price).toFixed(2)}%`;
        else if (m.kind === "fx") priceTxt = `₩${Number(d.price).toLocaleString("ko-KR", { maximumFractionDigits: 1 })}`;

        return `
          <div class="macro-card">
            <div class="macro-label">
              <span>${esc(m.label)}</span>
              <span class="num">${esc(m.sym)}</span>
            </div>
            <div class="macro-val num">${priceTxt}</div>
            <div class="macro-sub num">
              <span class="${pctClass(d.change_1d_pct)}">1D ${fmtPct(d.change_1d_pct, 2)}</span>
              <span class="${pctClass(d.change_1y_pct)}">1Y ${fmtPct(d.change_1y_pct, 1)}</span>
            </div>
          </div>`;
      })
      .join("");

    // 4. Region KPI Summary
    document.getElementById("regionSectionTitle").textContent =
      `${REGION_LABELS[region]} — Post-AI 7대 섹터 핵심 지표`;

    const totalTamB = sectors.reduce((acc, s) => acc + (s.regional_metrics[region]?.market_size_usd_b || 0), 0);
    const totalVcB = sectors.reduce((acc, s) => acc + (s.regional_metrics[region]?.annual_vc_usd_b || 0), 0);
    const avgCagr =
      sectors.reduce((acc, s) => acc + (s.regional_metrics[region]?.cagr_pct || 0), 0) / Math.max(1, sectors.length);

    const comp = markets.sector_comparison || [];
    const avgEtf1y =
      comp.reduce((acc, c) => acc + (c.etf_1y_pct || 0), 0) / Math.max(1, comp.length);
    const avgKr1y =
      comp.reduce((acc, c) => acc + (c.kr_1y_pct || 0), 0) / Math.max(1, comp.length);
    const focus1y = region === "kr" ? avgKr1y : avgEtf1y;
    const focus1yLabel = region === "kr" ? "한국 7대 대표주 평균 1년 수익률" : "글로벌 7대 ETF 평균 1년 수익률";

    document.getElementById("regionKpiRow").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">${esc(REGION_SHORT[region])} 7대 섹터 합산 시장규모</div>
        <div class="kpi-value num">${fmtUsdBillions(totalTamB)}</div>
        <div class="kpi-hint">${state.currency} 환산 · 7대 Post-AI 합계</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">${esc(REGION_SHORT[region])} 연간 민간 VC 투자흐름</div>
        <div class="kpi-value num">${fmtUsdBillions(totalVcB)}</div>
        <div class="kpi-hint">딥테크·임상·SMR·로보틱스·AI보안 합산</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">${esc(REGION_SHORT[region])} 평균 연평균 성장률(CAGR)</div>
        <div class="kpi-value num pos">+${avgCagr.toFixed(1)}%</div>
        <div class="kpi-hint">7대 섹터 단순평균 성장 전망</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">${focus1yLabel}</div>
        <div class="kpi-value num ${pctClass(focus1y)}">${fmtPct(focus1y, 1)}</div>
        <div class="kpi-hint">글로벌 ${fmtPct(avgEtf1y, 1)} · 한국 ${fmtPct(avgKr1y, 1)}</div>
      </div>`;

    // 5. 7 Sector Cards
    const compMap = Object.fromEntries(comp.map((c) => [c.sector_id, c]));
    const portMap = Object.fromEntries(
      ((state.data.portfolios && state.data.portfolios.sectors) || []).map((p) => [p.sector_id, p])
    );
    document.getElementById("sectorCardsGrid").innerHTML = sectors
      .map((s) => {
        const c = compMap[s.id] || {};
        const p = portMap[s.id];
        const p1 = p?.horizons?.["1y"]?.metrics?.return_pct;
        const p3 = p?.horizons?.["3y"]?.metrics?.return_pct;
        const p5 = p?.horizons?.["5y"]?.metrics?.return_pct;
        const rm = s.regional_metrics[region] || s.regional_metrics.global;
        const lqVal = s.structural_lq_kr || 1.0;
        const lqClass = lqVal >= 1.1 ? "lq-chip strong" : "lq-chip";
        return `
          <article class="sector-card">
            <div class="sector-card-head">
              <div class="sector-name-wrap">
                <span class="sector-dot" style="background:${esc(s.color)};"></span>
                <div>
                  <h3 class="sector-name">${esc(s.name_ko)}</h3>
                  <div class="sector-en">${esc(s.name_en)}</div>
                </div>
              </div>
              <span class="${lqClass} num" title="글로벌 대비 한국 산업·R&D 집중도 지수">한국 LQ ${lqVal.toFixed(2)}</span>
            </div>

            <div class="sector-tickers">
              <div class="ticker-box">
                <div class="ticker-head">
                  <span class="ticker-sym">${esc(c.etf_symbol || s.global_etf)}</span>
                  <span>글로벌 ETF</span>
                </div>
                <div class="ticker-price num">${fmtUsdAmount(c.etf_price_usd)}</div>
                <div class="ticker-chg num">
                  <span class="${pctClass(c.etf_1y_pct)}">1Y ${fmtPct(c.etf_1y_pct)}</span>
                  <span class="muted"> · 1D ${fmtPct(c.etf_1d_pct, 1)}</span>
                </div>
              </div>

              <div class="ticker-box">
                <div class="ticker-head">
                  <span class="ticker-sym">${esc(c.kr_name || s.kr_stock)}</span>
                  <span>한국 대표</span>
                </div>
                <div class="ticker-price num">${fmtKrwAmount(c.kr_price_krw)}</div>
                <div class="ticker-chg num">
                  <span class="${pctClass(c.kr_1y_pct)}">1Y ${fmtPct(c.kr_1y_pct)}</span>
                  <span class="muted"> · 1D ${fmtPct(c.kr_1d_pct, 1)}</span>
                </div>
              </div>
            </div>

            ${p ? `
            <div class="sector-port-teaser">
              <span class="sector-port-teaser-label">추천 포트폴리오</span>
              <div class="sector-port-teaser-nums num">
                <span class="${pctClass(p1)}">1Y ${fmtPct(p1, 0)}</span>
                <span class="${pctClass(p3)}">3Y ${fmtPct(p3, 0)}</span>
                <span class="${pctClass(p5)}">5Y ${fmtPct(p5, 0)}</span>
              </div>
            </div>` : ""}

            <div class="sector-region-stats">
              <div>
                <div class="stat-mini-label">${esc(REGION_SHORT[region])} 시장규모</div>
                <div class="stat-mini-val num">${fmtUsdBillions(rm.market_size_usd_b)}</div>
              </div>
              <div>
                <div class="stat-mini-label">연간 VC 투자</div>
                <div class="stat-mini-val num">${fmtUsdBillions(rm.annual_vc_usd_b)}</div>
              </div>
              <div>
                <div class="stat-mini-label">예상 CAGR</div>
                <div class="stat-mini-val num pos">+${rm.cagr_pct}%</div>
              </div>
            </div>

            <p class="sector-highlight">${esc(rm.highlight_ko)}</p>

            <div class="leader-tags">
              ${(rm.leaders || []).map((l) => `<span class="leader-tag">${esc(l)}</span>`).join("")}
            </div>

            <div class="sector-card-foot">
              <button class="card-action-btn primary" type="button" data-jump-portfolio="${esc(s.id)}">포트폴리오 상세</button>
              <button class="card-action-btn" type="button" data-jump-news="${esc(s.id)}">뉴스</button>
              <button class="card-action-btn" type="button" data-jump-sec="${esc(s.id)}">SEC·논문</button>
            </div>
          </article>`;
      })
      .join("");
  }

  // ------------------------------------------------------------------------
  // TAB 2: Recommended Sector Portfolios (1Y / 3Y / 5Y Backtest & Detail)
  // ------------------------------------------------------------------------
  const HORIZON_LABELS = { "1y": "1년", "3y": "3년", "5y": "5년" };
  const HOLDING_PALETTE = ["#0284c7", "#15803d", "#d97706", "#be123c", "#4f46e5", "#0f766e"];

  function renderPortfolioTab() {
    const port = state.data.portfolios;
    if (!port || !port.sectors || !port.sectors.length) return;

    const sectors = port.sectors;
    const bms = port.benchmarks || {};
    const hKey = state.portfolioHorizon;
    const hLbl = HORIZON_LABELS[hKey] || hKey;

    if (port.methodology_ko) {
      document.getElementById("portfolioMethodologyDesc").textContent = port.methodology_ko;
    }
    document.getElementById("portAllLinesTitle").textContent =
      `7대 산업 추천 포트폴리오 ${hLbl} 누적 수익률 추이 (vs QQQ · SPY)`;

    // 1. All 7 Portfolios Cumulative Trajectory Line Chart
    destroyChart("portfolioAllLines");
    const ctxAll = document.getElementById("chartPortfolioAllLines");
    if (ctxAll && window.Chart) {
      const dates = (port.shared_dates && port.shared_dates[hKey]) || sectors[0].horizons[hKey].dates;
      const datasets = sectors.map((p) => ({
        label: p.sector_short,
        data: p.horizons[hKey].portfolio_pct,
        borderColor: p.color,
        backgroundColor: "transparent",
        borderWidth: p.sector_id === state.portfolioSector ? 3.2 : 1.9,
        pointRadius: 0,
        pointHoverRadius: 4,
        tension: 0.2,
        spanGaps: true,
      }));
      if (bms.QQQ?.curves?.[hKey]) {
        datasets.push({
          label: "QQQ (벤치마크)",
          data: bms.QQQ.curves[hKey],
          borderColor: "#0f172a",
          backgroundColor: "transparent",
          borderWidth: 2,
          borderDash: [5, 4],
          pointRadius: 0,
          tension: 0.2,
        });
      }
      if (bms.SPY?.curves?.[hKey]) {
        datasets.push({
          label: "SPY (S&P500)",
          data: bms.SPY.curves[hKey],
          borderColor: "#64748b",
          backgroundColor: "transparent",
          borderWidth: 1.7,
          borderDash: [3, 3],
          pointRadius: 0,
          tension: 0.2,
        });
      }
      state.charts.portfolioAllLines = new Chart(ctxAll, {
        type: "line",
        data: { labels: dates, datasets },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          plugins: {
            legend: { position: "top", labels: { boxWidth: 11, font: { size: 11 } } },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.dataset.label}: ${fmtPct(ctx.parsed.y, 1)}`,
              },
            },
          },
          scales: {
            x: { grid: { display: false }, ticks: { maxTicksLimit: 8, font: { size: 10 } } },
            y: {
              grid: { color: "#e2e8f0" },
              ticks: { callback: (v) => `${v > 0 ? "+" : ""}${v}%`, font: { size: 11 } },
            },
          },
        },
      });
    }

    // 2. 1Y vs 3Y vs 5Y Grouped Bar Chart across all 7 Portfolios + QQQ
    destroyChart("portfolioHorizonsBar");
    const ctxBar = document.getElementById("chartPortfolioHorizonsBar");
    if (ctxBar && window.Chart) {
      const labels = [...sectors.map((p) => p.sector_short), "QQQ"];
      const d1 = [...sectors.map((p) => p.horizons["1y"].metrics.return_pct), bms.QQQ?.returns?.["1y"] ?? null];
      const d3 = [...sectors.map((p) => p.horizons["3y"].metrics.return_pct), bms.QQQ?.returns?.["3y"] ?? null];
      const d5 = [...sectors.map((p) => p.horizons["5y"].metrics.return_pct), bms.QQQ?.returns?.["5y"] ?? null];
      state.charts.portfolioHorizonsBar = new Chart(ctxBar, {
        type: "bar",
        data: {
          labels,
          datasets: [
            { label: "1년", data: d1, backgroundColor: "#94a3b8", borderRadius: 4, maxBarThickness: 18 },
            { label: "3년", data: d3, backgroundColor: "#0284c7", borderRadius: 4, maxBarThickness: 18 },
            { label: "5년", data: d5, backgroundColor: "#0f172a", borderRadius: 4, maxBarThickness: 18 },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: "top", align: "end", labels: { boxWidth: 12, font: { size: 11 } } },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.dataset.label}: ${fmtPct(ctx.parsed.y, 1)}`,
              },
            },
          },
          scales: {
            x: { grid: { display: false }, ticks: { font: { size: 11 } } },
            y: {
              grid: { color: "#e2e8f0" },
              ticks: { callback: (v) => `${v}%`, font: { size: 11 } },
            },
          },
        },
      });
    }

    // 3. Clickable 7-Sector Summary Cards
    document.getElementById("portfolioSummaryGrid").innerHTML = sectors
      .map((p) => {
        const m1 = p.horizons["1y"].metrics.return_pct;
        const m3 = p.horizons["3y"].metrics.return_pct;
        const m5 = p.horizons["5y"].metrics.return_pct;
        const active = p.sector_id === state.portfolioSector;
        const tickersStr = p.holdings.map((h) => `${h.symbol}(${h.weight}%)`).join(" · ");
        return `
          <button class="port-mini-card ${active ? "active" : ""}" type="button" data-portsector="${esc(p.sector_id)}">
            <div class="port-mini-head">
              <span style="display:inline-flex; align-items:center; gap:6px; font-weight:700; font-size:0.9rem;">
                <span class="sector-dot" style="background:${esc(p.color)};"></span>
                ${esc(p.sector_name)}
              </span>
              <span class="badge badge-neutral">${esc(p.risk_profile)}</span>
            </div>
            <div class="port-mini-returns num">
              <div>
                <div class="port-mini-r-lbl">1년</div>
                <div class="port-mini-r-val ${pctClass(m1)}">${fmtPct(m1, 1)}</div>
              </div>
              <div>
                <div class="port-mini-r-lbl">3년</div>
                <div class="port-mini-r-val ${pctClass(m3)}">${fmtPct(m3, 1)}</div>
              </div>
              <div>
                <div class="port-mini-r-lbl">5년</div>
                <div class="port-mini-r-val ${pctClass(m5)}">${fmtPct(m5, 1)}</div>
              </div>
            </div>
            <div class="port-mini-tickers num">${esc(tickersStr)}</div>
          </button>`;
      })
      .join("");

    // 4. Sector Detail Selector Pills
    document.getElementById("portfolioSectorPills").innerHTML = sectors
      .map(
        (p) =>
          `<button class="pill-btn ${p.sector_id === state.portfolioSector ? "active" : ""}" type="button" data-portsector="${esc(p.sector_id)}">${esc(p.sector_short)}</button>`
      )
      .join("");

    renderPortfolioDetail();
  }

  function renderPortfolioDetail() {
    const port = state.data.portfolios;
    if (!port || !port.sectors || !port.sectors.length) return;
    const p = port.sectors.find((s) => s.sector_id === state.portfolioSector) || port.sectors[0];
    const bms = port.benchmarks || {};
    const hKey = state.portfolioDetailHorizon;
    const hLbl = HORIZON_LABELS[hKey] || hKey;
    const hData = p.horizons[hKey];
    const m1 = p.horizons["1y"].metrics;
    const m3 = p.horizons["3y"].metrics;
    const m5 = p.horizons["5y"].metrics;
    const mCur = hData.metrics;

    // Header & Strategy
    document.getElementById("portDetailTitle").innerHTML = `
      <span class="sector-dot" style="background:${esc(p.color)}; width:12px; height:12px;"></span>
      <span>${esc(p.title_ko)}</span>
      <span class="badge badge-blue">${esc(p.risk_profile)}</span>
    `;
    document.getElementById("portDetailStrategy").textContent = `${p.strategy_ko} · ${p.rebalance_ko}`;

    // 5-KPI Performance Strip
    const fmtAlpha = (a) => (a === null || a === undefined ? "" : `vs QQQ ${a > 0 ? "+" : ""}${a.toFixed(1)}%p`);
    document.getElementById("portDetailKpis").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">1년 누적 수익률</div>
        <div class="kpi-value num ${pctClass(m1.return_pct)}">${fmtPct(m1.return_pct, 1)}</div>
        <div class="kpi-hint num">${fmtAlpha(m1.alpha_vs_qqq_pp)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">3년 누적 수익률</div>
        <div class="kpi-value num ${pctClass(m3.return_pct)}">${fmtPct(m3.return_pct, 1)}</div>
        <div class="kpi-hint num">${fmtAlpha(m3.alpha_vs_qqq_pp)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">5년 누적 수익률</div>
        <div class="kpi-value num ${pctClass(m5.return_pct)}">${fmtPct(m5.return_pct, 1)}</div>
        <div class="kpi-hint num">${fmtAlpha(m5.alpha_vs_qqq_pp)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">${hLbl} 연환산 수익률 (CAGR)</div>
        <div class="kpi-value num ${pctClass(mCur.cagr_pct)}">${fmtPct(mCur.cagr_pct, 1)}</div>
        <div class="kpi-hint">연복리 기준 (${hLbl})</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">${hLbl} 최대낙폭(MDD) · 변동성</div>
        <div class="kpi-value num neg">${fmtPct(mCur.mdd_pct, 1)}</div>
        <div class="kpi-hint num">연 변동성 ${mCur.vol_annual_pct ?? "—"}%</div>
      </div>`;

    // Overlay Toggle Chips (Benchmarks + Constituents)
    const overlayOptions = [
      { key: "QQQ", label: "QQQ", color: "#0f172a", isBm: true },
      { key: "SPY", label: "SPY", color: "#64748b", isBm: true },
      { key: "^KS11", label: "KOSPI", color: "#475569", isBm: true },
      ...p.holdings.map((h, i) => ({
        key: h.symbol,
        label: `${h.symbol} (${h.weight}%)`,
        color: HOLDING_PALETTE[i % HOLDING_PALETTE.length],
        isBm: false,
      })),
    ];

    document.getElementById("portHoldingOverlayChips").innerHTML = overlayOptions
      .map((o) => {
        const on = state.portfolioOverlays.has(o.key);
        return `
          <button class="series-chip ${on ? "active" : ""}" type="button" data-portoverlay="${esc(o.key)}">
            <span class="chip-dot" style="background:${o.color};"></span>
            <span>${esc(o.label)}</span>
          </button>`;
      })
      .join("");

    document.getElementById("portDetailChartTitle").textContent =
      `${p.sector_short} 추천 포트폴리오 ${hLbl} 수익률 추이 (%)`;

    // Detail Line Chart
    destroyChart("portfolioDetailLine");
    const ctxDet = document.getElementById("chartPortfolioDetailLine");
    if (ctxDet && window.Chart) {
      const datasets = [
        {
          label: `${p.sector_short} 추천 포트폴리오`,
          data: hData.portfolio_pct,
          borderColor: p.color,
          backgroundColor: `${p.color}18`,
          fill: true,
          borderWidth: 3,
          pointRadius: 0,
          pointHoverRadius: 5,
          tension: 0.2,
        },
      ];
      for (const o of overlayOptions) {
        if (!state.portfolioOverlays.has(o.key)) continue;
        const series = o.isBm ? bms[o.key]?.curves?.[hKey] : hData.holdings_pct?.[o.key];
        if (!series) continue;
        datasets.push({
          label: o.label,
          data: series,
          borderColor: o.color,
          backgroundColor: "transparent",
          borderWidth: o.isBm ? 2 : 1.7,
          borderDash: o.isBm ? [5, 4] : [],
          pointRadius: 0,
          pointHoverRadius: 4,
          tension: 0.2,
          spanGaps: true,
        });
      }

      state.charts.portfolioDetailLine = new Chart(ctxDet, {
        type: "line",
        data: { labels: hData.dates, datasets },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          plugins: {
            legend: { position: "top", labels: { boxWidth: 11, font: { size: 11 } } },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.dataset.label}: ${fmtPct(ctx.parsed.y, 1)}`,
              },
            },
          },
          scales: {
            x: { grid: { display: false }, ticks: { maxTicksLimit: 8, font: { size: 10 } } },
            y: {
              grid: { color: "#e2e8f0" },
              ticks: { callback: (v) => `${v > 0 ? "+" : ""}${v}%`, font: { size: 11 } },
            },
          },
        },
      });
    }

    // Asset Allocation Doughnut Chart
    const etfW = p.holdings.filter((h) => h.type.includes("ETF")).reduce((a, b) => a + b.weight, 0);
    const krW = p.holdings.filter((h) => h.region === "kr").reduce((a, b) => a + b.weight, 0);
    const usW = 100 - etfW - krW;
    document.getElementById("portAllocSummary").textContent = `ETF ${etfW}% · 글로벌주 ${usW}% · 한국주 ${krW}%`;

    destroyChart("portfolioAlloc");
    const ctxAlloc = document.getElementById("chartPortfolioAlloc");
    if (ctxAlloc && window.Chart) {
      state.charts.portfolioAlloc = new Chart(ctxAlloc, {
        type: "doughnut",
        data: {
          labels: p.holdings.map((h) => `${h.symbol} ${h.name_ko} (${h.weight}%)`),
          datasets: [
            {
              data: p.holdings.map((h) => h.weight),
              backgroundColor: p.holdings.map((_, i) => HOLDING_PALETTE[i % HOLDING_PALETTE.length]),
              borderColor: "#ffffff",
              borderWidth: 2,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "58%",
          plugins: {
            legend: { position: "bottom", labels: { boxWidth: 11, font: { size: 11 }, padding: 10 } },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.label}`,
              },
            },
          },
        },
      });
    }

    // Holdings Breakdown Table
    document.getElementById("portHoldingsCurrencyHint").textContent =
      `표시 통화: ${state.currency} (1 USD = ₩${getFxRate().toLocaleString("ko-KR", { maximumFractionDigits: 1 })})`;

    document.getElementById("portHoldingsTableBody").innerHTML = p.holdings
      .map((h, i) => {
        const priceStr = h.currency === "KRW" ? fmtKrwAmount(h.price) : fmtUsdAmount(h.price);
        const r1 = h.returns?.["1y"];
        const r3 = h.returns?.["3y"];
        const r5 = h.returns?.["5y"];
        const typeBadge = h.type.includes("ETF")
          ? "badge-blue"
          : h.region === "kr"
            ? "badge-pos"
            : "badge-neutral";
        const barColor = HOLDING_PALETTE[i % HOLDING_PALETTE.length];
        return `
          <tr>
            <td class="num"><strong>${esc(h.symbol)}</strong></td>
            <td><strong>${esc(h.name_ko)}</strong></td>
            <td><span class="badge ${typeBadge}">${esc(h.type)}</span></td>
            <td class="right num">
              <div class="weight-cell">
                <div class="weight-bar-track"><div class="weight-bar-fill" style="width:${h.weight}%; background:${barColor};"></div></div>
                <strong>${h.weight}%</strong>
              </div>
            </td>
            <td class="right num">${priceStr}</td>
            <td class="right num ${pctClass(r1)}"><strong>${fmtPct(r1, 1)}</strong></td>
            <td class="right num ${pctClass(r3)}"><strong>${fmtPct(r3, 1)}</strong></td>
            <td class="right num ${pctClass(r5)}"><strong>${fmtPct(r5, 1)}</strong></td>
            <td class="muted">${esc(h.rationale)}</td>
          </tr>`;
      })
      .join("");
  }

  // ------------------------------------------------------------------------
  // TAB 2: Global vs Korea Comparison
  // ------------------------------------------------------------------------
  function renderCompareTab() {
    const comp = state.data.markets.sector_comparison || [];
    const sectors = state.data.sectors || [];
    const periodMap = {
      "1y": { etf: "etf_1y_pct", kr: "kr_1y_pct", label: "1년 수익률 (%)" },
      "3m": { etf: "etf_3m_pct", kr: "kr_3m_pct", label: "3개월 수익률 (%)" },
      "1m": { etf: "etf_1m_pct", kr: "kr_1m_pct", label: "1개월 수익률 (%)" },
      "1d": { etf: "etf_1d_pct", kr: "kr_1d_pct", label: "일간 등락률 (%)" },
    };
    const pCfg = periodMap[state.comparePeriod];
    document.getElementById("barCompareTitle").textContent =
      `7대 섹터 글로벌 ETF vs 한국 대표주 ${pCfg.label}`;

    // 1. Grouped Bar Chart (Global ETF vs Korea Stock)
    destroyChart("globalVsKrBar");
    const ctxBar = document.getElementById("chartGlobalVsKrBar");
    if (ctxBar && window.Chart) {
      state.charts.globalVsKrBar = new Chart(ctxBar, {
        type: "bar",
        data: {
          labels: comp.map((c) => `${c.sector_short}\n(${c.etf_symbol} / ${c.kr_name})`),
          datasets: [
            {
              label: "글로벌 ETF",
              data: comp.map((c) => c[pCfg.etf]),
              backgroundColor: "#0f172a",
              borderRadius: 5,
              maxBarThickness: 28,
            },
            {
              label: "한국 대표주",
              data: comp.map((c) => c[pCfg.kr]),
              backgroundColor: "#0284c7",
              borderRadius: 5,
              maxBarThickness: 28,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: "top", align: "end", labels: { boxWidth: 12, font: { size: 12 } } },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.dataset.label}: ${fmtPct(ctx.parsed.y, 2)}`,
              },
            },
          },
          scales: {
            x: { grid: { display: false }, ticks: { font: { size: 11 } } },
            y: {
              grid: { color: "#e2e8f0" },
              ticks: { callback: (v) => `${v}%`, font: { size: 11 } },
            },
          },
        },
      });
    }

    // 2. Sector LQ Horizontal Bar Chart (with LQ = 1.0 dashed benchmark)
    destroyChart("sectorLq");
    const ctxLq = document.getElementById("chartSectorLq");
    if (ctxLq && window.Chart) {
      const sortedSectors = [...sectors].sort((a, b) => (b.structural_lq_kr || 0) - (a.structural_lq_kr || 0));
      state.charts.sectorLq = new Chart(ctxLq, {
        type: "bar",
        data: {
          labels: sortedSectors.map((s) => s.name_ko),
          datasets: [
            {
              label: "한국 집중도 지수 (LQ)",
              data: sortedSectors.map((s) => s.structural_lq_kr),
              backgroundColor: sortedSectors.map((s) => (s.structural_lq_kr >= 1.0 ? s.color : "#94a3b8")),
              borderRadius: 5,
              barThickness: 22,
            },
          ],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => `한국 LQ: ${Number(ctx.parsed.x).toFixed(2)} (글로벌 평균 = 1.00)`,
              },
            },
          },
          scales: {
            x: {
              min: 0,
              suggestedMax: 2.2,
              grid: { color: (ctx) => (Math.abs(ctx.tick.value - 1.0) < 0.01 ? "#0f172a" : "#e2e8f0") },
              ticks: { font: { size: 11 } },
            },
            y: { grid: { display: false }, ticks: { font: { size: 12, weight: "600" } } },
          },
        },
      });
    }

    // 3. 52-Week Weekly Return Comparison Line Chart
    renderWeeklyLinesChart();

    // 4. Detailed Comparison Table
    document.getElementById("compareTableCurrencyHint").textContent =
      `표시 통화: ${state.currency} (1 USD = ₩${getFxRate().toLocaleString("ko-KR", { maximumFractionDigits: 1 })})`;
    const secMap = Object.fromEntries(sectors.map((s) => [s.id, s]));

    document.getElementById("compareTableBody").innerHTML = comp
      .map((c) => {
        const lq = secMap[c.sector_id]?.structural_lq_kr || 1.0;
        const spread = c.spread_kr_vs_global_1y_pp;
        return `
          <tr>
            <td>
              <span class="sector-dot" style="background:${esc(c.color)}; display:inline-block; margin-right:6px;"></span>
              <strong>${esc(c.sector_name)}</strong>
            </td>
            <td class="num"><strong>${esc(c.etf_symbol)}</strong> <span class="muted">${esc(c.etf_name)}</span></td>
            <td class="right num">${fmtUsdAmount(c.etf_price_usd)}</td>
            <td class="right num ${pctClass(c.etf_1y_pct)}"><strong>${fmtPct(c.etf_1y_pct, 1)}</strong></td>
            <td><strong>${esc(c.kr_name)}</strong> <span class="muted num">${esc(c.kr_symbol)}</span></td>
            <td class="right num">${fmtKrwAmount(c.kr_price_krw)}</td>
            <td class="right num ${pctClass(c.kr_1y_pct)}"><strong>${fmtPct(c.kr_1y_pct, 1)}</strong></td>
            <td class="right num ${pctClass(spread)}">${spread !== null ? `${spread > 0 ? "+" : ""}${spread.toFixed(1)}%p` : "—"}</td>
            <td class="right num"><span class="badge ${lq >= 1.0 ? "badge-pos" : "badge-neutral"}">${lq.toFixed(2)}</span></td>
            <td class="right"><button class="pill-btn" type="button" data-jump-portfolio="${esc(c.sector_id)}">포트폴리오 →</button></td>
          </tr>`;
      })
      .join("");
  }

  function renderWeeklyLinesChart() {
    const aligned = state.data.markets.aligned_weekly || { weeks: [], returns_pct: {} };
    const comp = state.data.markets.sector_comparison || [];
    const palette = {
      MOO: "#15803d",
      XBI: "#0284c7",
      QTUM: "#0f766e",
      URA: "#d97706",
      UFO: "#1d4ed8",
      BOTZ: "#c2410c",
      CIBR: "#be123c",
      "097950.KS": "#16a34a",
      "207940.KS": "#0ea5e9",
      "017670.KS": "#14b8a6",
      "034020.KS": "#f59e0b",
      "012450.KS": "#3b82f6",
      "277810.KQ": "#ea580c",
      "053800.KQ": "#e11d48",
      QQQ: "#0f172a",
      NVDA: "#65a30d",
      "^KS11": "#64748b",
    };

    const allOptions = [
      ...comp.map((c) => ({ sym: c.etf_symbol, label: `${c.etf_symbol} (${c.sector_short})` })),
      ...comp.map((c) => ({ sym: c.kr_symbol, label: `${c.kr_name}` })),
      { sym: "QQQ", label: "QQQ" },
      { sym: "NVDA", label: "NVDA" },
      { sym: "^KS11", label: "KOSPI" },
    ];

    document.getElementById("lineSeriesChips").innerHTML = allOptions
      .map((opt) => {
        const on = state.activeLineSymbols.has(opt.sym);
        return `
          <button class="series-chip ${on ? "active" : ""}" type="button" data-linesym="${esc(opt.sym)}">
            <span class="chip-dot" style="background:${palette[opt.sym] || "#334155"};"></span>
            <span>${esc(opt.label)}</span>
          </button>`;
      })
      .join("");

    const datasets = allOptions
      .filter((o) => state.activeLineSymbols.has(o.sym) && aligned.returns_pct[o.sym])
      .map((o) => {
        const isBenchmark = o.sym === "QQQ" || o.sym === "NVDA" || o.sym === "^KS11";
        return {
          label: o.label,
          data: aligned.returns_pct[o.sym],
          borderColor: palette[o.sym] || "#334155",
          backgroundColor: "transparent",
          borderWidth: isBenchmark ? 2.4 : 2,
          borderDash: isBenchmark ? [5, 4] : [],
          pointRadius: 0,
          pointHoverRadius: 4,
          tension: 0.22,
          spanGaps: true,
        };
      });

    destroyChart("weeklyLines");
    const ctxLine = document.getElementById("chartWeeklyLines");
    if (ctxLine && window.Chart) {
      state.charts.weeklyLines = new Chart(ctxLine, {
        type: "line",
        data: {
          labels: aligned.weeks,
          datasets,
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          plugins: {
            legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.dataset.label}: ${fmtPct(ctx.parsed.y, 1)}`,
              },
            },
          },
          scales: {
            x: { grid: { display: false }, ticks: { maxTicksLimit: 10, font: { size: 11 } } },
            y: {
              grid: { color: "#e2e8f0" },
              ticks: { callback: (v) => `${v > 0 ? "+" : ""}${v}%`, font: { size: 11 } },
            },
          },
        },
      });
    }
  }

  // ------------------------------------------------------------------------
  // TAB 3: ClinicalTrials.gov v2 + NIH RePORTER v2
  // ------------------------------------------------------------------------
  function renderResearchTab() {
    const ct = state.data.clinical_trials || {};
    const nih = state.data.nih || {};
    const modalities = ct.modalities || [];
    const topMod = modalities[0];

    // ClinicalTrials KPIs
    document.getElementById("clinicalKpiRow").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">글로벌 활성 임상시험 (Active)</div>
        <div class="kpi-value num">${Number(ct.global_active_total || 0).toLocaleString("ko-KR")}건</div>
        <div class="kpi-hint">ClinicalTrials.gov v2 실시간</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">한국 참여 활성 임상시험</div>
        <div class="kpi-value num">${Number(ct.kr_active_total || 0).toLocaleString("ko-KR")}건</div>
        <div class="kpi-hint">글로벌 대비 기준 점유율 ${ct.kr_baseline_share_pct || 0}%</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">한국 최고 집중도(LQ) 모달리티</div>
        <div class="kpi-value num pos">${topMod ? `LQ ${topMod.lq.toFixed(2)}` : "—"}</div>
        <div class="kpi-hint">${topMod ? `${esc(topMod.name_ko)} (한국 ${topMod.kr_count}건)` : ""}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">NIH 연방 Post-AI R&amp;D 과제</div>
        <div class="kpi-value num">${Number(nih.total_projects || 0).toLocaleString("ko-KR")}건</div>
        <div class="kpi-hint">상위 과제 합계 ${fmtUsdAmount(nih.total_top_awards_usd || 0, true)}</div>
      </div>`;

    // ClinicalTrials Modality LQ Bar Chart
    destroyChart("clinicalLq");
    const ctxCt = document.getElementById("chartClinicalLq");
    if (ctxCt && window.Chart) {
      state.charts.clinicalLq = new Chart(ctxCt, {
        type: "bar",
        data: {
          labels: modalities.map((m) => m.name_ko),
          datasets: [
            {
              label: "한국 집중도 지수 (LQ)",
              data: modalities.map((m) => m.lq),
              backgroundColor: modalities.map((m) => (m.lq >= 1.0 ? "#0284c7" : "#94a3b8")),
              borderRadius: 5,
              barThickness: 22,
            },
          ],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => {
                  const m = modalities[ctx.dataIndex];
                  return `LQ ${m.lq.toFixed(2)} (한국 ${m.kr_count}건 / 글로벌 ${m.global_count}건, 점유율 ${m.kr_share_pct}%)`;
                },
              },
            },
          },
          scales: {
            x: {
              min: 0,
              grid: { color: (ctx) => (Math.abs(ctx.tick.value - 1.0) < 0.01 ? "#0f172a" : "#e2e8f0") },
            },
            y: { grid: { display: false }, ticks: { font: { size: 11, weight: "600" } } },
          },
        },
      });
    }

    // ClinicalTrials Modality Table
    document.getElementById("clinicalModalityTableBody").innerHTML = modalities
      .map(
        (m) => `
        <tr>
          <td><strong>${esc(m.name_ko)}</strong></td>
          <td class="right num">${Number(m.global_count).toLocaleString("ko-KR")}</td>
          <td class="right num"><strong>${Number(m.kr_count).toLocaleString("ko-KR")}</strong></td>
          <td class="right num">${m.kr_share_pct}%</td>
          <td class="right num">
            <span class="badge ${m.lq >= 1.5 ? "badge-pos" : m.lq >= 1.0 ? "badge-blue" : "badge-neutral"}">${m.lq.toFixed(2)}</span>
          </td>
        </tr>`
      )
      .join("");

    // Recent Studies Table
    renderClinicalRecentTable();

    // NIH RePORTER Chart & Tables
    const cats = nih.categories || [];
    const fyLabel = (nih.fiscal_years || []).join("-");
    document.getElementById("nihDescText").textContent =
      `FY${fyLabel} 미국 국립보건원(NIH) 연방 연구비 실시간 집계 (${state.currency} 기준 자동 환산)`;
    document.getElementById("nihChartUnit").textContent = `${state.currency} 기준`;

    destroyChart("nihFunding");
    const ctxNih = document.getElementById("chartNihFunding");
    if (ctxNih && window.Chart) {
      const fx = state.currency === "KRW" ? getFxRate() : 1;
      const divisor = state.currency === "KRW" ? 1e8 : 1e6; // 억원 vs $M
      const unitLbl = state.currency === "KRW" ? "억원" : "$M";
      state.charts.nihFunding = new Chart(ctxNih, {
        type: "bar",
        data: {
          labels: cats.map((c) => c.name_ko),
          datasets: [
            {
              label: `상위 25과제 합계 (${unitLbl})`,
              data: cats.map((c) => Number(((c.top25_funding_usd * fx) / divisor).toFixed(1))),
              backgroundColor: cats.map((c) => getSectorMeta(c.sector_id).color),
              borderRadius: 6,
              maxBarThickness: 44,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.parsed.y.toLocaleString("ko-KR")} ${unitLbl}`,
              },
            },
          },
          scales: {
            x: { grid: { display: false }, ticks: { font: { size: 11 } } },
            y: {
              grid: { color: "#e2e8f0" },
              ticks: { callback: (v) => `${v.toLocaleString()}${unitLbl}`, font: { size: 11 } },
            },
          },
        },
      });
    }

    document.getElementById("nihSummaryBody").innerHTML = cats
      .map(
        (c) => `
        <tr>
          <td>
            <span class="sector-dot" style="background:${esc(getSectorMeta(c.sector_id).color)}; display:inline-block; margin-right:6px;"></span>
            <strong>${esc(c.name_ko)}</strong>
          </td>
          <td class="right num">${Number(c.total_projects).toLocaleString("ko-KR")}건</td>
          <td class="right num"><strong>${fmtUsdAmount(c.top25_funding_usd, true)}</strong></td>
          <td class="right num">${fmtUsdAmount(c.avg_top_award_usd, true)}</td>
        </tr>`
      )
      .join("");

    // NIH Category Filter Pills & Projects Table
    document.getElementById("nihCatFilter").innerHTML = [
      { id: "all", name_ko: "전체" },
      ...cats,
    ]
      .map(
        (c) =>
          `<button class="pill-btn ${state.nihCategory === c.id ? "active" : ""}" type="button" data-nihcat="${esc(c.id)}">${esc(c.name_ko)}</button>`
      )
      .join("");

    renderNihProjectsTable();
  }

  function renderClinicalRecentTable() {
    const studies = (state.data.clinical_trials?.recent_studies || []).filter((st) => {
      if (state.ctFilter === "kr") return st.is_korea;
      if (state.ctFilter === "global") return !st.is_korea;
      return true;
    });
    document.getElementById("clinicalRecentBody").innerHTML = studies
      .map(
        (st) => `
        <tr>
          <td class="num"><a class="ext-link" href="${esc(st.url)}" target="_blank" rel="noopener noreferrer">${esc(st.nct_id)}</a></td>
          <td><span class="badge ${st.is_korea ? "badge-blue" : "badge-neutral"}">${st.is_korea ? "한국 포함" : "글로벌"}</span></td>
          <td><a class="ext-link" href="${esc(st.url)}" target="_blank" rel="noopener noreferrer">${esc(st.title)}</a></td>
          <td>${esc(st.sponsor)}</td>
          <td class="num">${esc(st.phase)}</td>
          <td class="num muted">${esc(st.updated)}</td>
        </tr>`
      )
      .join("") || `<tr><td colspan="6" class="muted">해당 조건의 임상시험이 없습니다.</td></tr>`;
  }

  function renderNihProjectsTable() {
    const cats = state.data.nih?.categories || [];
    const rows = [];
    for (const c of cats) {
      if (state.nihCategory !== "all" && c.id !== state.nihCategory) continue;
      for (const p of c.projects || []) {
        rows.push({ ...p, cat_name: c.name_ko, sector_id: c.sector_id });
      }
    }
    rows.sort((a, b) => (b.award_amount_usd || 0) - (a.award_amount_usd || 0));

    document.getElementById("nihProjectsBody").innerHTML = rows
      .slice(0, 16)
      .map(
        (p) => `
        <tr>
          <td><span class="badge badge-neutral">${esc(p.cat_name)}</span></td>
          <td><a class="ext-link" href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${esc(p.title)}</a></td>
          <td>${esc(p.organization)} ${p.state ? `<span class="muted">(${esc(p.state)})</span>` : ""}</td>
          <td>${esc(p.pi || "—")}</td>
          <td class="right num"><strong>${fmtUsdAmount(p.award_amount_usd, true)}</strong></td>
          <td class="right num muted">${esc(p.fiscal_year || "")}</td>
        </tr>`
      )
      .join("");
  }

  // ------------------------------------------------------------------------
  // TAB 4: SEC EDGAR 12 Companies + arXiv Momentum
  // ------------------------------------------------------------------------
  function renderFilingsTab() {
    const sec = state.data.sec_edgar || { companies: [], recent_filings: [] };
    const sectors = state.data.sectors || [];

    // 12 Company Matrix
    document.getElementById("secCompanyGrid").innerHTML = (sec.companies || [])
      .map((c) => {
        const sm = getSectorMeta(c.sector_id);
        return `
          <a class="sec-comp-card" href="${esc(c.edgar_url)}" target="_blank" rel="noopener noreferrer">
            <div style="display:flex; align-items:center; justify-content:space-between; gap:6px; margin-bottom:4px;">
              <span class="num" style="font-weight:800; font-size:0.95rem;">${esc(c.ticker)}</span>
              <span class="badge badge-blue">${esc(c.latest_form || "EDGAR")}</span>
            </div>
            <div style="font-size:0.82rem; font-weight:700; margin-bottom:2px;">${esc(c.name_ko)}</div>
            <div style="font-size:0.72rem; color:var(--ink-muted); display:flex; justify-content:space-between;">
              <span><span class="sector-dot" style="background:${esc(sm.color)}; display:inline-block; width:7px; height:7px; margin-right:4px;"></span>${esc(sm.short_ko)}</span>
              <span class="num">${esc(c.latest_filing_date || "—")}</span>
            </div>
          </a>`;
      })
      .join("");

    // SEC Sector Filter Pills
    document.getElementById("secSectorFilter").innerHTML = [
      { id: "all", short_ko: "전체" },
      ...sectors,
    ]
      .map(
        (s) =>
          `<button class="pill-btn ${state.secSector === s.id ? "active" : ""}" type="button" data-secsector="${esc(s.id)}">${esc(s.short_ko)}</button>`
      )
      .join("");

    renderSecFilingsTable();

    // arXiv Momentum Chart
    const arxivSectors = state.data.arxiv?.sectors || {};
    const orderedArxiv = sectors.map((s) => ({
      meta: s,
      data: arxivSectors[s.id] || { total_results: 0, recent_30d_in_top12: 0, papers: [] },
    }));

    destroyChart("arxivMomentum");
    const ctxAx = document.getElementById("chartArxivMomentum");
    if (ctxAx && window.Chart) {
      state.charts.arxivMomentum = new Chart(ctxAx, {
        type: "bar",
        data: {
          labels: orderedArxiv.map((x) => x.meta.short_ko),
          datasets: [
            {
              label: "누적 arXiv 논문 수",
              data: orderedArxiv.map((x) => x.data.total_results),
              backgroundColor: orderedArxiv.map((x) => x.meta.color),
              borderRadius: 6,
              maxBarThickness: 38,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => {
                  const item = orderedArxiv[ctx.dataIndex].data;
                  return `누적 ${Number(item.total_results).toLocaleString("ko-KR")}편 (최근 30일 밀도 ${item.freshness_pct || 0}%)`;
                },
              },
            },
          },
          scales: {
            x: { grid: { display: false } },
            y: {
              type: "logarithmic",
              grid: { color: "#e2e8f0" },
              ticks: {
                callback: (v) => ([100, 1000, 10000, 100000].includes(v) ? v.toLocaleString() : ""),
              },
            },
          },
        },
      });
    }

    // arXiv Sector Tabs & Papers
    document.getElementById("arxivSectorTabs").innerHTML = sectors
      .map(
        (s) =>
          `<button class="pill-btn ${state.arxivSector === s.id ? "active" : ""}" type="button" data-arxivsec="${esc(s.id)}">${esc(s.short_ko)}</button>`
      )
      .join("");

    renderArxivPapers();
  }

  function renderSecFilingsTable() {
    const filings = (state.data.sec_edgar?.recent_filings || []).filter((f) => {
      if (state.secForm !== "ALL" && f.form !== state.secForm) return false;
      if (state.secSector !== "all" && f.sector_id !== state.secSector) return false;
      return true;
    });

    document.getElementById("secFilingsBody").innerHTML =
      filings
        .map((f) => {
          const sm = getSectorMeta(f.sector_id);
          const formBadge = f.form === "10-K" ? "badge-pos" : f.form === "10-Q" ? "badge-blue" : "badge-neutral";
          return `
            <tr>
              <td class="num">${esc(f.filing_date)}</td>
              <td><strong class="num">${esc(f.ticker)}</strong> ${esc(f.company_ko)}</td>
              <td><span class="sector-dot" style="background:${esc(sm.color)}; display:inline-block; width:7px; height:7px; margin-right:5px;"></span>${esc(sm.short_ko)}</td>
              <td><span class="badge ${formBadge} num">${esc(f.form)}</span></td>
              <td class="num muted">${esc(f.report_date || "—")}</td>
              <td><a class="ext-link" href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">EDGAR 원문 ↗</a></td>
            </tr>`;
        })
        .join("") || `<tr><td colspan="6" class="muted">해당 조건의 SEC 공시가 없습니다.</td></tr>`;
  }

  function renderArxivPapers() {
    const entry = state.data.arxiv?.sectors?.[state.arxivSector];
    const papers = entry?.papers || [];
    document.getElementById("arxivPaperList").innerHTML =
      papers
        .map(
          (p) => `
          <article class="paper-item">
            <a class="paper-title ext-link" href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${esc(p.title)}</a>
            <div class="paper-meta num">${esc(p.published)} · ${esc((p.authors || []).join(", "))}</div>
            <p class="paper-summary">${esc(p.summary)}</p>
          </article>`
        )
        .join("") || `<div class="muted">수집된 논문이 없습니다.</div>`;
  }

  // ------------------------------------------------------------------------
  // TAB 5: News & Resource Hub
  // ------------------------------------------------------------------------
  function populateHubSourceDropdown() {
    const items = state.data.news?.items || [];
    const globalSources = [
      "AgFunderNews",
      "BioPharma Dive",
      "Labiotech.eu",
      "The Quantum Insider",
      "World Nuclear News",
      "SpaceNews",
      "The Robot Report",
      "The Hacker News",
      "Dark Reading",
      "한국 뉴스(Google News)",
    ];
    const sel = document.getElementById("newsSourceFilter");
    sel.innerHTML =
      `<option value="all">모든 출처 (${items.length}건)</option>` +
      globalSources
        .map((src) => {
          const cnt = items.filter((i) => i.feed_group === src).length;
          return `<option value="${esc(src)}">${esc(src)} (${cnt}건)</option>`;
        })
        .join("");
  }

  function renderHubTab() {
    const sectors = state.data.sectors || [];

    // Sector filter pills
    document.getElementById("hubSectorFilter").innerHTML = [
      { id: "all", short_ko: "전체 섹터" },
      ...sectors,
    ]
      .map(
        (s) =>
          `<button class="pill-btn ${state.hubSector === s.id ? "active" : ""}" type="button" data-hubsec="${esc(s.id)}">${esc(s.short_ko)}</button>`
      )
      .join("");

    // Filter news items
    const q = state.hubQuery.trim().toLowerCase();
    const region = state.region;
    const filtered = (state.data.news?.items || []).filter((it) => {
      if (state.hubSector !== "all" && it.sector_id !== state.hubSector) return false;
      if (state.hubLang === "global" && it.is_korean) return false;
      if (state.hubLang === "kr" && !it.is_korean) return false;
      if (state.hubSource !== "all" && it.feed_group !== state.hubSource) return false;
      if (region !== "global") {
        if (region === "asia") {
          if (it.region !== "asia" && it.region !== "kr") return false;
        } else if (it.region !== region) {
          return false;
        }
      }
      if (q) {
        const hay = `${it.title} ${it.summary} ${it.source}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    document.getElementById("hubResultCount").textContent = `표시 뉴스 ${filtered.length}건`;
    document.getElementById("hubRegionSyncHint").textContent =
      region === "global" ? "전체 지역 표시 중" : `지역 필터 적용: ${REGION_SHORT[region]}`;

    document.getElementById("newsHubGrid").innerHTML =
      filtered
        .slice(0, 48)
        .map((it) => {
          const sm = getSectorMeta(it.sector_id);
          return `
            <a class="news-card" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">
              <div>
                <div class="news-mini-meta">
                  <span class="sector-dot" style="background:${esc(sm.color)}; width:8px; height:8px;"></span>
                  <strong>${esc(sm.short_ko)}</strong>
                  <span class="badge ${it.is_korean ? "badge-blue" : "badge-neutral"}">${it.is_korean ? "한국" : REGION_SHORT[it.region] || "글로벌"}</span>
                  <span>${esc(it.source)}</span>
                </div>
                <h4 class="news-card-title">${esc(it.title)}</h4>
                ${it.summary ? `<p class="news-card-summary">${esc(it.summary)}</p>` : ""}
              </div>
              <div class="news-card-foot">
                <span class="num">${esc(it.published_kst)} KST</span>
                <span class="ext-link">원문 보기 ↗</span>
              </div>
            </a>`;
        })
        .join("") || `<div class="muted" style="padding:20px;">조건에 맞는 뉴스가 없습니다. 상단 지역 필터를 ‘글로벌’로 전환하거나 검색어를 조정해 보세요.</div>`;

    // 6-Sector Core Reports & Primary Resource Directory
    document.getElementById("resourceDirectoryGrid").innerHTML = sectors
      .map(
        (s) => `
        <div class="resource-sector-card">
          <div class="sector-name-wrap">
            <span class="sector-dot" style="background:${esc(s.color)};"></span>
            <div>
              <h3 class="sector-name">${esc(s.name_ko)}</h3>
              <div class="sector-en">${esc(s.name_en)} 핵심 리포트 · 공식 자료</div>
            </div>
          </div>
          <ul class="resource-list">
            ${(s.reports || [])
              .map(
                (r) => `
                <li>
                  <a class="resource-link" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">
                    <div class="resource-link-top">
                      <span>${esc(r.org)}</span>
                      <span class="badge ${r.region === "kr" ? "badge-blue" : "badge-neutral"}">${esc(r.tag)}</span>
                    </div>
                    <div class="resource-link-title">${esc(r.title)} ↗</div>
                  </a>
                </li>`
              )
              .join("")}
          </ul>
        </div>`
      )
      .join("");
  }

  // ------------------------------------------------------------------------
  // Event Binding & Delegation
  // ------------------------------------------------------------------------
  function bindGlobalEvents() {
    // Tab navigation (desktop + mobile bottom nav)
    document.querySelectorAll(".nav-btn, .m-nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    document.getElementById("brandHomeLink").addEventListener("click", (e) => {
      e.preventDefault();
      switchTab("overview");
    });

    document.getElementById("btnJumpToHub").addEventListener("click", () => switchTab("hub"));

    // Currency USD / KRW toggle
    document.querySelectorAll("[data-currency]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.currency = btn.dataset.currency;
        document.querySelectorAll("[data-currency]").forEach((b) =>
          b.classList.toggle("active", b.dataset.currency === state.currency)
        );
        renderAll();
      });
    });

    // 5-Region filter
    document.getElementById("regionFilterGroup").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-region]");
      if (!btn) return;
      state.region = btn.dataset.region;
      document.querySelectorAll("[data-region]").forEach((b) =>
        b.classList.toggle("active", b.dataset.region === state.region)
      );
      renderAll();
    });

    // API Status Drawer toggle
    const apiBtn = document.getElementById("btnApiDrawer");
    const apiDrawer = document.getElementById("apiDrawer");
    apiBtn.addEventListener("click", () => {
      const open = apiDrawer.classList.toggle("open");
      apiBtn.setAttribute("aria-expanded", String(open));
    });

    // Return Period Toggle (Tab 2)
    document.getElementById("returnPeriodToggle").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-period]");
      if (!btn) return;
      state.comparePeriod = btn.dataset.period;
      document.querySelectorAll("#returnPeriodToggle .seg-btn").forEach((b) =>
        b.classList.toggle("active", b.dataset.period === state.comparePeriod)
      );
      renderCompareTab();
    });

    // Line Preset Toggle (Tab 2)
    document.getElementById("linePresetToggle").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-preset]");
      if (!btn) return;
      state.linePreset = btn.dataset.preset;
      document.querySelectorAll("#linePresetToggle .seg-btn").forEach((b) =>
        b.classList.toggle("active", b.dataset.preset === state.linePreset)
      );
      if (state.linePreset === "global") {
        state.activeLineSymbols = new Set(["MOO", "XBI", "QTUM", "URA", "UFO", "BOTZ", "CIBR", "QQQ"]);
      } else if (state.linePreset === "korea") {
        state.activeLineSymbols = new Set(["097950.KS", "207940.KS", "017670.KS", "034020.KS", "012450.KS", "277810.KQ", "053800.KQ", "^KS11"]);
      } else {
        state.activeLineSymbols = new Set(["CIBR", "XBI", "QTUM", "053800.KQ", "017670.KS", "NVDA", "QQQ"]);
      }
      renderWeeklyLinesChart();
    });

    // Delegated clicks inside main container
    document.getElementById("mainContainer").addEventListener("click", (e) => {
      const lineBtn = e.target.closest("[data-linesym]");
      if (lineBtn) {
        const sym = lineBtn.dataset.linesym;
        if (state.activeLineSymbols.has(sym) && state.activeLineSymbols.size > 1) {
          state.activeLineSymbols.delete(sym);
        } else {
          state.activeLineSymbols.add(sym);
        }
        renderWeeklyLinesChart();
        return;
      }

      const ctBtn = e.target.closest("[data-ctfilter]");
      if (ctBtn) {
        state.ctFilter = ctBtn.dataset.ctfilter;
        document.querySelectorAll("#ctFilterToggle .seg-btn").forEach((b) =>
          b.classList.toggle("active", b.dataset.ctfilter === state.ctFilter)
        );
        renderClinicalRecentTable();
        return;
      }

      const nihBtn = e.target.closest("[data-nihcat]");
      if (nihBtn) {
        state.nihCategory = nihBtn.dataset.nihcat;
        document.querySelectorAll("[data-nihcat]").forEach((b) =>
          b.classList.toggle("active", b.dataset.nihcat === state.nihCategory)
        );
        renderNihProjectsTable();
        return;
      }

      const secFormBtn = e.target.closest("[data-form]");
      if (secFormBtn) {
        state.secForm = secFormBtn.dataset.form;
        document.querySelectorAll("#secFormToggle .seg-btn").forEach((b) =>
          b.classList.toggle("active", b.dataset.form === state.secForm)
        );
        renderSecFilingsTable();
        return;
      }

      const secSecBtn = e.target.closest("[data-secsector]");
      if (secSecBtn) {
        state.secSector = secSecBtn.dataset.secsector;
        document.querySelectorAll("[data-secsector]").forEach((b) =>
          b.classList.toggle("active", b.dataset.secsector === state.secSector)
        );
        renderSecFilingsTable();
        return;
      }

      const axBtn = e.target.closest("[data-arxivsec]");
      if (axBtn) {
        state.arxivSector = axBtn.dataset.arxivsec;
        document.querySelectorAll("[data-arxivsec]").forEach((b) =>
          b.classList.toggle("active", b.dataset.arxivsec === state.arxivSector)
        );
        renderArxivPapers();
        return;
      }

      const hubSecBtn = e.target.closest("[data-hubsec]");
      if (hubSecBtn) {
        state.hubSector = hubSecBtn.dataset.hubsec;
        renderHubTab();
        return;
      }

      // Portfolio horizon toggles, sector switcher & overlay chips
      const pHorBtn = e.target.closest("[data-phorizon]");
      if (pHorBtn) {
        state.portfolioHorizon = pHorBtn.dataset.phorizon;
        document.querySelectorAll("#portfolioOverviewHorizon .seg-btn").forEach((b) =>
          b.classList.toggle("active", b.dataset.phorizon === state.portfolioHorizon)
        );
        renderPortfolioTab();
        return;
      }

      const pdHorBtn = e.target.closest("[data-pdhorizon]");
      if (pdHorBtn) {
        state.portfolioDetailHorizon = pdHorBtn.dataset.pdhorizon;
        document.querySelectorAll("#portfolioDetailHorizon .seg-btn").forEach((b) =>
          b.classList.toggle("active", b.dataset.pdhorizon === state.portfolioDetailHorizon)
        );
        renderPortfolioDetail();
        return;
      }

      const portSecBtn = e.target.closest("[data-portsector]");
      if (portSecBtn) {
        state.portfolioSector = portSecBtn.dataset.portsector;
        state.portfolioOverlays = new Set(["QQQ"]);
        renderPortfolioTab();
        return;
      }

      const portOvBtn = e.target.closest("[data-portoverlay]");
      if (portOvBtn) {
        const k = portOvBtn.dataset.portoverlay;
        if (state.portfolioOverlays.has(k)) state.portfolioOverlays.delete(k);
        else state.portfolioOverlays.add(k);
        renderPortfolioDetail();
        return;
      }

      // Sector card & table quick jumps
      const jPort = e.target.closest("[data-jump-portfolio]");
      if (jPort) {
        state.portfolioSector = jPort.dataset.jumpPortfolio;
        state.portfolioOverlays = new Set(["QQQ"]);
        switchTab("portfolio", "portfolioDetailSection");
        return;
      }
      const jNews = e.target.closest("[data-jump-news]");
      if (jNews) {
        state.hubSector = jNews.dataset.jumpNews;
        switchTab("hub");
        return;
      }
      const jSec = e.target.closest("[data-jump-sec]");
      if (jSec) {
        state.secSector = jSec.dataset.jumpSec;
        state.arxivSector = jSec.dataset.jumpSec;
        switchTab("filings");
        return;
      }
      const jCmp = e.target.closest("[data-jump-compare]");
      if (jCmp) {
        switchTab("compare");
      }
    });

    // News Hub search & dropdown filters
    document.getElementById("newsSearchInput").addEventListener("input", (e) => {
      state.hubQuery = e.target.value;
      renderHubTab();
    });
    document.getElementById("newsLangFilter").addEventListener("change", (e) => {
      state.hubLang = e.target.value;
      renderHubTab();
    });
    document.getElementById("newsSourceFilter").addEventListener("change", (e) => {
      state.hubSource = e.target.value;
      renderHubTab();
    });
  }

  // ------------------------------------------------------------------------
  // PWA Service Worker & Add-to-Home-Screen Support
  // ------------------------------------------------------------------------
  function registerPwa() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    }

    const installBtn = document.getElementById("btnPwaInstall");
    const modal = document.getElementById("pwaModal");
    const closeBtn = document.getElementById("btnClosePwaModal");

    window.addEventListener("beforeinstallprompt", (e) => {
      e.preventDefault();
      state.deferredPrompt = e;
    });

    installBtn.addEventListener("click", async () => {
      if (state.deferredPrompt) {
        state.deferredPrompt.prompt();
        await state.deferredPrompt.userChoice;
        state.deferredPrompt = null;
      } else {
        modal.classList.add("open");
      }
    });

    closeBtn.addEventListener("click", () => modal.classList.remove("open"));
    modal.addEventListener("click", (e) => {
      if (e.target === modal) modal.classList.remove("open");
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
