/* IndiaMonsoonWater — 641-District Atlas, Dossier, Quadrant & Scorecard */
(function () {
  "use strict";

  const REGION_COLORS = {
    "Himalayan/North": "#445B7E",
    "Indo-Gangetic Plain": "#1A6B6D",
    "Arid/Semi-Arid West": "#C0553A",
    "Central Highlands": "#B58129",
    "Peninsular/Deccan": "#8B4E3C",
    "East/Northeast & Islands": "#4B7957"
  };

  const REGION_PALETTE = ["#445B7E", "#1A6B6D", "#C0553A", "#B58129", "#7C527A", "#4B7957"];

  const LAYERS = {
    whiplash: {
      title: "Monsoon Whiplash Index",
      desc: "Composite z-score of +ΔR95p, +ΔSDII, +ΔCDD_JJAS, and +ΔPET (1996–2025 vs 1951–1980).",
      unit: "z-score",
      accessor: d => num(d.whiplash_index),
      fmt: v => (v >= 0 ? "+" : "") + v.toFixed(2),
      domain: [-1.8, 0, 1.8],
      colors: ["#1A6B6D", "#EAE5D9", "#C0553A"]
    },
    delta_r95p: {
      title: "Extreme-Burst Share Shift (ΔR95p)",
      desc: "Change in fraction of annual rainfall falling in >=95th percentile wet days (percentage points).",
      unit: "pp",
      accessor: d => num(d.delta_r95p_pp),
      fmt: v => (v >= 0 ? "+" : "") + v.toFixed(1) + " pp",
      domain: [-8, 0, 12],
      colors: ["#1A6B6D", "#EAE5D9", "#C0553A"]
    },
    rain_trend: {
      title: "125-Year Rainfall Trend (1901–2025)",
      desc: "Non-parametric Theil-Sen slope of annual precipitation in mm per decade.",
      unit: "mm/dec",
      accessor: d => num(d.trend_1901_annual_slope),
      fmt: v => (v >= 0 ? "+" : "") + v.toFixed(1),
      domain: [-25, 0, 25],
      colors: ["#C0553A", "#EAE5D9", "#1A6B6D"]
    },
    p_minus_pet: {
      title: "Climatic Water Balance (P − PET)",
      desc: "Modern (1996–2025) annual rainfall minus Hargreaves-Samani potential evapotranspiration.",
      unit: "mm/yr",
      accessor: d => num(d.p_minus_pet_mm),
      fmt: v => Math.round(v) + " mm",
      domain: [-1400, -200, 1200],
      colors: ["#C0553A", "#E9D9B8", "#1A6B6D"]
    },
    gw_exposure: {
      title: "Groundwater & Distant-Water Exposure",
      desc: "Census 2011 share of non-tap households (borewells/handpumps, uncovered wells, surface water, other).",
      unit: "% HH",
      accessor: d => gwExposure(d),
      fmt: v => (v == null ? "N/A" : v.toFixed(1) + "%"),
      domain: [20, 60, 95],
      colors: ["#DCE8DE", "#B58129", "#C0553A"]
    },
    rwh_days: {
      title: "Rooftop RWH Reliability (20 kL @ 55 LPCD)",
      desc: "Days/year a 100 m² roof + 20 kL cistern meets a 5-person household's 275 L/day JJM demand.",
      unit: "days/yr",
      accessor: d => num(d.rwh_20kl_jjm?.reliable_days_yr),
      fmt: v => Math.round(v) + " d/yr",
      domain: [60, 180, 340],
      colors: ["#C0553A", "#B58129", "#1A6B6D"]
    }
  };

  const state = {
    atlas: null,
    geo: null,
    districts: [],
    byCode: new Map(),
    regionColors: new Map(),
    layer: "whiplash",
    selectedCode: null,
    sortCol: "whiplash_index",
    sortDesc: true,
    filterSearch: "",
    filterState: "",
    filterRegion: ""
  };

  function num(v) {
    if (v === null || v === undefined || typeof v === "boolean" || Number.isNaN(Number(v))) return null;
    return Number(v);
  }

  function gwExposure(d) {
    if (d.census_matched === false) return null;
    const tap = num(d.tapwater_pct);
    if (tap !== null) return Math.max(0, Math.min(100, 100 - tap));
    const gw = num(d.gw_bore_handpump_pct) || 0;
    const uw = num(d.uncovered_well_pct) || 0;
    const sw = num(d.surface_water_pct) || 0;
    return gw + uw + sw > 0 ? Math.min(100, gw + uw + sw) : null;
  }

  function codeOf(d) {
    return String(d.censuscode);
  }

  function propCode(feat) {
    const p = feat.properties || {};
    return String(p.censuscode);
  }

  function ringSignedArea(ring) {
    let a = 0;
    for (let i = 0, n = ring.length; i < n; i++) {
      const p1 = ring[i];
      const p2 = ring[(i + 1) % n];
      a += p1[0] * p2[1] - p2[0] * p1[1];
    }
    return a * 0.5;
  }

  function rewindPolygonRings(rings) {
    for (let i = 0; i < rings.length; i++) {
      const area = ringSignedArea(rings[i]);
      if (i === 0 ? area > 0 : area < 0) {
        rings[i].reverse();
      }
    }
  }

  function rewindGeoJson(geo) {
    for (const feat of (geo.features || [])) {
      const g = feat.geometry;
      if (!g) continue;
      if (g.type === "Polygon") rewindPolygonRings(g.coordinates);
      else if (g.type === "MultiPolygon") g.coordinates.forEach(rewindPolygonRings);
    }
    return geo;
  }

  function showTooltip(html, evt) {
    const tip = document.getElementById("d3-tooltip");
    tip.innerHTML = html;
    tip.hidden = false;
    const pad = 14;
    let x = evt.clientX + pad;
    let y = evt.clientY + pad;
    const r = tip.getBoundingClientRect();
    if (x + r.width > window.innerWidth - 10) x = evt.clientX - r.width - pad;
    if (y + r.height > window.innerHeight - 10) y = evt.clientY - r.height - pad;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }

  function hideTooltip() {
    document.getElementById("d3-tooltip").hidden = true;
  }

  function fdrLabel(d) {
    const q = num(d.trend_1951_r95p_q);
    const p = num(d.trend_1951_r95p_p);
    if (d.dual_significant_whiplash) return { text: "Dual Sig. Whiplash", cls: "pill-terracotta" };
    if (q !== null && q < 0.10) return { text: "R95p FDR q < 0.10", cls: "pill-ochre" };
    if (p !== null && p < 0.05) return { text: "Nominal p < 0.05", cls: "pill-ochre" };
    return { text: "Non-sig shift", cls: "pill-muted" };
  }

  function getColorScale(layerKey) {
    const cfg = LAYERS[layerKey];
    return d3.scaleLinear().domain(cfg.domain).range(cfg.colors).clamp(true);
  }

  async function init() {
    try {
      const [atlasResp, geoResp] = await Promise.all([
        fetch("data/india_monsoon_water.json"),
        fetch("data/india_districts_geo.json")
      ]);
      if (!atlasResp.ok || !geoResp.ok) {
        throw new Error("Pipeline JSON files not ready yet (run Stages 01–03 first).");
      }
      state.atlas = await atlasResp.json();
      state.geo = rewindGeoJson(await geoResp.json());

      state.districts = (state.atlas.districts || []).map(d => ({
        ...d,
        _code: codeOf(d)
      }));
      state.byCode = new Map(state.districts.map(d => [d._code, d]));

      const regions = Array.from(new Set(state.districts.map(d => d.macro_region).filter(Boolean)));
      regions.forEach((r, i) => {
        state.regionColors.set(r, REGION_COLORS[r] || REGION_PALETTE[i % REGION_PALETTE.length]);
      });

      renderHeaderAndKPIs();
      populateFilters();
      bindEvents();
      renderMap();
      renderScatter();
      renderRegionMultiples();
      renderTable();

      const defaultDist = state.districts.find(d => Number(d.censuscode) === 521) ||
        state.districts.find(d => /pune/i.test(d.district || "")) ||
        state.districts[0];
      if (defaultDist) selectDistrict(defaultDist._code, false);

      document.getElementById("footer-status").textContent =
        `Loaded ${state.districts.length} districts · GeoJSON features: ${(state.geo.features || []).length}`;
    } catch (err) {
      const banner = document.getElementById("global-alert");
      banner.hidden = false;
      banner.textContent = `Data loading notice: ${err.message}`;
      document.getElementById("footer-status").textContent = "Awaiting Stage 01–03 JSON outputs";
    }
  }

  function renderHeaderAndKPIs() {
    const sum = state.atlas.national_summary || {};
    const fdrR95 = state.atlas.fdr_summary?.["1951_2025"]?.r95p_share || {};
    const nDist = Number(sum.n_districts_total ?? state.districts.length);
    document.getElementById("mh-districts").textContent = String(nDist);

    const dualCount = Number(sum.dual_significant_whiplash_count ?? 0);
    const fdrPos = Number(fdrR95.pos_fdr10 ?? 0);
    const nomPos = Number(fdrR95.pos_p05 ?? 0);
    document.getElementById("kpi-whiplash-val").textContent = `${dualCount} dual / ${fdrPos} FDR`;
    document.getElementById("kpi-whiplash-note").textContent =
      `65 dual-sig whiplash; ${fdrPos} FDR q<0.10 (${nomPos} nom p<0.05) R95p rises`;

    const meanR95 = num(sum.mean_delta_r95p_pp);
    const meanCdd = num(sum.mean_delta_cdd_days);
    document.getElementById("kpi-r95p-val").textContent =
      meanR95 != null ? `${meanR95 >= 0 ? "+" : ""}${meanR95.toFixed(2)} pp` : "—";
    document.getElementById("kpi-r95p-note").textContent =
      `ΔCDD_JJAS mean: ${meanCdd != null ? (meanCdd >= 0 ? "+" : "") + meanCdd.toFixed(2) + " d" : "—"} (1996–25 vs 1951–80)`;

    const expVals = state.districts.map(gwExposure).filter(v => v != null);
    const meanExp = d3.mean(expVals);
    const matched = Number(sum.n_districts_census_matched ?? expVals.length);
    const unmatched = nDist - matched;
    document.getElementById("kpi-exposure-val").textContent =
      meanExp != null ? `${meanExp.toFixed(1)}%` : "—";
    document.getElementById("kpi-exposure-note").textContent =
      `Non-tap HH share (${matched} matched, ${unmatched} explicit gap)`;

    const rwhMean = num(sum.rwh20_jjm_mean_reliable_days_yr);
    const medPay = num(sum.rwh20_jjm_median_payback_yr);
    document.getElementById("kpi-rwh-val").textContent =
      rwhMean != null ? `${rwhMean.toFixed(1)} d/yr` : "—";
    document.getElementById("kpi-rwh-note").textContent =
      `Median tanker payback: ${medPay != null ? medPay.toFixed(1) + " yrs" : "—"} @ ₹150/kL`;
  }

  function populateFilters() {
    const states = Array.from(new Set(state.districts.map(d => d.state).filter(Boolean))).sort();
    const stSel = document.getElementById("tbl-state");
    states.forEach(s => {
      const o = document.createElement("option");
      o.value = s;
      o.textContent = s;
      stSel.appendChild(o);
    });

    const regions = Array.from(new Set(state.districts.map(d => d.macro_region).filter(Boolean))).sort();
    const rgSel = document.getElementById("tbl-region");
    regions.forEach(r => {
      const o = document.createElement("option");
      o.value = r;
      o.textContent = r;
      rgSel.appendChild(o);
    });
  }

  function bindEvents() {
    document.getElementById("layer-pills").addEventListener("click", evt => {
      const btn = evt.target.closest(".layer-btn");
      if (!btn) return;
      state.layer = btn.dataset.layer;
      document.querySelectorAll(".layer-btn").forEach(b => b.classList.toggle("active", b === btn));
      updateMapColors();
    });

    document.getElementById("tbl-search").addEventListener("input", evt => {
      state.filterSearch = evt.target.value.trim().toLowerCase();
      renderTable();
    });
    document.getElementById("tbl-state").addEventListener("change", evt => {
      state.filterState = evt.target.value;
      renderTable();
    });
    document.getElementById("tbl-region").addEventListener("change", evt => {
      state.filterRegion = evt.target.value;
      renderTable();
    });

    document.querySelectorAll("#scorecard-table thead th[data-sort]").forEach(th => {
      th.addEventListener("click", () => {
        const col = th.dataset.sort;
        if (state.sortCol === col) {
          state.sortDesc = !state.sortDesc;
        } else {
          state.sortCol = col;
          state.sortDesc = col !== "district" && col !== "state";
        }
        renderTable();
      });
    });

    document.getElementById("btn-export-csv").addEventListener("click", exportFilteredCSV);
  }

  function renderMap() {
    const svg = d3.select("#india-map-svg");
    svg.selectAll("*").remove();

    const features = state.geo.features || [];
    const projection = d3.geoMercator().fitExtent([[18, 18], [742, 802]], state.geo);
    const path = d3.geoPath(projection);

    const g = svg.append("g").attr("class", "map-districts");
    g.selectAll("path")
      .data(features)
      .join("path")
      .attr("class", "district-path")
      .attr("d", path)
      .attr("data-code", f => propCode(f))
      .on("mousemove", (evt, f) => {
        const c = propCode(f);
        const d = state.byCode.get(c);
        const p = f.properties || {};
        const name = d ? d.district : (p.district || "District");
        const st = d ? d.state : (p.state || "");
        if (!d) {
          showTooltip(`<strong>${esc(name)}</strong><div class="tip-meta">${esc(st)} · Code ${c}</div><div>No metric record</div>`, evt);
          return;
        }
        const cfg = LAYERS[state.layer];
        const val = cfg.accessor(d);
        const fdr = fdrLabel(d);
        const mkP = num(d.trend_1951_r95p_p);
        const fdrQ = num(d.trend_1951_r95p_q);
        const rwhDays = num(d.rwh_20kl_jjm?.reliable_days_yr);
        showTooltip(
          `<strong>${esc(name)}</strong>
           <div class="tip-meta">${esc(st)} · ${esc(d.macro_region || "")} · ${fdr.text}</div>
           <div class="tip-grid">
             <span>${cfg.title}:</span><span>${val != null ? cfg.fmt(val) : "No IMD grid"}</span>
             <span>ΔR95p / ΔCDD:</span><span>${fmtSigned(d.delta_r95p_pp, 1)} pp / ${fmtSigned(d.delta_cdd_days, 1)} d</span>
             <span>R95p MK p / FDR q:</span><span>${mkP != null ? mkP.toExponential(2) : "—"} / ${fdrQ != null ? fdrQ.toFixed(3) : "—"}</span>
             <span>RWH 20kL:</span><span>${rwhDays != null ? Math.round(rwhDays) + " d/yr" : "N/A"}</span>
           </div>`,
          evt
        );
      })
      .on("mouseleave", hideTooltip)
      .on("click", (_, f) => {
        const c = propCode(f);
        if (state.byCode.has(c)) selectDistrict(c, true);
      });

    updateMapColors();
  }

  function updateMapColors() {
    const cfg = LAYERS[state.layer];
    const scale = getColorScale(state.layer);
    const layerIdx = Object.keys(LAYERS).indexOf(state.layer) + 1;

    document.getElementById("map-layer-tag").textContent = `LAYER ${layerIdx} / 6`;
    document.getElementById("map-layer-desc").textContent = cfg.desc;
    document.getElementById("legend-min").textContent = cfg.fmt(cfg.domain[0]);
    document.getElementById("legend-max").textContent = cfg.fmt(cfg.domain[2]);
    document.getElementById("legend-unit").textContent = `Unit: ${cfg.unit}`;
    document.getElementById("legend-ramp").style.background =
      `linear-gradient(90deg, ${cfg.colors[0]} 0%, ${cfg.colors[1]} 50%, ${cfg.colors[2]} 100%)`;

    d3.selectAll("#india-map-svg .district-path")
      .transition()
      .duration(220)
      .attr("fill", f => {
        const d = state.byCode.get(propCode(f));
        if (!d) return "#CFC9BC";
        const v = cfg.accessor(d);
        return v == null ? "#CFC9BC" : scale(v);
      });
  }

  function fmtSigned(v, dec = 1) {
    const n = num(v);
    if (n === null) return "—";
    return (n >= 0 ? "+" : "") + n.toFixed(dec);
  }

  function selectDistrict(code, scrollRow) {
    const d = state.byCode.get(String(code));
    if (!d) return;
    state.selectedCode = d._code;

    d3.selectAll(".district-path").classed("selected", f => propCode(f) === d._code);
    d3.selectAll(".scatter-dot")
      .attr("stroke-width", p => (p._code === d._code ? 2.4 : 0.7))
      .attr("stroke", p => (p._code === d._code ? "#1F272D" : "#FFF"));

    document.querySelectorAll("#scorecard-tbody tr").forEach(tr => {
      const isSel = tr.dataset.code === d._code;
      tr.classList.toggle("selected-row", isSel);
      if (isSel && scrollRow) tr.scrollIntoView({ block: "nearest", behavior: "smooth" });
    });

    renderDossier(d);
  }

  function renderDossier(d) {
    document.getElementById("dos-name").textContent = d.district || "Unknown District";
    document.getElementById("dos-sub").textContent =
      `${d.state || ""} · ${d.macro_region || ""} · Code ${d._code} · Elev ${Math.round(num(d.elev_mean_m) || 0)} m`;

    const fdr = fdrLabel(d);
    const badge = document.getElementById("dos-fdr-badge");
    badge.textContent = fdr.text;
    badge.className = `pill ${fdr.cls}`;

    const pills = document.getElementById("dos-pills");
    const dr95 = num(d.delta_r95p_pp);
    const dcdd = num(d.delta_cdd_days);
    const dpet = num(d.delta_pet_pct);
    const gridTag = d.imd_rain_complete === false ? `<span class="pill pill-ochre">IMD Rain Gap</span>` : "";
    pills.innerHTML = [
      `<span class="pill ${dr95 > 0 ? "pill-terracotta" : "pill-teal"}">ΔR95p: ${fmtSigned(dr95, 1)} pp</span>`,
      `<span class="pill ${dcdd > 0 ? "pill-ochre" : "pill-sage"}">ΔCDD: ${fmtSigned(dcdd, 1)} d</span>`,
      `<span class="pill pill-indigo">ΔPET: ${fmtSigned(dpet, 1)}%</span>`,
      `<span class="pill pill-muted">Whiplash z: ${fmtSigned(d.whiplash_index, 2)}</span>`,
      gridTag
    ].join("");

    const rainMod = num(d.annual_mm);
    const dAnn = num(d.delta_annual_pct);
    document.getElementById("dos-rain").textContent = rainMod != null ? `${Math.round(rainMod)} mm` : "No IMD grid";
    document.getElementById("dos-rain-sub").textContent =
      dAnn != null ? `Shift vs 1951–80: ${fmtSigned(dAnn, 1)}% (${d.n_rain_cells || 0} cells)` : "Outside mainland 0.25° grid";

    const pPet = num(d.p_minus_pet_mm);
    const petMod = num(d.pet_mm);
    document.getElementById("dos-balance").textContent = pPet != null ? `${Math.round(pPet)} mm` : "—";
    document.getElementById("dos-pet-sub").textContent = petMod != null ? `PET: ${Math.round(petMod)} mm/yr` : "No IMD temp grid";

    const mkP = num(d.trend_1951_r95p_p);
    document.getElementById("dos-whiplash").textContent = `${fmtSigned(dr95, 1)} pp / ${fmtSigned(dcdd, 1)} d`;
    document.getElementById("dos-mk-sub").textContent = mkP != null ? `R95p MK p = ${mkP.toExponential(2)}` : "Incomplete series";

    const optKl = num(d.rwh_optimal_tank_kl);
    const payYr = num(d.rwh_20kl_jjm?.payback_yr_tanker);
    const rwh20Days = num(d.rwh_20kl_jjm?.reliable_days_yr);
    const lcoh20 = num(d.rwh_20kl_jjm?.lcoh_inr_kl);
    document.getElementById("dos-rwh").textContent =
      optKl != null ? `Opt ${optKl} kL · ${payYr != null ? payYr.toFixed(1) + " yr" : "—"}` : "No daily rain";
    document.getElementById("dos-rwh-sub").textContent =
      rwh20Days != null ? `20 kL: ${rwh20Days.toFixed(0)} d/yr · LCOH ₹${Math.round(lcoh20 || 0)}/kL` : "Outside simulation grid";

    document.getElementById("dos-trend-label").textContent =
      `${fmtSigned(d.trend_1901_annual_slope, 1)} mm/dec`;
    renderDossierSparkline(d);
    renderCensusBar(d);
    renderDossierRwhCurve(d);

    const mar = d.mar_checkdam || {};
    const cdMl = num(mar.annual_recharge_ml);
    const cdCap = num(mar.flash_flood_captured_pct);
    const cdRabi = num(mar.irrigable_ha_rabi);
    const dripSave = num(d.solar_drip?.drip_saving_kl_ha_yr);
    const slope = num(d.slope_mean_pct);
    document.getElementById("dos-slope-label").textContent = slope != null ? `Slope ${slope.toFixed(1)}%` : "DEM z7";
    document.getElementById("dos-checkdam-box").innerHTML =
      `<div class="ms-v" style="font-size:14px;">${cdMl != null ? cdMl.toFixed(2) + " ML/yr recharge" : "No IMD grid"} · ${cdCap != null ? cdCap.toFixed(0) + "% burst captured" : ""}</div>` +
      `<div class="ms-s">Supports ~${cdRabi != null ? cdRabi.toFixed(2) : "—"} ha Rabi @ 300 mm · Drip saving: ${dripSave != null ? Math.round(dripSave).toLocaleString("en-IN") + " kL/ha/yr" : "—"}</div>`;

    const simLink = document.getElementById("dos-sim-link");
    const hdrSimLink = document.getElementById("hdr-sim-link");
    if (d.imd_rain_complete !== false) {
      const simUrl = `sim.html?d=${encodeURIComponent(d._code)}`;
      simLink.href = simUrl;
      hdrSimLink.href = simUrl;
      simLink.textContent = "Simulate this district →";
    } else {
      simLink.href = "sim.html";
      simLink.textContent = "Open Simulator (mainland districts) →";
    }
  }

  function renderDossierSparkline(d) {
    const box = d3.select("#dos-sparkline");
    box.selectAll("*").remove();
    const vals = d.decadal_rain_mm || [];
    if (!vals.length || vals.every(v => v == null)) {
      box.append("div").style("font-size", "12px").style("color", "var(--ink-muted)").text("No IMD decadal series for this island/border district.");
      return;
    }
    const bins = state.atlas.metadata?.decadal_bins || ["1901–10", "1911–20", "1921–30", "1931–40", "1941–50", "1951–60", "1961–70", "1971–80", "1981–90", "1991–00", "2001–10", "2011–20", "2021–25"];
    const pts = vals.map((v, i) => ({
      x: 1905 + i * 10,
      label: bins[i] || String(1905 + i * 10),
      y: Number(v)
    })).filter(p => Number.isFinite(p.y));

    const w = 360, h = 86, m = { t: 8, r: 10, b: 18, l: 36 };
    const svg = box.append("svg").attr("viewBox", `0 0 ${w} ${h}`);
    const x = d3.scaleLinear().domain(d3.extent(pts, p => p.x)).range([m.l, w - m.r]);
    const y = d3.scaleLinear().domain([0, (d3.max(pts, p => p.y) || 100) * 1.12]).range([h - m.b, m.t]);

    svg.append("g").attr("transform", `translate(0,${h - m.b})`)
      .call(d3.axisBottom(x).tickValues([1905, 1945, 1985, 2025]).tickFormat(d3.format("d")))
      .call(g => g.selectAll("text").style("font-size", "9px").style("font-family", "var(--font-mono)"));
    svg.append("g").attr("transform", `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(3))
      .call(g => g.selectAll("text").style("font-size", "9px").style("font-family", "var(--font-mono)"));

    const area = d3.area().x(p => x(p.x)).y0(h - m.b).y1(p => y(p.y)).curve(d3.curveMonotoneX);
    const line = d3.line().x(p => x(p.x)).y(p => y(p.y)).curve(d3.curveMonotoneX);
    svg.append("path").datum(pts).attr("fill", "rgba(26,107,109,0.16)").attr("d", area);
    svg.append("path").datum(pts).attr("fill", "none").attr("stroke", "#1A6B6D").attr("stroke-width", 2).attr("d", line);
    svg.selectAll("circle").data(pts).join("circle")
      .attr("cx", p => x(p.x)).attr("cy", p => y(p.y)).attr("r", 2.5)
      .attr("fill", "#1A6B6D");
  }

  function renderCensusBar(d) {
    const bar = document.getElementById("dos-water-bar");
    const leg = document.getElementById("dos-water-legend");
    const st = document.getElementById("dos-census-status");
    if (d.census_matched === false) {
      st.textContent = "UNMATCHED";
      bar.innerHTML = `<div style="width:100%;background:#CFC9BC;"></div>`;
      leg.innerHTML = `<span>Census 2011 row explicitly flagged unmatched (no imputation).</span>`;
      return;
    }
    const tap = num(d.tapwater_pct) || 0;
    const gw = num(d.gw_bore_handpump_pct) || 0;
    const well = num(d.uncovered_well_pct) || 0;
    const surf = num(d.surface_water_pct) || 0;
    const away = num(d.water_away_pct) || 0;
    const other = Math.max(0, 100 - (tap + gw + well + surf));
    st.textContent = `Away: ${away.toFixed(1)}%`;

    const segs = [
      { label: "Tap", val: tap, color: "#1A6B6D" },
      { label: "Bore/HP", val: gw, color: "#445B7E" },
      { label: "Uncov. Well", val: well, color: "#B58129" },
      { label: "Surface", val: surf, color: "#C0553A" },
      { label: "Other", val: other, color: "#B8B2A4" }
    ];
    bar.innerHTML = segs.map(s => `<div style="width:${s.val.toFixed(1)}%;background:${s.color};" title="${s.label}: ${s.val.toFixed(1)}%"></div>`).join("");
    leg.innerHTML = segs.filter(s => s.val > 0.5).map(s =>
      `<span><span class="swatch" style="background:${s.color};"></span>${s.label} ${s.val.toFixed(0)}%</span>`
    ).join("");
  }

  function renderDossierRwhCurve(d) {
    const box = d3.select("#dos-rwh-curve");
    box.selectAll("*").remove();
    const curve = d.rwh_curve_jjm || [];
    if (!curve.length) {
      box.append("div").style("font-size", "12px").style("color", "var(--ink-muted)").text("No RWH simulation available for this district.");
      return;
    }
    const pts = curve.map(row => ({ kl: Number(row[0]), days: Number(row[1]) }));
    const sizes = pts.map(p => p.kl);

    const w = 360, h = 82, m = { t: 8, r: 12, b: 18, l: 34 };
    const svg = box.append("svg").attr("viewBox", `0 0 ${w} ${h}`);
    const x = d3.scaleLinear().domain([5, 50]).range([m.l, w - m.r]);
    const y = d3.scaleLinear().domain([0, 365]).range([h - m.b, m.t]);

    svg.append("g").attr("transform", `translate(0,${h - m.b})`)
      .call(d3.axisBottom(x).tickValues(sizes).tickFormat(k => `${k}kL`))
      .call(g => g.selectAll("text").style("font-size", "9px").style("font-family", "var(--font-mono)"));
    svg.append("g").attr("transform", `translate(${m.l},0)`)
      .call(d3.axisLeft(y).tickValues([0, 180, 365]))
      .call(g => g.selectAll("text").style("font-size", "9px").style("font-family", "var(--font-mono)"));

    const line = d3.line().x(p => x(p.kl)).y(p => y(p.days)).curve(d3.curveMonotoneX);
    svg.append("path").datum(pts).attr("fill", "none").attr("stroke", "#4B7957").attr("stroke-width", 2.2).attr("d", line);
    svg.selectAll("circle").data(pts).join("circle")
      .attr("cx", p => x(p.kl)).attr("cy", p => y(p.days)).attr("r", 3)
      .attr("fill", p => p.kl === 20 ? "#C0553A" : "#4B7957");
  }

  function renderScatter() {
    const box = d3.select("#whiplash-scatter");
    box.selectAll("*").remove();
    const leg = document.getElementById("scatter-region-legend");
    leg.innerHTML = "";
    state.regionColors.forEach((col, reg) => {
      leg.innerHTML += `<span><span class="swatch" style="background:${col};border-radius:50%;"></span>${esc(reg)}</span>`;
    });

    const pts = state.districts.filter(d => num(d.delta_cdd_days) != null && num(d.delta_r95p_pp) != null);
    const w = 620, h = 400, m = { t: 18, r: 18, b: 42, l: 50 };
    const svg = box.append("svg").attr("viewBox", `0 0 ${w} ${h}`);

    const xExt = d3.extent(pts, d => num(d.delta_cdd_days));
    const yExt = d3.extent(pts, d => num(d.delta_r95p_pp));
    const x = d3.scaleLinear().domain([Math.min(-6, xExt[0] - 1), Math.max(8, xExt[1] + 1)]).range([m.l, w - m.r]);
    const y = d3.scaleLinear().domain([Math.min(-8, yExt[0] - 1), Math.max(10, yExt[1] + 1)]).range([h - m.b, m.t]);
    const popR = d3.scaleSqrt().domain([0, d3.max(pts, d => num(d.population) || 1e6)]).range([2.4, 11]);

    svg.append("rect")
      .attr("x", x(0)).attr("y", m.t)
      .attr("width", Math.max(0, (w - m.r) - x(0)))
      .attr("height", Math.max(0, y(0) - m.t))
      .attr("fill", "rgba(192,85,58,0.08)");

    svg.append("text").attr("x", w - m.r - 6).attr("y", m.t + 14).attr("text-anchor", "end")
      .style("font-family", "var(--font-mono)").style("font-size", "10px").style("fill", "#87311C")
      .text("WHIPLASH QUADRANT (+ΔCDD, +ΔR95p)");

    svg.append("line").attr("x1", x(0)).attr("x2", x(0)).attr("y1", m.t).attr("y2", h - m.b)
      .attr("stroke", "#B8B2A4").attr("stroke-dasharray", "4,3");
    svg.append("line").attr("x1", m.l).attr("x2", w - m.r).attr("y1", y(0)).attr("y2", y(0))
      .attr("stroke", "#B8B2A4").attr("stroke-dasharray", "4,3");

    svg.append("g").attr("transform", `translate(0,${h - m.b})`).call(d3.axisBottom(x))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "10px"));
    svg.append("g").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "10px"));

    svg.append("text").attr("x", (m.l + w - m.r) / 2).attr("y", h - 6).attr("text-anchor", "middle")
      .style("font-size", "11px").style("fill", "var(--ink-secondary)")
      .text("ΔCDD_JJAS (days, 1996–2025 vs 1951–1980)");
    svg.append("text").attr("transform", "rotate(-90)").attr("x", -(m.t + h - m.b) / 2).attr("y", 14).attr("text-anchor", "middle")
      .style("font-size", "11px").style("fill", "var(--ink-secondary)")
      .text("ΔR95p Share Shift (percentage points)");

    svg.selectAll(".scatter-dot")
      .data(pts)
      .join("circle")
      .attr("class", "scatter-dot")
      .attr("cx", d => x(num(d.delta_cdd_days)))
      .attr("cy", d => y(num(d.delta_r95p_pp)))
      .attr("r", d => popR(num(d.population) || 5e5))
      .attr("fill", d => state.regionColors.get(d.macro_region) || "#445B7E")
      .attr("fill-opacity", 0.72)
      .attr("stroke", "#FFF")
      .attr("stroke-width", 0.7)
      .style("cursor", "pointer")
      .on("mousemove", (evt, d) => {
        const fdr = fdrLabel(d);
        showTooltip(
          `<strong>${esc(d.district)}</strong>
           <div class="tip-meta">${esc(d.state)} · ${esc(d.macro_region)} · ${fdr.text}</div>
           <div class="tip-grid">
             <span>ΔR95p:</span><span>${fmtSigned(d.delta_r95p_pp, 1)} pp</span>
             <span>ΔCDD_JJAS:</span><span>${fmtSigned(d.delta_cdd_days, 1)} d</span>
             <span>Whiplash z:</span><span>${fmtSigned(d.whiplash_index, 2)}</span>
           </div>`,
          evt
        );
      })
      .on("mouseleave", hideTooltip)
      .on("click", (_, d) => selectDistrict(d._code, true));
  }

  function renderRegionMultiples() {
    const container = d3.select("#region-multiples");
    container.selectAll("*").remove();

    const regSeries = state.atlas.regional_series || {};
    const regSummaries = state.atlas.macro_regions || [];
    const years = state.atlas.national_series?.years_rain || d3.range(1901, 2026);
    const keys = Object.keys(regSeries);
    if (!keys.length) {
      container.append("div").style("font-size", "12px").text("Regional 1901–2025 series pending.");
      return;
    }

    keys.forEach(reg => {
      const obj = regSeries[reg] || {};
      const vals = Array.isArray(obj) ? obj : (obj.annual_mm || []);
      const col = state.regionColors.get(reg) || "#1A6B6D";
      const cell = container.append("div").attr("class", "multiple-cell");
      cell.append("h4").text(reg);
      const rs = regSummaries.find(r => r.macro_region === reg) || {};
      const baseMean = d3.mean(vals.slice(50, 80)) || 0;
      const modMean = d3.mean(vals.slice(95)) || 0;
      const pctDiff = baseMean > 0 ? ((modMean - baseMean) / baseMean) * 100 : 0;
      cell.append("div").attr("class", "multiple-meta")
        .text(`Base ${Math.round(baseMean)} → Mod ${Math.round(modMean)} mm (${fmtSigned(pctDiff, 1)}%)` +
              (rs.n_districts_total ? ` · ${rs.n_districts_total} dist` : ""));

      const w = 195, h = 88, m = { t: 6, r: 6, b: 16, l: 28 };
      const svg = cell.append("svg").attr("viewBox", `0 0 ${w} ${h}`).style("width", "100%");
      const pts = vals.map((v, i) => ({ yr: Number(years[i] || (1901 + i)), v: Number(v) }));
      const rolling = pts.map((p, i) => {
        const win = pts.slice(Math.max(0, i - 9), i + 1);
        return { yr: p.yr, v: d3.mean(win, k => k.v) };
      });
      const x = d3.scaleLinear().domain(d3.extent(pts, p => p.yr)).range([m.l, w - m.r]);
      const y = d3.scaleLinear().domain([d3.min(pts, p => p.v) * 0.85, d3.max(pts, p => p.v) * 1.05]).range([h - m.b, m.t]);

      svg.append("g").attr("transform", `translate(0,${h - m.b})`)
        .call(d3.axisBottom(x).tickValues([1901, 1960, 2025]).tickFormat(d3.format("d")))
        .call(g => g.selectAll("text").style("font-size", "8px").style("font-family", "var(--font-mono)"));
      svg.append("g").attr("transform", `translate(${m.l},0)`)
        .call(d3.axisLeft(y).ticks(2))
        .call(g => g.selectAll("text").style("font-size", "8px").style("font-family", "var(--font-mono)"));

      svg.append("line").attr("x1", m.l).attr("x2", w - m.r).attr("y1", y(baseMean)).attr("y2", y(baseMean))
        .attr("stroke", "#B8B2A4").attr("stroke-dasharray", "3,2");
      const rawLine = d3.line().x(p => x(p.yr)).y(p => y(p.v));
      const rollLine = d3.line().x(p => x(p.yr)).y(p => y(p.v)).curve(d3.curveMonotoneX);
      svg.append("path").datum(pts).attr("fill", "none").attr("stroke", col).attr("stroke-opacity", 0.35).attr("stroke-width", 1).attr("d", rawLine);
      svg.append("path").datum(rolling).attr("fill", "none").attr("stroke", col).attr("stroke-width", 2).attr("d", rollLine);
    });
  }

  function sortVal(d, col) {
    if (col === "gw_exposure_pct") return gwExposure(d);
    if (col === "rain_trend_mm_dec") return num(d.trend_1901_annual_slope);
    if (col === "rwh_20kl_days") return num(d.rwh_20kl_jjm?.reliable_days_yr);
    if (col === "payback_yr") return num(d.rwh_20kl_jjm?.payback_yr_tanker);
    return d[col];
  }

  function filteredDistricts() {
    const q = state.filterSearch;
    return state.districts.filter(d => {
      if (state.filterState && d.state !== state.filterState) return false;
      if (state.filterRegion && d.macro_region !== state.filterRegion) return false;
      if (q && !(String(d.district).toLowerCase().includes(q) || String(d.state).toLowerCase().includes(q))) return false;
      return true;
    }).sort((a, b) => {
      const col = state.sortCol;
      let va = sortVal(a, col);
      let vb = sortVal(b, col);
      if (typeof va === "string" || typeof vb === "string") {
        const cmp = String(va || "").localeCompare(String(vb || ""));
        return state.sortDesc ? -cmp : cmp;
      }
      va = va == null ? -Infinity : Number(va);
      vb = vb == null ? -Infinity : Number(vb);
      return state.sortDesc ? vb - va : va - vb;
    });
  }

  function renderTable() {
    const rows = filteredDistricts();
    document.getElementById("tbl-count").textContent = `${rows.length} districts`;
    const tbody = document.getElementById("scorecard-tbody");
    tbody.innerHTML = rows.map(d => {
      const exp = gwExposure(d);
      const trend = num(d.trend_1901_annual_slope);
      const rwh = num(d.rwh_20kl_jjm?.reliable_days_yr);
      const pay = num(d.rwh_20kl_jjm?.payback_yr_tanker);
      const sel = d._code === state.selectedCode ? "selected-row" : "";
      const simCell = d.imd_rain_complete !== false
        ? `<a class="btn secondary small" href="sim.html?d=${encodeURIComponent(d._code)}" onclick="event.stopPropagation()">Sim</a>`
        : `<span class="mono" style="color:var(--ink-muted);font-size:11px;">Gap</span>`;
      return `<tr data-code="${d._code}" class="${sel}">
        <td><strong>${esc(d.district)}</strong></td>
        <td>${esc(d.state)}</td>
        <td class="mono">${fmtSigned(d.whiplash_index, 2)}</td>
        <td class="mono">${fmtSigned(d.delta_r95p_pp, 1)}</td>
        <td class="mono">${fmtSigned(d.delta_cdd_days, 1)}</td>
        <td class="mono">${fmtSigned(trend, 1)}</td>
        <td class="mono">${num(d.p_minus_pet_mm) != null ? Math.round(num(d.p_minus_pet_mm)) : "—"}</td>
        <td class="mono">${exp != null ? exp.toFixed(1) + "%" : "Unmatched"}</td>
        <td class="mono">${rwh != null ? Math.round(rwh) : "—"}</td>
        <td class="mono">${pay != null ? pay.toFixed(1) : "—"}</td>
        <td>${simCell}</td>
      </tr>`;
    }).join("");

    tbody.querySelectorAll("tr").forEach(tr => {
      tr.addEventListener("click", () => selectDistrict(tr.dataset.code, false));
    });
  }

  function exportFilteredCSV() {
    const rows = filteredDistricts();
    const cols = ["censuscode", "district", "state", "macro_region", "whiplash_index", "delta_r95p_pp",
      "delta_cdd_days", "trend_1901_annual_slope", "p_minus_pet_mm", "gw_exposure_pct", "rwh_20kl_days", "payback_yr"];
    const lines = [cols.join(",")];
    rows.forEach(d => {
      const vals = [
        d._code,
        `"${String(d.district || "").replace(/"/g, '""')}"`,
        `"${String(d.state || "").replace(/"/g, '""')}"`,
        `"${String(d.macro_region || "").replace(/"/g, '""')}"`,
        num(d.whiplash_index) ?? "",
        num(d.delta_r95p_pp) ?? "",
        num(d.delta_cdd_days) ?? "",
        num(d.trend_1901_annual_slope) ?? "",
        num(d.p_minus_pet_mm) ?? "",
        gwExposure(d) ?? "",
        num(d.rwh_20kl_jjm?.reliable_days_yr) ?? "",
        num(d.rwh_20kl_jjm?.payback_yr_tanker) ?? ""
      ];
      lines.push(vals.join(","));
    });
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "india_monsoon_water_scorecard.csv";
    a.click();
  }

  function esc(s) {
    return String(s || "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]));
  }

  document.addEventListener("DOMContentLoaded", init);
})();
