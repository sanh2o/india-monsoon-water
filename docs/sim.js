/* IndiaMonsoonWater — Client-Side 365-Day Water-Balance & Check-Dam Simulator */
(function () {
  "use strict";

  const CRF = 0.08 * Math.pow(1.08, 20) / (Math.pow(1.08, 20) - 1); // 0.1018522...
  const TANK_SIZES = [2, 5, 10, 15, 20, 35, 50, 75, 100];

  const sim = {
    atlas: null,
    profiles: null,
    districts: [],
    byCode: new Map(),
    code: null,
    regime: "median",
    roofM2: 100,
    tankKl: 20,
    hhSize: 5,
    lpcd: 55,
    tankerPrice: 150,
    catchmentHa: 10
  };

  function num(v) {
    if (v === null || v === undefined || typeof v === "boolean" || Number.isNaN(Number(v))) return null;
    return Number(v);
  }

  async function init() {
    try {
      const [atlasResp, profResp] = await Promise.all([
        fetch("data/india_monsoon_water.json"),
        fetch("data/district_daily_profiles.json")
      ]);
      if (!atlasResp.ok || !profResp.ok) {
        throw new Error("Simulator data JSON files not ready yet (run Stages 01–03 first).");
      }
      sim.atlas = await atlasResp.json();
      sim.profiles = await profResp.json();
      sim.districts = (sim.atlas.districts || [])
        .map(d => ({ ...d, _code: String(d.censuscode) }))
        .filter(d => Boolean(sim.profiles[d._code]));
      sim.byCode = new Map(sim.districts.map(d => [d._code, d]));

      const params = new URLSearchParams(window.location.search);
      const requested = params.get("d");
      const fallback = sim.byCode.get("521") || sim.districts.find(d => /pune/i.test(d.district || "")) || sim.districts[0];
      if (requested && !sim.byCode.has(String(requested))) {
        const banner = document.getElementById("sim-alert");
        banner.hidden = false;
        banner.textContent = `District code ${requested} lacks a complete mainland IMD daily rainfall profile; showing ${fallback.district} instead.`;
      }
      sim.code = (requested && sim.byCode.has(String(requested))) ? String(requested) : (fallback ? fallback._code : null);

      populateSelect("");
      bindControls();
      if (sim.code) {
        document.getElementById("sim-district-select").value = sim.code;
        recompute();
      }
      document.getElementById("sim-footer-status").textContent =
        `Loaded ${sim.districts.length} complete-IMD district daily profiles`;
    } catch (err) {
      const banner = document.getElementById("sim-alert");
      banner.hidden = false;
      banner.textContent = `Simulator notice: ${err.message}`;
      document.getElementById("sim-footer-status").textContent = "Awaiting Stage 03 daily profiles";
    }
  }

  function populateSelect(query) {
    const sel = document.getElementById("sim-district-select");
    const q = query.trim().toLowerCase();
    const list = sim.districts
      .filter(d => !q || String(d.district).toLowerCase().includes(q) || String(d.state).toLowerCase().includes(q))
      .sort((a, b) => String(a.district).localeCompare(String(b.district)));

    sel.innerHTML = list.map(d =>
      `<option value="${d._code}">${esc(d.district)} (${esc(d.state)}) [${d._code}]</option>`
    ).join("");
    if (sim.code && list.some(d => d._code === sim.code)) sel.value = sim.code;
  }

  function bindControls() {
    document.getElementById("sim-district-search").addEventListener("input", evt => {
      populateSelect(evt.target.value);
      const sel = document.getElementById("sim-district-select");
      if (sel.value && sel.value !== sim.code) {
        sim.code = sel.value;
        recompute();
      }
    });

    document.getElementById("sim-district-select").addEventListener("change", evt => {
      sim.code = evt.target.value;
      const url = new URL(window.location.href);
      url.searchParams.set("d", sim.code);
      window.history.replaceState({}, "", url.toString());
      recompute();
    });

    document.getElementById("regime-tabs").addEventListener("click", evt => {
      const btn = evt.target.closest(".regime-btn");
      if (!btn) return;
      sim.regime = btn.dataset.regime;
      document.querySelectorAll(".regime-btn").forEach(b => b.classList.toggle("active", b === btn));
      recompute();
    });

    const bindRange = (id, key, onUpdate) => {
      document.getElementById(id).addEventListener("input", evt => {
        sim[key] = Number(evt.target.value);
        onUpdate();
        recompute();
      });
    };

    bindRange("sl-roof", "roofM2", () => {
      document.getElementById("val-roof").textContent = `${sim.roofM2} m²`;
    });
    bindRange("sl-tank", "tankKl", () => {
      document.getElementById("val-tank").textContent = `${sim.tankKl} kL`;
    });
    bindRange("sl-hh", "hhSize", () => {
      document.getElementById("val-hh").textContent = `${sim.hhSize} persons`;
      updateLpcdLabel();
    });
    bindRange("sl-lpcd", "lpcd", updateLpcdLabel);
    bindRange("sl-tanker", "tankerPrice", () => {
      document.getElementById("val-tanker").textContent = `₹${sim.tankerPrice} / kL`;
    });
    bindRange("sl-catchment", "catchmentHa", () => {
      document.getElementById("val-catchment").textContent = `${sim.catchmentHa} ha`;
    });

    document.querySelectorAll("[data-lpcd]").forEach(btn => {
      btn.addEventListener("click", () => {
        sim.lpcd = Number(btn.dataset.lpcd);
        document.getElementById("sl-lpcd").value = sim.lpcd;
        updateLpcdLabel();
        recompute();
      });
    });

    document.getElementById("btn-copy-link").addEventListener("click", () => {
      const url = new URL(window.location.href);
      url.searchParams.set("d", sim.code || "");
      navigator.clipboard?.writeText(url.toString());
      const b = document.getElementById("btn-copy-link");
      b.textContent = "Copied!";
      setTimeout(() => { b.textContent = "Copy District Link"; }, 1400);
    });
  }

  function updateLpcdLabel() {
    const dailyL = sim.hhSize * sim.lpcd;
    document.getElementById("val-lpcd").textContent = `${sim.lpcd} LPCD (${dailyL} L/d)`;
  }

  function getDailyRainMm(prof, regime) {
    const block = prof[regime] || {};
    const arr = block.rain_tmm || [];
    const year = block.year || "—";
    const rainMm = Array.from(arr, v => Number(v) / 10.0);
    return { year, rainMm: rainMm.slice(0, 365) };
  }

  // Exact match to Stage 03 simulate_rwh_daily()
  function runRwhMassBalance(rainMm, roofM2, tankKl, demandLDay, tankerPrice) {
    const demandKl = demandLDay / 1000.0;
    const factor = roofM2 * 0.85 / 1000.0; // mm -> kL
    const firstFlushMm = 1.0;

    let storageKl = 0.0;
    let prevRain = 0.0;
    let reliableDays = 0;
    let totalSpillKl = 0.0;
    let totalDeliveredKl = 0.0;
    const series = [];

    for (let i = 0; i < rainMm.length; i++) {
      const r = Math.max(0, rainMm[i]);
      let inflowKl = 0.0;
      if (r > 0.0) {
        const effR = prevRain <= 0.1 ? Math.max(0.0, r - firstFlushMm) : r;
        inflowKl = effR * factor;
      }
      prevRain = r;

      const avail = storageKl + inflowKl;
      const spill = avail > tankKl ? avail - tankKl : 0.0;
      const storedMid = avail - spill;
      const supplied = storedMid >= demandKl ? demandKl : storedMid;
      storageKl = storedMid - supplied;

      totalSpillKl += spill;
      totalDeliveredKl += supplied;
      if (supplied >= demandKl - 1e-9) reliableDays += 1;

      series.push({
        day: i + 1,
        rainMm: r,
        storageKl: storageKl,
        spillKl: spill,
        deficitL: Math.max(0, (demandKl - supplied) * 1000.0)
      });
    }

    const capex = 4500.0 * tankKl + 8000.0;
    const annualCost = capex * CRF + 1200.0;
    const lcoh = totalDeliveredKl > 0 ? annualCost / totalDeliveredKl : Infinity;
    const annualSavings = totalDeliveredKl * tankerPrice - 1200.0;
    const paybackYr = annualSavings > 0 ? capex / annualSavings : Infinity;

    return {
      reliableDays,
      harvestedKl: totalDeliveredKl,
      spillKl: totalSpillKl,
      capex,
      lcoh,
      paybackYr,
      series
    };
  }

  // Exact match to Stage 03 slope_to_burst_runoff() + simulate_checkdam_daily()
  function runCheckDam(rainMm, catchmentHa, slopePct, petMmYr) {
    const s = slopePct == null ? 2.0 : slopePct;
    let runoffCoeff = 0.20;
    if (s >= 8.0) runoffCoeff = 0.45;
    else if (s > 2.0) runoffCoeff = 0.20 + ((s - 2.0) / 6.0) * (0.45 - 0.20);

    const areaM2 = catchmentHa * 10000.0;
    const basinCapM3 = 15000.0;
    const pondAreaM2 = 5000.0;
    const percPotBase = 0.012 * pondAreaM2; // 60 m3/day
    const evapPotDay = ((petMmYr || 1650.0) / 365.0) * 0.001 * pondAreaM2;
    const inflowFactor = areaM2 * 0.001 * runoffCoeff;

    let storageM3 = 0.0;
    let totalInflow = 0.0;
    let totalSpill = 0.0;
    let totalRecharged = 0.0;
    const daily = [];

    for (let i = 0; i < rainMm.length; i++) {
      const r = Math.max(0, rainMm[i]);
      const inflow = r > 25.0 ? r * inflowFactor : 0.0;
      const avail = storageM3 + inflow;
      const spill = avail > basinCapM3 ? avail - basinCapM3 : 0.0;
      const storMid = avail - spill;

      let rech = 0.0;
      let evap = 0.0;
      if (storMid > 0.0) {
        const totLossPot = percPotBase + evapPotDay;
        const scale = storMid >= totLossPot ? 1.0 : (storMid / totLossPot);
        rech = percPotBase * scale;
        evap = evapPotDay * scale;
        storageM3 = storMid - rech - evap;
      } else {
        storageM3 = 0.0;
      }

      totalInflow += inflow;
      totalSpill += spill;
      totalRecharged += rech;

      daily.push({ day: i + 1, storageM3, rechargeM3: rech, overflowM3: spill });
    }

    const rechargeMl = totalRecharged / 1000.0;
    const capturedPct = totalInflow > 1e-6 ? (100.0 * (totalInflow - totalSpill)) / totalInflow : 0.0;
    const irrigableHaRabi = (rechargeMl * 1000.0) / 3000.0;
    const annualBenefit = irrigableHaRabi * 35000.0;
    const paybackYr = annualBenefit > 1e-6 ? 1200000.0 / annualBenefit : Infinity;

    return { runoffCoeff, rechargeMl, capturedPct, irrigableHaRabi, paybackYr, daily };
  }

  function recompute() {
    const d = sim.byCode.get(sim.code);
    const prof = sim.profiles[sim.code];
    if (!d || !prof) return;

    const driest = getDailyRainMm(prof, "driest");
    const median = getDailyRainMm(prof, "median");
    const wettest = getDailyRainMm(prof, "wettest");

    document.getElementById("reg-yr-driest").textContent = driest.year;
    document.getElementById("reg-yr-median").textContent = median.year;
    document.getElementById("reg-yr-wettest").textContent = wettest.year;

    const active = getDailyRainMm(prof, sim.regime);
    const annualRain = d3.sum(active.rainMm);
    const demandLDay = sim.hhSize * sim.lpcd;
    const res = runRwhMassBalance(active.rainMm, sim.roofM2, sim.tankKl, demandLDay, sim.tankerPrice);
    const cd = runCheckDam(active.rainMm, sim.catchmentHa, num(d.slope_mean_pct), num(d.pet_mm));

    document.getElementById("sim-mh-dist").textContent = `${d.district}`;
    document.getElementById("sim-mh-year").textContent = `${sim.regime.toUpperCase()} (${active.year})`;
    document.getElementById("sim-mh-rain").textContent = `${Math.round(annualRain)} mm`;
    document.getElementById("sim-mh-payback").textContent = Number.isFinite(res.paybackYr) ? `${res.paybackYr.toFixed(1)} yr` : ">30 yr";
    document.getElementById("sim-census-tag").textContent = `CODE ${d._code}`;

    document.getElementById("sim-kpi-days").textContent = `${res.reliableDays} d`;
    document.getElementById("sim-kpi-days-sub").textContent = `${((res.reliableDays / 365) * 100).toFixed(0)}% of year @ ${demandLDay} L/d`;
    document.getElementById("sim-kpi-harv").textContent = `${res.harvestedKl.toFixed(1)} kL`;
    document.getElementById("sim-kpi-spill").textContent = `Tank overflow: ${res.spillKl.toFixed(1)} kL/yr`;
    document.getElementById("sim-kpi-lcoh").textContent = Number.isFinite(res.lcoh) ? `₹${Math.round(res.lcoh)}/kL` : "—";
    document.getElementById("sim-kpi-capex").textContent = `CapEx ₹${(res.capex / 1000).toFixed(1)}k`;
    document.getElementById("sim-kpi-payback").textContent = Number.isFinite(res.paybackYr) ? `${res.paybackYr.toFixed(1)} yrs` : "No payback";
    document.getElementById("sim-kpi-savings").textContent =
      `Tanker offset: ₹${Math.round(Math.max(0, res.harvestedKl * sim.tankerPrice - 1200)).toLocaleString("en-IN")}/yr`;

    document.getElementById("cd-slope-tag").textContent = `RUNOFF C = ${cd.runoffCoeff.toFixed(3)}`;
    document.getElementById("cd-recharge").textContent = `${cd.rechargeMl.toFixed(2)} ML`;
    document.getElementById("cd-captured").textContent = `${cd.capturedPct.toFixed(1)}%`;
    document.getElementById("cd-rabi").textContent = `${cd.irrigableHaRabi.toFixed(2)} ha`;
    document.getElementById("cd-payback").textContent = Number.isFinite(cd.paybackYr) ? `${cd.paybackYr.toFixed(1)} yr` : "—";

    renderHydrograph(res.series, sim.tankKl);
    renderOptCurve(active.rainMm, demandLDay);
    renderCheckDamChart(cd.daily);
  }

  function renderHydrograph(series, tankKl) {
    const box = d3.select("#sim-hydrograph");
    box.selectAll("*").remove();
    const w = 780, h = 290, m = { t: 18, r: 46, b: 32, l: 46 };
    const svg = box.append("svg").attr("viewBox", `0 0 ${w} ${h}`);

    const x = d3.scaleLinear().domain([1, 365]).range([m.l, w - m.r]);
    const yTank = d3.scaleLinear().domain([0, Math.max(tankKl * 1.1, 2)]).range([h - m.b, m.t]);
    const maxRain = Math.max(40, d3.max(series, d => d.rainMm) || 40);
    const yRain = d3.scaleLinear().domain([0, maxRain * 1.15]).range([h - m.b, m.t]);

    svg.append("g").attr("transform", `translate(0,${h - m.b})`)
      .call(d3.axisBottom(x).tickValues([1, 60, 121, 152, 213, 274, 335, 365]).tickFormat(d => {
        const months = { 1: "Jan", 60: "Mar", 121: "May", 152: "Jun", 213: "Aug", 274: "Oct", 335: "Dec", 365: "End" };
        return months[d] || d;
      }))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "10px"));

    svg.append("g").attr("transform", `translate(${m.l},0)`)
      .call(d3.axisLeft(yTank).ticks(5))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "10px"));
    svg.append("g").attr("transform", `translate(${w - m.r},0)`)
      .call(d3.axisRight(yRain).ticks(4))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "10px"));

    svg.append("text").attr("x", m.l).attr("y", 11).style("font-size", "10px").style("fill", "#1A6B6D").text("Tank Volume (kL)");
    svg.append("text").attr("x", w - m.r).attr("y", 11).attr("text-anchor", "end").style("font-size", "10px").style("fill", "#445B7E").text("Rainfall (mm/d)");

    svg.selectAll(".rain-bar")
      .data(series.filter(d => d.rainMm > 0.2))
      .join("rect")
      .attr("x", d => x(d.day) - 0.8)
      .attr("width", 1.8)
      .attr("y", d => yRain(d.rainMm))
      .attr("height", d => (h - m.b) - yRain(d.rainMm))
      .attr("fill", "#445B7E")
      .attr("opacity", 0.45);

    const area = d3.area().x(d => x(d.day)).y0(h - m.b).y1(d => yTank(d.storageKl));
    const line = d3.line().x(d => x(d.day)).y(d => yTank(d.storageKl));
    svg.append("path").datum(series).attr("fill", "rgba(26,107,109,0.22)").attr("d", area);
    svg.append("path").datum(series).attr("fill", "none").attr("stroke", "#1A6B6D").attr("stroke-width", 2).attr("d", line);

    svg.append("line").attr("x1", m.l).attr("x2", w - m.r)
      .attr("y1", yTank(tankKl)).attr("y2", yTank(tankKl))
      .attr("stroke", "#C0553A").attr("stroke-dasharray", "4,3");
  }

  function renderOptCurve(rainMm, demandLDay) {
    const box = d3.select("#sim-opt-curve");
    box.selectAll("*").remove();

    const pts = TANK_SIZES.map(k => {
      const r = runRwhMassBalance(rainMm, sim.roofM2, k, demandLDay, sim.tankerPrice);
      return { kl: k, days: r.reliableDays, payback: Number.isFinite(r.paybackYr) ? Math.min(25, r.paybackYr) : 25 };
    });

    const w = 380, h = 210, m = { t: 16, r: 40, b: 30, l: 42 };
    const svg = box.append("svg").attr("viewBox", `0 0 ${w} ${h}`);
    const x = d3.scaleLinear().domain([2, 100]).range([m.l, w - m.r]);
    const yDays = d3.scaleLinear().domain([0, 365]).range([h - m.b, m.t]);
    const yPay = d3.scaleLinear().domain([0, 25]).range([h - m.b, m.t]);

    svg.append("g").attr("transform", `translate(0,${h - m.b})`).call(d3.axisBottom(x).tickValues(TANK_SIZES))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "9px"));
    svg.append("g").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(yDays).tickValues([0, 120, 240, 365]))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "9px"));
    svg.append("g").attr("transform", `translate(${w - m.r},0)`).call(d3.axisRight(yPay).ticks(4))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "9px"));

    const lDays = d3.line().x(p => x(p.kl)).y(p => yDays(p.days)).curve(d3.curveMonotoneX);
    const lPay = d3.line().x(p => x(p.kl)).y(p => yPay(p.payback)).curve(d3.curveMonotoneX);
    svg.append("path").datum(pts).attr("fill", "none").attr("stroke", "#1A6B6D").attr("stroke-width", 2.2).attr("d", lDays);
    svg.append("path").datum(pts).attr("fill", "none").attr("stroke", "#C0553A").attr("stroke-width", 1.8).attr("stroke-dasharray", "4,3").attr("d", lPay);

    svg.append("line").attr("x1", x(sim.tankKl)).attr("x2", x(sim.tankKl)).attr("y1", m.t).attr("y2", h - m.b)
      .attr("stroke", "#2A343B").attr("stroke-width", 1.2);
    svg.append("text").attr("x", m.l).attr("y", 11).style("font-size", "9.5px").style("fill", "#1A6B6D").text("Reliable Days");
    svg.append("text").attr("x", w - m.r).attr("y", 11).attr("text-anchor", "end").style("font-size", "9.5px").style("fill", "#C0553A").text("Payback (yrs)");
  }

  function renderCheckDamChart(daily) {
    const box = d3.select("#sim-checkdam-chart");
    box.selectAll("*").remove();
    const w = 380, h = 135, m = { t: 12, r: 12, b: 24, l: 42 };
    const svg = box.append("svg").attr("viewBox", `0 0 ${w} ${h}`);
    const x = d3.scaleLinear().domain([1, 365]).range([m.l, w - m.r]);
    const y = d3.scaleLinear().domain([0, 15000]).range([h - m.b, m.t]);

    svg.append("g").attr("transform", `translate(0,${h - m.b})`)
      .call(d3.axisBottom(x).tickValues([1, 152, 244, 365]).tickFormat(d => ({ 1: "Jan", 152: "Jun", 244: "Sep", 365: "Dec" }[d] || d)))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "9px"));
    svg.append("g").attr("transform", `translate(${m.l},0)`)
      .call(d3.axisLeft(y).tickValues([0, 7500, 15000]).tickFormat(v => (v / 1000) + "ML"))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "9px"));

    const area = d3.area().x(d => x(d.day)).y0(h - m.b).y1(d => y(d.storageM3));
    const line = d3.line().x(d => x(d.day)).y(d => y(d.storageM3));
    svg.append("path").datum(daily).attr("fill", "rgba(75,121,87,0.24)").attr("d", area);
    svg.append("path").datum(daily).attr("fill", "none").attr("stroke", "#4B7957").attr("stroke-width", 1.8).attr("d", line);
  }

  function esc(s) {
    return String(s || "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]));
  }

  document.addEventListener("DOMContentLoaded", init);
})();
