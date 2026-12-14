/* IndiaMonsoonWater — Machine-Synced Research Monograph Renderer */
(function () {
  "use strict";

  function num(v) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return null;
    return Number(v);
  }

  function fmt(v, dec = 1, signed = false) {
    const n = num(v);
    if (n === null) return "—";
    const s = n.toFixed(dec);
    return signed && n > 0 ? `+${s}` : s;
  }

  function esc(s) {
    return String(s || "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]));
  }

  async function init() {
    try {
      const resp = await fetch("data/paper_tables.json");
      if (!resp.ok) {
        throw new Error("paper_tables.json not found (run Stage 04: scripts/04_build_paper.py).");
      }
      const data = await resp.json();
      hydrateHeaderAndAbstract(data);
      renderProvenance(data);
      renderMacroTable(data);
      renderStateTable(data);
      renderTopWhiplash(data);
      renderTopPayback(data);
      renderGaps(data);
      renderFig1National(data);
      renderFig2Solutions(data);
      document.getElementById("paper-footer-status").textContent =
        `Synced from results/paper_metrics.json · ${data.meta?.generated_utc || ""}`;
    } catch (err) {
      const banner = document.getElementById("paper-alert");
      banner.hidden = false;
      banner.textContent = `Monograph data notice: ${err.message}`;
      document.getElementById("paper-footer-status").textContent = "Awaiting Stage 04 build";
    }
  }

  function hydrateHeaderAndAbstract(data) {
    const k = data.kpis || {};
    const nDist = k.total_districts ?? 641;
    const dualCount = k.dual_significant_whiplash_count ?? "—";
    const fdrR95 = k.fdr_1951_r95p_pos ?? "—";
    const nomR95 = k.nom_1951_r95p_pos ?? "—";
    const medPay = k.median_rwh_payback_yr;

    document.getElementById("pm-districts").textContent = String(nDist);
    document.getElementById("pm-fdr-count").textContent = `${dualCount} / ${nDist}`;
    document.getElementById("pm-payback").textContent = medPay != null ? `${Number(medPay).toFixed(1)} yr` : "—";
    document.getElementById("paper-gen-ts").textContent = data.meta?.generated_utc || "—";

    document.getElementById("pk-dual").textContent = `${dualCount} dual (${fdrR95} FDR R95p)`;
    document.getElementById("pk-dual-sub").textContent = `${nomR95} nominal p<0.05 R95p; ${k.fdr_1951_pet_pos ?? "—"} FDR PET rise`;
    document.getElementById("pk-shifts").textContent =
      `${fmt(k.mean_delta_r95p_pp, 2, true)} pp / ${fmt(k.mean_delta_cdd_days, 2, true)} d`;
    document.getElementById("pk-shifts-sub").textContent = "Mean ΔR95p share & ΔCDD_JJAS (1996–25 vs 1951–80)";
    document.getElementById("pk-pet").textContent = `${fmt(k.mean_delta_pet_pct, 2, true)}%`;
    document.getElementById("pk-pet-sub").textContent = `Modern PET: ${k.mean_pet_mod_mm != null ? Math.round(k.mean_pet_mod_mm) + " mm/yr" : "—"}`;
    document.getElementById("pk-rwh").textContent =
      k.mean_rwh_20kl_days != null ? `${Number(k.mean_rwh_20kl_days).toFixed(1)} d/yr` : "—";
    document.getElementById("pk-rwh-sub").textContent =
      `Median tanker payback ${medPay != null ? Number(medPay).toFixed(1) + " yr" : "—"} @ ₹150/kL`;

    if (data.abstract_html) {
      document.getElementById("paper-abstract-text").innerHTML = data.abstract_html;
    }
    if (data.findings_intro) {
      document.getElementById("paper-findings-intro").textContent = data.findings_intro;
    }
    if (data.repro_cmd) {
      document.getElementById("paper-repro-box").textContent = data.repro_cmd;
    }
  }

  function renderProvenance(data) {
    const tbody = document.querySelector("#tbl-provenance tbody");
    const rows = data.provenance || [];
    tbody.innerHTML = rows.map(r =>
      `<tr>
        <td><strong>${esc(r.layer)}</strong></td>
        <td>${esc(r.dataset)}</td>
        <td class="mono">${esc(r.span)}</td>
        <td>${esc(r.note)}</td>
      </tr>`
    ).join("");
  }

  function renderMacroTable(data) {
    const tbody = document.querySelector("#tbl-macro-regions tbody");
    const rows = data.macro_regions || [];
    tbody.innerHTML = rows.map(r =>
      `<tr>
        <td><strong>${esc(r.macro_region)}</strong></td>
        <td class="mono">${r.n_districts_total ?? "—"}</td>
        <td class="mono">${r.mean_annual_mm != null ? Math.round(r.mean_annual_mm) : "—"}</td>
        <td class="mono">${fmt(r.mean_delta_r95p_pp, 2, true)}</td>
        <td class="mono">${fmt(r.mean_delta_cdd_days, 2, true)}</td>
        <td class="mono">${fmt(r.mean_delta_pet_pct, 2, true)}</td>
        <td class="mono">${r.mean_p_minus_pet_mm != null ? Math.round(r.mean_p_minus_pet_mm) : "—"}</td>
        <td class="mono">${r.mean_rwh20_reliable_days_yr != null ? Number(r.mean_rwh20_reliable_days_yr).toFixed(1) : "—"}</td>
      </tr>`
    ).join("");
  }

  function renderStateTable(data) {
    const tbody = document.querySelector("#tbl-states tbody");
    const rows = data.states || [];
    tbody.innerHTML = rows.map(r => {
      const nonTap = r.mean_tapwater_pct != null ? (100 - Number(r.mean_tapwater_pct)) : null;
      return `<tr>
        <td><strong>${esc(r.state)}</strong></td>
        <td class="mono">${r.n_districts_total ?? "—"}</td>
        <td class="mono">${r.mean_annual_mm != null ? Math.round(r.mean_annual_mm) : "—"}</td>
        <td class="mono">${fmt(r.mean_delta_r95p_pp, 2, true)}</td>
        <td class="mono">${fmt(r.mean_delta_cdd_days, 2, true)}</td>
        <td class="mono">${fmt(r.mean_whiplash_index, 2, true)}</td>
        <td class="mono">${nonTap != null ? nonTap.toFixed(1) + "%" : "—"}</td>
        <td class="mono">${r.mean_rwh20_reliable_days_yr != null ? Number(r.mean_rwh20_reliable_days_yr).toFixed(1) : "—"}</td>
        <td class="mono">${r.mean_rwh20_payback_yr != null ? Number(r.mean_rwh20_payback_yr).toFixed(1) : "—"}</td>
      </tr>`;
    }).join("");
  }

  function renderTopWhiplash(data) {
    const tbody = document.querySelector("#tbl-top-whiplash tbody");
    const rows = data.top_whiplash || [];
    tbody.innerHTML = rows.map((r, i) => {
      const isDual = Boolean(r.dual_significant_whiplash);
      const q = num(r.r95p_fdr_q);
      const badge = isDual ? "Dual Sig." : (q != null && q < 0.10 ? "R95p q<0.10" : "Index Top");
      const cls = isDual ? "pill-terracotta" : (q != null && q < 0.10 ? "pill-ochre" : "pill-muted");
      return `<tr>
        <td class="mono">${i + 1}</td>
        <td><strong>${esc(r.district)}</strong></td>
        <td>${esc(r.state)}</td>
        <td class="mono">${fmt(r.whiplash_index, 3, true)}</td>
        <td class="mono">${fmt(r.delta_r95p_pp, 2, true)}</td>
        <td class="mono">${fmt(r.delta_cdd_days, 2, true)}</td>
        <td class="mono">${fmt(r.delta_pet_pct, 2, true)}%</td>
        <td class="mono">${r.gw_exposure_pct != null ? Number(r.gw_exposure_pct).toFixed(1) + "%" : "Unmatched"}</td>
        <td><span class="pill ${cls}">${badge}</span></td>
      </tr>`;
    }).join("");
  }

  function renderTopPayback(data) {
    const tbody = document.querySelector("#tbl-top-payback tbody");
    const rows = data.top_payback || [];
    tbody.innerHTML = rows.map((r, i) =>
      `<tr>
        <td class="mono">${i + 1}</td>
        <td><strong>${esc(r.district)}</strong></td>
        <td>${esc(r.state)}</td>
        <td class="mono">${r.rwh_optimal_tank_kl ?? "—"} kL</td>
        <td class="mono">${r.rwh20_reliable_days_yr != null ? Number(r.rwh20_reliable_days_yr).toFixed(1) : "—"}</td>
        <td class="mono">${r.rwh20_harvested_kl_yr != null ? Number(r.rwh20_harvested_kl_yr).toFixed(1) : "—"}</td>
        <td class="mono">₹${r.rwh20_lcoh_inr_kl != null ? Math.round(r.rwh20_lcoh_inr_kl) : "—"}</td>
        <td class="mono">${r.rwh20_payback_yr_tanker != null ? Number(r.rwh20_payback_yr_tanker).toFixed(1) + " yr" : "—"}</td>
        <td class="mono">${r.mar_recharge_ml != null ? Number(r.mar_recharge_ml).toFixed(1) : "—"}</td>
      </tr>`
    ).join("");
  }

  function renderGaps(data) {
    const ul = document.getElementById("paper-gaps-list");
    const items = data.data_gaps || [];
    ul.innerHTML = items.map(g => `<li>${esc(g)}</li>`).join("");
  }

  function renderFig1National(data) {
    const box = d3.select("#fig-national-series");
    box.selectAll("*").remove();
    const ns = data.national_series || {};
    const years = ns.years_rain || [];
    const rainVals = ns.annual_mm || [];
    if (!rainVals.length) return;

    const w = 780, h = 250, m = { t: 18, r: 20, b: 30, l: 50 };
    const svg = box.append("svg").attr("viewBox", `0 0 ${w} ${h}`);
    const pts = rainVals.map((v, i) => ({
      yr: Number(years[i] || (1901 + i)),
      rain: Number(v)
    }));
    const rolling = pts.map((p, i) => ({
      yr: p.yr,
      rain: d3.mean(pts.slice(Math.max(0, i - 9), i + 1), k => k.rain)
    }));

    const x = d3.scaleLinear().domain(d3.extent(pts, p => p.yr)).range([m.l, w - m.r]);
    const y = d3.scaleLinear().domain([d3.min(pts, p => p.rain) * 0.88, d3.max(pts, p => p.rain) * 1.06]).range([h - m.b, m.t]);

    svg.append("g").attr("transform", `translate(0,${h - m.b})`)
      .call(d3.axisBottom(x).tickFormat(d3.format("d")))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "10px"));
    svg.append("g").attr("transform", `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(5))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "10px"));

    svg.append("rect").attr("x", x(1951)).attr("width", x(1980) - x(1951)).attr("y", m.t).attr("height", h - m.t - m.b)
      .attr("fill", "rgba(26,107,109,0.08)");
    svg.append("rect").attr("x", x(1996)).attr("width", x(2025) - x(1996)).attr("y", m.t).attr("height", h - m.t - m.b)
      .attr("fill", "rgba(192,85,58,0.08)");

    const rawLine = d3.line().x(p => x(p.yr)).y(p => y(p.rain));
    const rollLine = d3.line().x(p => x(p.yr)).y(p => y(p.rain)).curve(d3.curveMonotoneX);
    svg.append("path").datum(pts).attr("fill", "none").attr("stroke", "#445B7E").attr("stroke-opacity", 0.4).attr("stroke-width", 1.2).attr("d", rawLine);
    svg.append("path").datum(rolling).attr("fill", "none").attr("stroke", "#1A6B6D").attr("stroke-width", 2.5).attr("d", rollLine);
  }

  function renderFig2Solutions(data) {
    const box = d3.select("#fig-solutions-econ");
    box.selectAll("*").remove();
    const regs = data.macro_regions || [];
    if (!regs.length) return;

    const w = 780, h = 240, m = { t: 18, r: 24, b: 48, l: 54 };
    const svg = box.append("svg").attr("viewBox", `0 0 ${w} ${h}`);
    const x = d3.scaleBand().domain(regs.map(r => r.macro_region)).range([m.l, w - m.r]).padding(0.28);
    const y = d3.scaleLinear().domain([0, 365]).range([h - m.b, m.t]);

    svg.append("g").attr("transform", `translate(0,${h - m.b})`)
      .call(d3.axisBottom(x))
      .call(g => g.selectAll("text").style("font-size", "9.5px"));
    svg.append("g").attr("transform", `translate(${m.l},0)`)
      .call(d3.axisLeft(y).tickValues([0, 90, 180, 270, 365]))
      .call(g => g.selectAll("text").style("font-family", "var(--font-mono)").style("font-size", "10px"));

    svg.selectAll("rect.sol-bar")
      .data(regs)
      .join("rect")
      .attr("class", "sol-bar")
      .attr("x", r => x(r.macro_region))
      .attr("width", x.bandwidth())
      .attr("y", r => y(Number(r.mean_rwh20_reliable_days_yr || 0)))
      .attr("height", r => (h - m.b) - y(Number(r.mean_rwh20_reliable_days_yr || 0)))
      .attr("fill", "#1A6B6D")
      .attr("rx", 4);

    svg.selectAll("text.sol-lbl")
      .data(regs)
      .join("text")
      .attr("class", "sol-lbl")
      .attr("x", r => x(r.macro_region) + x.bandwidth() / 2)
      .attr("y", r => y(Number(r.mean_rwh20_reliable_days_yr || 0)) - 6)
      .attr("text-anchor", "middle")
      .style("font-family", "var(--font-mono)").style("font-size", "10px")
      .text(r => `${Math.round(Number(r.mean_rwh20_reliable_days_yr || 0))} d`);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
