/* Standalone HBMS Single-Page Application (HTML + CSS + Vanilla JS) */
(function () {
  "use strict";

  const { esc, renderDonut, renderTrend } = window.Charts;
  const appEl = document.getElementById("app");
  const modalEl = document.getElementById("app-modal");
  const modalTitle = document.getElementById("modal-title");
  const modalBody = document.getElementById("modal-body");
  document.getElementById("modal-close-btn").addEventListener("click", () => modalEl.close());
  modalEl.addEventListener("click", (e) => { if (e.target === modalEl) modalEl.close(); });

  const state = {
    meta: null,
    user: null,
    flashes: [],
    route: "dashboard",
    routeParam: null,
  };

  function flash(message, type = "success") {
    const id = Date.now() + Math.random();
    state.flashes.push({ message, type, id });
    setTimeout(() => {
      state.flashes = state.flashes.filter((f) => f.id !== id);
      const stack = document.getElementById("flash-stack");
      if (stack) renderFlashes(stack);
    }, 5000);
  }

  function showFlashError(message) {
    flash(message, "danger");
    const stack = document.getElementById("flash-stack");
    if (stack) renderFlashes(stack);
  }

  function showModalError(message) {
    let errEl = modalBody.querySelector(".modal-error");
    if (!errEl) {
      errEl = document.createElement("div");
      errEl.className = "alert alert-danger modal-error";
      errEl.style.marginBottom = "12px";
      modalBody.prepend(errEl);
    }
    errEl.innerHTML = `<span>${esc(message)}</span>`;
  }

  async function withButtonLock(btn, fn) {
    if (btn && btn.disabled) return;
    if (btn) btn.disabled = true;
    try {
      await fn();
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function renderFlashes(container) {
    container.innerHTML = state.flashes
      .map(
        (f) => `<div class="alert alert-${esc(f.type)}" data-flash-id="${f.id}">
          <span>${esc(f.message)}</span>
          <button type="button" class="alert-close" data-dismiss>&times;</button>
        </div>`
      )
      .join("");
    container.querySelectorAll("[data-dismiss]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const el = btn.parentElement;
        const fid = Number(el.dataset.flashId);
        state.flashes = state.flashes.filter((f) => f.id !== fid);
        el.remove();
      })
    );
  }

  function openModal(title, html, onMount) {
    modalTitle.textContent = title;
    modalBody.innerHTML = html;
    if (typeof onMount === "function") onMount(modalBody);
    if (!modalEl.open) modalEl.showModal();
  }

  function closeModal() {
    if (modalEl.open) modalEl.close();
  }

  function optList(items, selected = "") {
    return (items || [])
      .map((it) => {
        const val = typeof it === "object" ? it.value : it;
        const label = typeof it === "object" ? it.label : it;
        return `<option value="${esc(val)}" ${String(val) === String(selected) ? "selected" : ""}>${esc(label)}</option>`;
      })
      .join("");
  }

  function shellHtml(title, subtitle, topbarActions, innerHtml) {
    const u = state.user;
    const m = state.meta;
    const navItems = [
      ["dashboard", "Bed Grid"],
      ["patients", "Patients"],
      ["appointments", "Appointments"],
      ["waitlist", "Triage Waitlist"],
      ["billing", "Billing"],
      ["equipment", "Equipment"],
      ["reports", "Reports & CSV"],
      ["handover", "Shift Handover"],
    ];
    if (u.role === "admin") {
      navItems.push(["audit", "Audit Log"]);
      navItems.push(["admin", "Admin Setup"]);
    }

    const navHtml = navItems
      .map(
        ([key, label]) =>
          `<a href="#/${key}" class="nav-link ${state.route === key || (key === "patients" && state.route === "patient-detail") ? "active" : ""}"><span>${esc(label)}</span></a>`
      )
      .join("");

    return `
      <div class="app-shell">
        <aside class="sidebar">
          <div class="brand">
            <div class="brand-mark">+</div>
            <div>
              <div class="brand-title">${esc(m.app_short_name)}</div>
              <div class="brand-sub">${esc(m.app_tagline)}</div>
            </div>
          </div>
          <nav class="nav-links">${navHtml}</nav>
          <div class="sidebar-footer">
            <div class="user-card">
              <div class="user-name">${esc(u.full_name)}</div>
              <span class="user-role">${esc(u.role)}</span>
            </div>
            <div style="display:flex; flex-direction:column; gap:6px;">
              <button type="button" id="change-pw-btn" class="btn btn-ghost btn-sm btn-block">Change Password</button>
              <button type="button" id="logout-btn" class="btn btn-ghost btn-sm btn-block">Sign Out</button>
            </div>
          </div>
        </aside>
        <div class="main-area">
          <header class="topbar">
            <div class="topbar-title">
              <h1>${esc(title)}</h1>
              <p>${esc(subtitle)}</p>
            </div>
            <div class="topbar-actions">${topbarActions || ""}</div>
          </header>
          <main class="content">
            <div id="flash-stack" class="flash-stack"></div>
            ${innerHtml}
          </main>
        </div>
      </div>`;
  }

  function wireShell() {
    const stack = document.getElementById("flash-stack");
    if (stack) renderFlashes(stack);
    const pwBtn = document.getElementById("change-pw-btn");
    if (pwBtn) {
      pwBtn.addEventListener("click", () => {
        openModal(
          "Change Password",
          `<form id="change-pw-form" style="display:flex; flex-direction:column; gap:12px;">
            <div class="form-group"><label>Current Password</label><input type="password" name="current_password" required autocomplete="current-password"></div>
            <div class="form-group"><label>New Password (min 8 characters)</label><input type="password" name="new_password" minlength="8" required autocomplete="new-password"></div>
            <div class="form-group"><label>Confirm New Password</label><input type="password" name="confirm_password" minlength="8" required autocomplete="new-password"></div>
            <div style="display:flex; justify-content:flex-end; gap:8px;">
              <button type="button" class="btn btn-secondary" id="cpw-cancel">Cancel</button>
              <button type="submit" class="btn btn-primary">Update Password</button>
            </div>
          </form>`,
          (root) => {
            root.querySelector("#cpw-cancel").addEventListener("click", closeModal);
            root.querySelector("#change-pw-form").addEventListener("submit", async (e) => {
              e.preventDefault();
              const fd = new FormData(e.target);
              if (fd.get("new_password") !== fd.get("confirm_password")) {
                return showModalError("New passwords do not match.");
              }
              const submitBtn = e.target.querySelector('button[type="submit"]');
              await withButtonLock(submitBtn, async () => {
                try {
                  const res = await API.post("/auth/change-password", {
                    current_password: fd.get("current_password"),
                    new_password: fd.get("new_password"),
                  });
                  closeModal();
                  flash(res.message, "success");
                  const s = document.getElementById("flash-stack");
                  if (s) renderFlashes(s);
                } catch (err) {
                  showModalError(err.message);
                }
              });
            });
          }
        );
      });
    }
    const outBtn = document.getElementById("logout-btn");
    if (outBtn) {
      outBtn.addEventListener("click", async () => {
        try { await API.post("/auth/logout"); } catch (_e) {}
        API.setToken("");
        state.user = null;
        flash("Signed out safely.", "info");
        renderLogin();
      });
    }
  }

  // -------------------------------------------------------------------------
  // Auth views
  // -------------------------------------------------------------------------
  function renderSetup() {
    const m = state.meta;
    appEl.innerHTML = `
      <div class="login-page">
        <div class="login-card">
          <div style="display:flex; align-items:center; gap:10px; margin-bottom:18px;">
            <div class="brand-mark">+</div>
            <div>
              <h1 style="margin:0; font-size:20px;">Initial Administrator Setup</h1>
              <p style="margin:0; font-size:12px; color:#64748b;">${esc(m.app_name)}</p>
            </div>
          </div>
          <div id="flash-stack" class="flash-stack"></div>
          <p style="margin-top:0; font-size:13px; color:#475569;">No accounts exist yet. Create your administrator account to get started.</p>
          <form id="setup-form" style="display:flex; flex-direction:column; gap:12px;">
            <div class="form-group"><label>Full Name</label><input type="text" name="full_name" required autofocus></div>
            <div class="form-group"><label>Username</label><input type="text" name="username" required></div>
            <div class="form-group"><label>Password (min 8 characters)</label><input type="password" name="password" minlength="8" required></div>
            <div class="form-group"><label>Confirm Password</label><input type="password" name="confirm_password" minlength="8" required></div>
            <button type="submit" class="btn btn-primary btn-block">Create Administrator Account</button>
          </form>
        </div>
      </div>`;
    renderFlashes(document.getElementById("flash-stack"));
    document.getElementById("setup-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = e.target.querySelector('button[type="submit"]');
      const fd = new FormData(e.target);
      if (fd.get("password") !== fd.get("confirm_password")) {
        return showFlashError("Passwords do not match.");
      }
      await withButtonLock(submitBtn, async () => {
        try {
          const res = await API.post("/setup", {
            full_name: fd.get("full_name"),
            username: fd.get("username"),
            password: fd.get("password"),
          });
          API.setToken(res.token);
          state.user = res.user;
          state.meta.needs_setup = false;
          flash("Administrator account created.", "success");
          navigate("dashboard");
        } catch (err) {
          showFlashError(err.message);
        }
      });
    });
  }

  function renderLogin() {
    const m = state.meta;
    appEl.innerHTML = `
      <div class="login-page">
        <div class="login-card">
          <div style="display:flex; align-items:center; gap:10px; margin-bottom:20px;">
            <div class="brand-mark">+</div>
            <div>
              <h1 style="margin:0; font-size:20px;">${esc(m.app_short_name)}</h1>
              <p style="margin:0; font-size:12px; color:#64748b;">${esc(m.app_name)}</p>
            </div>
          </div>
          <div id="flash-stack" class="flash-stack"></div>
          <form id="login-form" style="display:flex; flex-direction:column; gap:12px;">
            <div class="form-group"><label>Username</label><input type="text" name="username" required autofocus></div>
            <div class="form-group"><label>Password</label><input type="password" name="password" required></div>
            <button type="submit" class="btn btn-primary btn-block" style="margin-top:4px;">Sign In</button>
          </form>
        </div>
      </div>`;
    renderFlashes(document.getElementById("flash-stack"));
    document.getElementById("login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = e.target.querySelector('button[type="submit"]');
      const fd = new FormData(e.target);
      await withButtonLock(submitBtn, async () => {
        try {
          const res = await API.post("/auth/login", {
            username: fd.get("username"),
            password: fd.get("password"),
          });
          API.setToken(res.token);
          state.user = res.user;
          flash(`Welcome back, ${res.user.full_name}.`, "success");
          navigate("dashboard");
        } catch (err) {
          showFlashError(err.message);
        }
      });
    });
  }

  // -------------------------------------------------------------------------
  // Dashboard
  // -------------------------------------------------------------------------
  async function viewDashboard() {
    const data = await API.get("/dashboard");
    const c = data.counts;
    const wardBars = data.wards_grouped
      .map(
        (g) => `
      <div class="ward-chart-row">
        <div><strong>${esc(g.ward.code)}</strong><div class="card-sub">${g.total} beds</div></div>
        <div class="stacked-bar" title="${esc(g.ward.name)}: ${g.occupied} occ, ${g.available} avail, ${g.cleaning} clean, ${g.other} other">
          <div class="stacked-seg occupied" style="width:${g.occ_pct}%;"></div>
          <div class="stacked-seg available" style="width:${g.avail_pct}%;"></div>
          <div class="stacked-seg cleaning" style="width:${g.clean_pct}%;"></div>
          <div class="stacked-seg other" style="width:${g.other_pct}%;"></div>
        </div>
        <div style="text-align:right; font-size:12px;"><strong>${g.occ_pct}%</strong><div class="card-sub">${g.available} open</div></div>
      </div>`
      )
      .join("") || `<div class="empty-state">No wards yet. ${state.user.role === "admin" ? `<a href="#/admin">Open Admin Setup &rarr;</a>` : ""}</div>`;

    const wardSections = data.wards_grouped
      .map((g) => {
        const cards = g.beds
          .map(
            (b) => `
          <button type="button" class="bed-card status-${esc(b.status)}"
            data-bed-id="${b.id}" data-status="${esc(b.status)}" data-type="${esc(b.bed_type)}"
            data-search="${esc(`${b.bed_code} ${b.ward_name} ${b.bed_type} ${b.patient_name || ""} ${b.mrn || ""} ${b.diagnosis || ""}`)}">
            <div class="bed-top">
              <span class="bed-code">${esc(b.bed_code)}</span>
              <span class="bed-type-pill">${esc(b.bed_type)}</span>
            </div>
            <div class="bed-status-label">
              ${esc(b.status)}
              ${b.status === "occupied" && b.priority ? `<span class="badge badge-${esc(b.priority)}" style="margin-left:4px;">${esc(b.priority)}</span>` : ""}
            </div>
            ${
              b.status === "occupied"
                ? `<div class="bed-patient">${esc(b.patient_name)}</div><div class="bed-sub">${esc(b.mrn)} &bull; ${esc(b.diagnosis)}</div>`
                : `<div class="bed-patient" style="color:#64748b; font-weight:500;">${esc(b.notes || "No active patient")}</div><div class="bed-sub">Updated ${esc((b.updated_at || "").slice(0, 16))}</div>`
            }
          </button>`
          )
          .join("");
        return `
          <section class="ward-section" data-ward-code="${esc(g.ward.code)}">
            <div class="ward-header">
              <div class="ward-title">
                <span class="ward-code">${esc(g.ward.code)}</span>
                <div><div class="ward-name">${esc(g.ward.name)}</div><div class="ward-meta">${esc(g.ward.floor)} &bull; ${esc(g.ward.description)}</div></div>
              </div>
              <div class="ward-meta"><strong>${g.available}</strong> available &bull; <strong>${g.occupied}</strong> occupied &bull; ${g.total} total</div>
            </div>
            <div class="bed-grid">${cards}</div>
          </section>`;
      })
      .join("");

    const body = `
      <div class="kpi-grid">
        <div class="kpi-card primary"><div class="kpi-label">Occupancy Rate</div><div class="kpi-value">${data.occupancy_pct}%</div><div class="kpi-foot">${c.occupied} of ${c.total} beds</div></div>
        <div class="kpi-card available"><div class="kpi-label">Available</div><div class="kpi-value">${c.available}</div><div class="kpi-foot">Ready for admission</div></div>
        <div class="kpi-card occupied"><div class="kpi-label">Occupied</div><div class="kpi-value">${c.occupied}</div><div class="kpi-foot">Active inpatients</div></div>
        <div class="kpi-card cleaning"><div class="kpi-label">Cleaning</div><div class="kpi-value">${c.cleaning}</div><div class="kpi-foot">Pending turnaround</div></div>
        <div class="kpi-card reserved"><div class="kpi-label">Reserved</div><div class="kpi-value">${c.reserved}</div><div class="kpi-foot">Held beds</div></div>
        <div class="kpi-card maintenance"><div class="kpi-label">Maintenance</div><div class="kpi-value">${c.maintenance}</div><div class="kpi-foot">Out of service</div></div>
        <a href="#/waitlist" class="kpi-card" style="text-decoration:none; color:inherit;"><div class="kpi-label">Waitlist Queue</div><div class="kpi-value">${data.waitlist_count}</div><div class="kpi-foot">View triage queue &rarr;</div></a>
      </div>

      <div class="charts-grid">
        <div class="card" style="margin-bottom:0;">
          <div class="card-header" style="margin-bottom:10px;"><h2 class="card-title">Bed Status Distribution</h2><span class="card-sub">${c.total} total beds</span></div>
          ${renderDonut(data.donut_segments, data.occupancy_pct)}
        </div>
        <div class="card" style="margin-bottom:0;">
          <div class="card-header" style="margin-bottom:10px;"><h2 class="card-title">Ward Capacity Overview</h2><span class="card-sub">Occupied / Available / Cleaning / Other</span></div>
          ${wardBars}
        </div>
      </div>

      <div class="filter-bar">
        <div class="chip-group">
          <button type="button" class="chip active" data-status-chip="all">All (${c.total})</button>
          <button type="button" class="chip" data-status-chip="available">Available (${c.available})</button>
          <button type="button" class="chip" data-status-chip="occupied">Occupied (${c.occupied})</button>
          <button type="button" class="chip" data-status-chip="cleaning">Cleaning (${c.cleaning})</button>
          <button type="button" class="chip" data-status-chip="reserved">Reserved (${c.reserved})</button>
          <button type="button" class="chip" data-status-chip="maintenance">Maintenance (${c.maintenance})</button>
        </div>
        <div class="search-controls">
          <select id="ward-filter" class="inline-input" style="min-width:140px;">
            <option value="all">All Wards</option>
            ${data.wards.map((w) => `<option value="${esc(w.code)}">${esc(w.code)} — ${esc(w.name)}</option>`).join("")}
          </select>
          <select id="type-filter" class="inline-input" style="min-width:130px;">
            <option value="all">All Bed Types</option>
            ${optList(state.meta.constants.bed_types)}
          </select>
          <input type="search" id="bed-search" class="inline-input" placeholder="Search bed, patient, MRN...">
        </div>
      </div>
      ${wardSections}`;

    appEl.innerHTML = shellHtml(
      "Live Bed Grid",
      `Real-time occupancy, turnover, and patient placement across ${data.wards.length} wards`,
      `<button type="button" class="btn btn-primary" id="open-admit-btn">+ Admit Patient</button>`,
      body
    );
    wireShell();

    // Filtering
    let activeStatus = "all";
    const applyFilters = () => {
      const q = document.getElementById("bed-search").value.trim().toLowerCase();
      const ward = document.getElementById("ward-filter").value;
      const btype = document.getElementById("type-filter").value;
      document.querySelectorAll(".ward-section").forEach((sec) => {
        const wCode = sec.dataset.wardCode;
        let visible = 0;
        sec.querySelectorAll(".bed-card").forEach((card) => {
          const ok =
            (ward === "all" || wCode === ward) &&
            (activeStatus === "all" || card.dataset.status === activeStatus) &&
            (btype === "all" || card.dataset.type === btype) &&
            (!q || card.dataset.search.toLowerCase().includes(q));
          card.style.display = ok ? "" : "none";
          if (ok) visible++;
        });
        sec.style.display = (ward === "all" || wCode === ward) && visible > 0 ? "" : "none";
      });
    };
    document.querySelectorAll("[data-status-chip]").forEach((ch) =>
      ch.addEventListener("click", () => {
        document.querySelectorAll("[data-status-chip]").forEach((x) => x.classList.remove("active"));
        ch.classList.add("active");
        activeStatus = ch.dataset.statusChip;
        applyFilters();
      })
    );
    ["bed-search", "ward-filter", "type-filter"].forEach((id) =>
      document.getElementById(id).addEventListener(id === "bed-search" ? "input" : "change", applyFilters)
    );

    const doctorOpts = (data.doctors || []).map((d) => `<option value="${esc(d.full_name)}"></option>`).join("");

    // Admit modal
    document.getElementById("open-admit-btn").addEventListener("click", () => {
      const bedOpts = data.available_beds.map((b) => `<option value="${b.id}">${esc(b.bed_code)} (${esc(b.ward_code)} • ${esc((b.bed_type || "").toUpperCase())})</option>`).join("");
      const patOpts = data.patients.map((p) => `<option value="${p.id}">${esc(p.full_name)} (${esc(p.mrn)}, ${p.age}${esc((p.gender || "O")[0])})</option>`).join("");
      openModal(
        "Admit Patient to Bed",
        `<form id="admit-form">
          <div class="form-grid">
            <div class="form-group full"><label>Select Available Bed</label><select name="bed_id" required><option value="">-- Choose bed --</option>${bedOpts}</select></div>
            <div class="form-group full"><label>Patient</label><select name="patient_id" id="admit-pat-sel"><option value="">+ Register new patient below</option>${patOpts}</select></div>
          </div>
          <div id="admit-new-pat" class="form-grid" style="margin-top:10px; padding:12px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px;">
            <div class="form-group full"><label>New Patient Full Name</label><input type="text" name="new_patient_name"></div>
            <div class="form-group"><label>Age</label><input type="number" name="new_patient_age" min="0" max="130" value="30"></div>
            <div class="form-group"><label>Gender</label><select name="new_patient_gender">${optList(state.meta.constants.genders)}</select></div>
            <div class="form-group full"><label>Phone</label><input type="text" name="new_patient_phone"></div>
          </div>
          <div class="form-grid" style="margin-top:12px;">
            <div class="form-group full"><label>Diagnosis</label><input type="text" name="diagnosis" required></div>
            <div class="form-group"><label>Attending Doctor</label><input type="text" name="attending_doctor" list="doctor-suggestions" required></div>
            <div class="form-group"><label>Priority</label><select name="priority">${optList(state.meta.constants.priorities)}</select></div>
          </div>
          <datalist id="doctor-suggestions">${doctorOpts}</datalist>
          <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:16px;">
            <button type="button" class="btn btn-secondary" id="m-cancel">Cancel</button>
            <button type="submit" class="btn btn-primary">Confirm Admission</button>
          </div>
        </form>`,
        (root) => {
          const sel = root.querySelector("#admit-pat-sel");
          const box = root.querySelector("#admit-new-pat");
          sel.addEventListener("change", () => (box.style.display = sel.value === "" ? "grid" : "none"));
          root.querySelector("#m-cancel").addEventListener("click", closeModal);
          root.querySelector("#admit-form").addEventListener("submit", async (e) => {
            e.preventDefault();
            const submitBtn = e.target.querySelector('button[type="submit"]');
            const fd = new FormData(e.target);
            await withButtonLock(submitBtn, async () => {
              try {
                const res = await API.post("/admissions", {
                  bed_id: Number(fd.get("bed_id")),
                  patient_id: fd.get("patient_id") ? Number(fd.get("patient_id")) : null,
                  new_patient_name: fd.get("new_patient_name"),
                  new_patient_age: fd.get("new_patient_age") !== "" ? Number(fd.get("new_patient_age")) : 0,
                  new_patient_gender: fd.get("new_patient_gender"),
                  new_patient_phone: fd.get("new_patient_phone"),
                  diagnosis: fd.get("diagnosis"),
                  attending_doctor: fd.get("attending_doctor"),
                  priority: fd.get("priority"),
                });
                closeModal();
                flash(res.message);
                viewDashboard();
              } catch (err) {
                showModalError(err.message);
              }
            });
          });
        }
      );
    });

    // Bed card modal
    const bedById = Object.fromEntries(data.beds.map((b) => [String(b.id), b]));
    document.querySelectorAll(".bed-card").forEach((card) =>
      card.addEventListener("click", () => {
        const b = bedById[card.dataset.bedId];
        const canClinical = ["admin", "doctor", "nurse"].includes(state.user.role);
        let actions = "";
        if (b.status === "occupied") {
          actions += `<hr class="divider"><h4 style="margin:0 0 8px;">Current Inpatient</h4>
            <dl class="detail-kv">
              <dt>Patient</dt><dd><a href="#/patients/${b.patient_id}" id="m-pat-link">${esc(b.patient_name)} (${esc(b.mrn)})</a></dd>
              <dt>Diagnosis</dt><dd>${esc(b.diagnosis)}</dd>
              <dt>Doctor</dt><dd>${esc(b.attending_doctor)}</dd>
              <dt>Priority</dt><dd><span class="badge badge-${esc(b.priority)}">${esc(b.priority)}</span></dd>
              <dt>Admitted</dt><dd>${esc((b.admitted_at || "").slice(0, 16))}</dd>
            </dl>`;
          if (canClinical) {
            const targetOpts = data.available_beds
              .filter((x) => x.status === "available")
              .map((x) => `<option value="${x.id}">${esc(x.bed_code)} (${esc(x.ward_code)})</option>`)
              .join("");
            actions += `<hr class="divider">
              <form id="trf-form" style="margin-bottom:12px;">
                <div class="form-grid">
                  <div class="form-group"><label>Transfer to Bed</label><select name="target_bed_id" required><option value="">-- Select --</option>${targetOpts}</select></div>
                  <div class="form-group"><label>Note</label><input type="text" name="reason"></div>
                </div>
                <button type="submit" class="btn btn-secondary btn-sm" style="margin-top:8px;">Transfer Patient</button>
              </form>
              <hr class="divider">
              <form id="dis-form">
                <div class="form-group"><label>Discharge Notes (moves bed to Cleaning)</label><input type="text" name="discharge_notes"></div>
                <button type="submit" class="btn btn-danger btn-sm" style="margin-top:8px;">Discharge Patient</button>
              </form>`;
          }
        } else if (canClinical) {
          actions += `<hr class="divider">
            <form id="status-form">
              <div class="form-grid">
                <div class="form-group"><label>New Status</label><select name="status">${optList(state.meta.constants.manual_bed_statuses, b.status)}</select></div>
                <div class="form-group"><label>Note</label><input type="text" name="notes" value="${esc(b.notes || "")}"></div>
              </div>
              <button type="submit" class="btn btn-primary btn-sm" style="margin-top:8px;">Save Status</button>
            </form>`;
        }

        openModal(
          `${b.bed_code} — ${b.ward_name}`,
          `<dl class="detail-kv">
            <dt>Status</dt><dd><span class="badge badge-${esc(b.status)}">${esc(b.status)}</span></dd>
            <dt>Bed Type</dt><dd>${esc((b.bed_type || "").toUpperCase())}</dd>
            <dt>Notes</dt><dd>${esc(b.notes || "No notes")}</dd>
          </dl>${actions}`,
          (root) => {
            const pl = root.querySelector("#m-pat-link");
            if (pl) pl.addEventListener("click", closeModal);
            const trf = root.querySelector("#trf-form");
            if (trf) trf.addEventListener("submit", async (e) => {
              e.preventDefault();
              const submitBtn = trf.querySelector('button[type="submit"]');
              const fd = new FormData(trf);
              await withButtonLock(submitBtn, async () => {
                try {
                  const res = await API.post(`/admissions/${b.admission_id}/transfer`, { target_bed_id: Number(fd.get("target_bed_id")), reason: fd.get("reason") });
                  closeModal(); flash(res.message); viewDashboard();
                } catch (err) { showModalError(err.message); }
              });
            });
            const dis = root.querySelector("#dis-form");
            if (dis) dis.addEventListener("submit", async (e) => {
              e.preventDefault();
              const submitBtn = dis.querySelector('button[type="submit"]');
              const fd = new FormData(dis);
              await withButtonLock(submitBtn, async () => {
                try {
                  const res = await API.post(`/admissions/${b.admission_id}/discharge`, { discharge_notes: fd.get("discharge_notes") });
                  closeModal(); flash(res.message); viewDashboard();
                } catch (err) { showModalError(err.message); }
              });
            });
            const sf = root.querySelector("#status-form");
            if (sf) sf.addEventListener("submit", async (e) => {
              e.preventDefault();
              const submitBtn = sf.querySelector('button[type="submit"]');
              const fd = new FormData(sf);
              await withButtonLock(submitBtn, async () => {
                try {
                  const res = await API.patch(`/beds/${b.id}/status`, { status: fd.get("status"), notes: fd.get("notes") });
                  closeModal(); flash(res.message); viewDashboard();
                } catch (err) { showModalError(err.message); }
              });
            });
          }
        );
      })
    );
  }

  // -------------------------------------------------------------------------
  // Patients
  // -------------------------------------------------------------------------
  async function viewPatients(query = "") {
    const data = await API.get(`/patients${query ? `?q=${encodeURIComponent(query)}` : ""}`);
    const rows = data.patients
      .map(
        (p) => `<tr>
        <td><code>${esc(p.mrn)}</code></td>
        <td><strong>${esc(p.full_name)}</strong></td>
        <td>${p.age} / ${esc(p.gender)}</td>
        <td>${esc(p.blood_group)}</td>
        <td>${esc(p.phone || "-")}</td>
        <td>${p.allergies && p.allergies !== "None" ? `<span class="badge badge-urgent">${esc(p.allergies)}</span>` : `<span class="card-sub">None</span>`}</td>
        <td>${p.active_bed ? `<span class="badge badge-occupied">${esc(p.active_bed)}</span>` : `<span class="card-sub">Not admitted</span>`}</td>
        <td><a href="#/patients/${p.id}" class="btn btn-secondary btn-sm">View Profile</a></td>
      </tr>`
      )
      .join("") || `<tr><td colspan="8" class="empty-state">No patients found.</td></tr>`;

    appEl.innerHTML = shellHtml(
      "Patient Directory",
      "Register patients, review active bed assignments, and access admission history",
      `<button type="button" class="btn btn-primary" id="reg-pat-btn">+ Register Patient</button>`,
      `<div class="card">
        <div class="card-header">
          <h2 class="card-title">Registered Patients (${data.patients.length})</h2>
          <form id="pat-search-form" style="display:flex; gap:8px;">
            <input type="search" name="q" value="${esc(query)}" class="inline-input" placeholder="Search name, MRN, phone...">
            <button type="submit" class="btn btn-secondary btn-sm">Search</button>
          </form>
        </div>
        <div class="table-wrap"><table><thead><tr><th>MRN</th><th>Patient</th><th>Age / Sex</th><th>Blood</th><th>Phone</th><th>Allergies</th><th>Current Bed</th><th>Action</th></tr></thead><tbody>${rows}</tbody></table></div>
      </div>`
    );
    wireShell();
    document.getElementById("pat-search-form").addEventListener("submit", (e) => {
      e.preventDefault();
      viewPatients(String(new FormData(e.target).get("q") || "").trim());
    });
    document.getElementById("reg-pat-btn").addEventListener("click", () => {
      openModal(
        "Register New Patient",
        `<form id="reg-pat-form" class="form-grid">
          <div class="form-group full"><label>Full Name</label><input type="text" name="full_name" required></div>
          <div class="form-group"><label>Age</label><input type="number" name="age" min="0" max="130" required></div>
          <div class="form-group"><label>Gender</label><select name="gender">${optList(state.meta.constants.genders)}</select></div>
          <div class="form-group"><label>Phone</label><input type="text" name="phone"></div>
          <div class="form-group"><label>Blood Group</label><select name="blood_group">${optList(state.meta.constants.blood_groups)}</select></div>
          <div class="form-group full"><label>Emergency Contact</label><input type="text" name="emergency_contact"></div>
          <div class="form-group full"><label>Allergies</label><input type="text" name="allergies" placeholder="None"></div>
          <div class="form-group full" style="display:flex; flex-direction:row; justify-content:flex-end; gap:8px;">
            <button type="button" class="btn btn-secondary" id="p-cancel">Cancel</button>
            <button type="submit" class="btn btn-primary">Register</button>
          </div>
        </form>`,
        (root) => {
          root.querySelector("#p-cancel").addEventListener("click", closeModal);
          root.querySelector("#reg-pat-form").addEventListener("submit", async (e) => {
            e.preventDefault();
            const submitBtn = e.target.querySelector('button[type="submit"]');
            const obj = Object.fromEntries(new FormData(e.target).entries());
            await withButtonLock(submitBtn, async () => {
              try {
                const res = await API.post("/patients", obj);
                closeModal(); flash(res.message); viewPatients();
              } catch (err) { showModalError(err.message); }
            });
          });
        }
      );
    });
  }

  function prdCtx() {
    return { appEl, state, shellHtml, wireShell, openModal, closeModal, optList, flash, showModalError, showFlashError, withButtonLock };
  }

  async function viewPatientDetail(id) {
    const data = await API.get(`/patients/${id}`);
    const p = data.patient;
    const histRows = data.history
      .map(
        (h) => `<tr>
        <td><strong>${esc(h.bed_code)}</strong> <span class="card-sub">(${esc(h.ward_code)})</span></td>
        <td>${esc(h.diagnosis)}</td><td>${esc(h.attending_doctor)}</td>
        <td><span class="badge badge-${esc(h.priority)}">${esc(h.priority)}</span></td>
        <td><span class="badge badge-${esc(h.status)}">${esc(h.status)}</span></td>
        <td>${esc((h.admitted_at || "").slice(0, 16))}</td>
        <td>${esc((h.discharged_at || "-").slice(0, 16))}</td>
        <td style="white-space:nowrap;"><button type="button" class="btn btn-secondary btn-sm" data-ds-id="${h.id}">Summary</button></td>
      </tr>`
      )
      .join("") || `<tr><td colspan="8" class="empty-state">No admissions recorded yet.</td></tr>`;

    appEl.innerHTML = shellHtml(
      p.full_name,
      `${p.mrn} • ${p.age} yrs • ${p.gender} • Blood Group ${p.blood_group}`,
      `<a href="#/patients" class="btn btn-secondary">&larr; Back to Patients</a>`,
      `<div class="card"><h2 class="card-title" style="margin-bottom:12px;">Demographics</h2>
        <dl class="detail-kv"><dt>MRN</dt><dd><code>${esc(p.mrn)}</code></dd><dt>Phone</dt><dd>${esc(p.phone || "-")}</dd><dt>Emergency</dt><dd>${esc(p.emergency_contact || "-")}</dd><dt>Allergies</dt><dd>${esc(p.allergies)}</dd></dl></div>
      <div id="patient-ehr-panel"></div>
      <div class="card"><h2 class="card-title" style="margin-bottom:12px;">Admission &amp; Transfer History</h2>
        <div class="table-wrap"><table><thead><tr><th>Bed</th><th>Diagnosis</th><th>Doctor</th><th>Priority</th><th>Status</th><th>Admitted</th><th>Ended</th><th>Discharge</th></tr></thead><tbody>${histRows}</tbody></table></div></div>`
    );
    wireShell();
    document.querySelectorAll("[data-ds-id]").forEach((btn) =>
      btn.addEventListener("click", () => window.PRDViews.openDischargeSummary(btn.dataset.dsId, prdCtx()))
    );
    const ehrEl = document.getElementById("patient-ehr-panel");
    if (ehrEl && window.PRDViews) {
      await window.PRDViews.mountPatientEhr(id, ehrEl, prdCtx());
    }
  }

  // -------------------------------------------------------------------------
  // Waitlist
  // -------------------------------------------------------------------------
  async function viewWaitlist() {
    const data = await API.get("/waitlist");
    const qRows = data.queue
      .map(
        (it) => `<tr>
        <td><span class="badge badge-${esc(it.priority)}">${esc(it.priority)}</span></td>
        <td><a href="#/patients/${it.patient_id}"><strong>${esc(it.full_name)}</strong></a><div class="card-sub">${esc(it.mrn)}</div></td>
        <td>${it.age} / ${esc((it.gender || "O")[0])}</td>
        <td>${esc(it.ward_code || "Any")}</td>
        <td><span class="bed-type-pill">${esc(it.required_bed_type)}</span></td>
        <td>${esc(it.reason)}</td>
        <td>${esc((it.created_at || "").slice(0, 16))}</td>
        <td style="white-space:nowrap;">
          <button type="button" class="btn btn-primary btn-sm" data-assign="${it.id}" data-name="${esc(it.full_name)}">Assign Bed</button>
          <button type="button" class="btn btn-secondary btn-sm" data-cancel="${it.id}">Cancel</button>
        </td>
      </tr>`
      )
      .join("") || `<tr><td colspan="8" class="empty-state">No patients waiting.</td></tr>`;

    appEl.innerHTML = shellHtml(
      "Emergency Triage Waitlist",
      "Priority-ordered queue with one-click bed assignment",
      `<button type="button" class="btn btn-primary" id="wl-add-btn">+ Add to Waitlist</button>`,
      `<div class="card"><div class="card-header"><h2 class="card-title">Waiting Queue (${data.queue.length})</h2><span class="card-sub">${data.available_beds.length} bed(s) open</span></div>
        <div class="table-wrap"><table><thead><tr><th>Priority</th><th>Patient</th><th>Age/Sex</th><th>Ward</th><th>Bed Type</th><th>Reason</th><th>Queued</th><th>Action</th></tr></thead><tbody>${qRows}</tbody></table></div></div>`
    );
    wireShell();

    document.getElementById("wl-add-btn").addEventListener("click", () => {
      const pOpts = data.patients.map((p) => `<option value="${p.id}">${esc(p.full_name)} (${esc(p.mrn)})</option>`).join("");
      const wOpts = data.wards.map((w) => `<option value="${w.id}">${esc(w.code)} — ${esc(w.name)}</option>`).join("");
      openModal(
        "Add Patient to Waitlist",
        `<form id="wl-form" class="form-grid">
          <div class="form-group full"><label>Patient</label><select name="patient_id"><option value="">-- Select or enter new below --</option>${pOpts}</select></div>
          <div class="form-group full"><label>Or New Patient Name</label><input type="text" name="new_patient_name"></div>
          <div class="form-group"><label>Preferred Ward</label><select name="preferred_ward_id"><option value="">Any Ward</option>${wOpts}</select></div>
          <div class="form-group"><label>Bed Type</label><select name="required_bed_type">${optList(state.meta.constants.bed_types)}</select></div>
          <div class="form-group"><label>Priority</label><select name="priority">${optList(state.meta.constants.priorities)}</select></div>
          <div class="form-group full"><label>Clinical Reason</label><textarea name="reason" rows="2" required></textarea></div>
          <div class="form-group full"><button type="submit" class="btn btn-primary">Queue Patient</button></div>
        </form>`,
        (root) =>
          root.querySelector("#wl-form").addEventListener("submit", async (e) => {
            e.preventDefault();
            const submitBtn = e.target.querySelector('button[type="submit"]');
            const fd = new FormData(e.target);
            await withButtonLock(submitBtn, async () => {
              try {
                const res = await API.post("/waitlist", {
                  patient_id: fd.get("patient_id") ? Number(fd.get("patient_id")) : null,
                  new_patient_name: fd.get("new_patient_name"),
                  preferred_ward_id: fd.get("preferred_ward_id") ? Number(fd.get("preferred_ward_id")) : null,
                  required_bed_type: fd.get("required_bed_type"),
                  priority: fd.get("priority"),
                  reason: fd.get("reason"),
                });
                closeModal(); flash(res.message); viewWaitlist();
              } catch (err) { showModalError(err.message); }
            });
          })
      );
    });

    const wlDoctorOpts = (data.doctors || []).map((d) => `<option value="${esc(d.full_name)}"></option>`).join("");
    document.querySelectorAll("[data-assign]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const bOpts = data.available_beds.map((b) => `<option value="${b.id}">${esc(b.bed_code)} (${esc(b.ward_code)})</option>`).join("");
        openModal(
          `Assign Bed — ${btn.dataset.name}`,
          `<form id="wl-assign-form" style="display:flex; flex-direction:column; gap:12px;">
            <div class="form-group"><label>Select Bed</label><select name="bed_id" required><option value="">-- Choose --</option>${bOpts}</select></div>
            <div class="form-group"><label>Attending Doctor</label><input type="text" name="attending_doctor" list="doctor-suggestions" required></div>
            <datalist id="doctor-suggestions">${wlDoctorOpts}</datalist>
            <button type="submit" class="btn btn-primary">Confirm Assignment</button>
          </form>`,
          (root) =>
            root.querySelector("#wl-assign-form").addEventListener("submit", async (e) => {
              e.preventDefault();
              const submitBtn = e.target.querySelector('button[type="submit"]');
              const fd = new FormData(e.target);
              await withButtonLock(submitBtn, async () => {
                try {
                  const res = await API.post(`/waitlist/${btn.dataset.assign}/assign`, { bed_id: Number(fd.get("bed_id")), attending_doctor: fd.get("attending_doctor") });
                  closeModal(); flash(res.message); viewWaitlist();
                } catch (err) { showModalError(err.message); }
              });
            })
        );
      })
    );

    document.querySelectorAll("[data-cancel]").forEach((btn) =>
      btn.addEventListener("click", () =>
        withButtonLock(btn, async () => {
          try {
            const res = await API.post(`/waitlist/${btn.dataset.cancel}/cancel`);
            flash(res.message, "info"); viewWaitlist();
          } catch (err) { showFlashError(err.message); }
        })
      )
    );
  }

  // -------------------------------------------------------------------------
  // Reports
  // -------------------------------------------------------------------------
  async function viewReports() {
    const data = await API.get("/reports");
    const wRows = data.ward_stats
      .map(
        (w) => `<tr>
        <td><strong>${esc(w.code)}</strong> — ${esc(w.name)}</td><td>${esc(w.floor)}</td>
        <td>${w.total_beds}</td><td>${w.occupied}</td><td>${w.available}</td><td>${w.cleaning}</td><td>${w.reserved}</td><td>${w.maintenance}</td>
        <td><div style="display:flex; align-items:center; gap:8px;"><div class="bar-track"><div class="bar-fill ${w.occupancy_pct >= 80 ? "high" : w.occupancy_pct >= 50 ? "mid" : "low"}" style="width:${w.occupancy_pct}%;"></div></div><strong>${w.occupancy_pct}%</strong></div></td>
      </tr>`
      )
      .join("");
    const btRows = data.bed_types.map((bt) => `<tr><td style="text-transform:uppercase; font-weight:700;">${esc(bt.bed_type)}</td><td>${bt.total}</td><td>${bt.occupied}</td><td>${bt.available}</td></tr>`).join("");
    const disRows = data.recent_discharges.map((d) => `<tr><td><strong>${esc(d.full_name)}</strong> (${esc(d.mrn)})</td><td>${esc(d.bed_code)} (${esc(d.ward_code)})</td><td>${esc(d.diagnosis)}</td><td>${esc((d.discharged_at || "").slice(0, 16))}</td><td>${esc(d.discharge_notes || "-")}</td></tr>`).join("") || `<tr><td colspan="5" class="empty-state">No discharges yet.</td></tr>`;

    appEl.innerHTML = shellHtml(
      "Occupancy Reports & Exports",
      "Ward utilization analytics, trend charts, and CSV downloads",
      `<button type="button" class="btn btn-secondary no-print" onclick="window.print()">Print Report</button>`,
      `<div class="card no-print"><div class="card-header"><h2 class="card-title">Download CSV Datasets</h2></div>
        <div style="display:flex; flex-wrap:wrap; gap:10px;">
          <a href="${API.csvUrl("occupancy")}" class="btn btn-primary btn-sm">Ward Occupancy CSV</a>
          <a href="${API.csvUrl("admissions")}" class="btn btn-secondary btn-sm">Admissions CSV</a>
          <a href="${API.csvUrl("waitlist")}" class="btn btn-secondary btn-sm">Waitlist CSV</a>
          ${state.user.role === "admin" ? `<a href="${API.csvUrl("audit")}" class="btn btn-secondary btn-sm">Audit Log CSV</a>` : ""}
        </div></div>
      <div class="charts-grid">
        <div class="card" style="margin-bottom:0;"><h2 class="card-title" style="margin-bottom:10px;">Bed Status Distribution</h2>${renderDonut(data.donut_segments, data.occupancy_pct)}</div>
        <div class="card" style="margin-bottom:0;"><div class="card-header" style="margin-bottom:10px;"><h2 class="card-title">7-Day Admissions Trend</h2><span class="card-sub">${data.trend_chart ? data.trend_chart.total_week : 0} admissions</span></div>${renderTrend(data.trend_chart)}</div>
      </div>
      <div class="card"><h2 class="card-title" style="margin-bottom:12px;">Ward Utilization Breakdown</h2>
        <div class="table-wrap"><table><thead><tr><th>Ward</th><th>Floor</th><th>Total</th><th>Occ</th><th>Avail</th><th>Clean</th><th>Resv</th><th>Maint</th><th style="width:190px;">Occupancy</th></tr></thead><tbody>${wRows}</tbody></table></div></div>
      <div class="split-grid">
        <div class="card"><h2 class="card-title" style="margin-bottom:12px;">Capacity by Bed Type</h2><table><thead><tr><th>Type</th><th>Total</th><th>Occupied</th><th>Available</th></tr></thead><tbody>${btRows}</tbody></table></div>
        <div class="card"><h2 class="card-title" style="margin-bottom:12px;">Recent Discharges</h2><div class="table-wrap"><table><thead><tr><th>Patient</th><th>Bed</th><th>Diagnosis</th><th>Date</th><th>Notes</th></tr></thead><tbody>${disRows}</tbody></table></div></div>
      </div>`
    );
    wireShell();
  }

  // -------------------------------------------------------------------------
  // Handover & Audit
  // -------------------------------------------------------------------------
  async function viewHandover() {
    const data = await API.get("/handover");
    const wOpts = data.wards.map((w) => `<option value="${w.id}">${esc(w.code)} — ${esc(w.name)}</option>`).join("");
    const cards = data.notes
      .map(
        (n) => `<div style="padding:12px; border:1px solid #e2e8f0; border-radius:8px; margin-bottom:10px; background:#f8fafc;">
        <div style="display:flex; justify-content:space-between; margin-bottom:6px;">
          <div><span class="badge badge-reserved" style="text-transform:uppercase;">${esc(n.shift)}</span> <span class="badge badge-maintenance">${esc(n.ward_code || "ALL WARDS")}</span></div>
          <span class="card-sub">${esc((n.created_at || "").slice(0, 16))}</span>
        </div>
        <p style="margin:6px 0;">${esc(n.summary)}</p>
        <div class="card-sub">By ${esc(n.full_name || "Staff")} (${esc(n.role || "staff")})</div>
      </div>`
      )
      .join("") || `<div class="empty-state">No handover notes yet.</div>`;

    const isReadOnly = state.user.role === "admin";
    const postCard = isReadOnly
      ? ""
      : `<div class="card"><h2 class="card-title" style="margin-bottom:12px;">Post Handover Note</h2>
          <form id="ho-form" style="display:flex; flex-direction:column; gap:12px;">
            <div class="form-grid">
              <div class="form-group"><label>Shift</label><select name="shift">${optList(state.meta.constants.shifts)}</select></div>
              <div class="form-group"><label>Ward</label><select name="ward_id"><option value="">All Wards</option>${wOpts}</select></div>
            </div>
            <div class="form-group"><label>Summary</label><textarea name="summary" rows="4" required></textarea></div>
            <button type="submit" class="btn btn-primary">Post Note</button>
          </form></div>`;
    const listCard = `<div class="card"><div class="card-header"><h2 class="card-title">Latest Handovers (${data.notes.length})</h2>${isReadOnly ? `<span class="badge badge-maintenance">Read-Only</span>` : ""}</div>${cards}</div>`;

    appEl.innerHTML = shellHtml(
      "Shift Handover Notes",
      isReadOnly ? "Read-only oversight of shift transitions (clinical & front-desk staff post notes)" : "Operational continuity across shifts",
      "",
      isReadOnly ? listCard : `<div class="split-grid">${postCard}${listCard}</div>`
    );
    wireShell();
    const hoForm = document.getElementById("ho-form");
    if (hoForm) hoForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = e.target.querySelector('button[type="submit"]');
      const fd = new FormData(e.target);
      await withButtonLock(submitBtn, async () => {
        try {
          const res = await API.post("/handover", {
            shift: fd.get("shift"),
            ward_id: fd.get("ward_id") ? Number(fd.get("ward_id")) : null,
            summary: fd.get("summary"),
          });
          flash(res.message); viewHandover();
        } catch (err) { showFlashError(err.message); }
      });
    });
  }

  async function viewAudit(action = "all", q = "") {
    const data = await API.get(`/audit?action=${encodeURIComponent(action)}&q=${encodeURIComponent(q)}`);
    const rows = data.logs
      .map((l) => `<tr><td style="white-space:nowrap;">${esc(l.created_at)}</td><td><strong>${esc(l.full_name || "System")}</strong></td><td><span class="badge badge-maintenance">${esc(l.role || "system")}</span></td><td><code>${esc(l.action)}</code></td><td>${esc(l.details)}</td></tr>`)
      .join("") || `<tr><td colspan="5" class="empty-state">No audit entries found.</td></tr>`;

    appEl.innerHTML = shellHtml(
      "Activity Audit Log",
      "Chronological record of all system actions",
      "",
      `<div class="card"><div class="card-header"><h2 class="card-title">Recent Events (${data.logs.length})</h2>
        <form id="audit-filter" style="display:flex; gap:8px;">
          <select name="action" class="inline-input" style="min-width:140px;"><option value="all">All Actions</option>${data.actions.map((a) => `<option value="${esc(a)}" ${action === a ? "selected" : ""}>${esc(a)}</option>`).join("")}</select>
          <input type="search" name="q" value="${esc(q)}" class="inline-input" placeholder="Search...">
          <button type="submit" class="btn btn-secondary btn-sm">Filter</button>
        </form></div>
        <div class="table-wrap"><table><thead><tr><th>Timestamp</th><th>User</th><th>Role</th><th>Action</th><th>Details</th></tr></thead><tbody>${rows}</tbody></table></div></div>`
    );
    wireShell();
    document.getElementById("audit-filter").addEventListener("submit", (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      viewAudit(String(fd.get("action") || "all"), String(fd.get("q") || "").trim());
    });
  }

  // -------------------------------------------------------------------------
  // Admin
  // -------------------------------------------------------------------------
  async function viewAdmin() {
    const data = await API.get("/admin");
    const wOpts = data.wards.map((w) => `<option value="${w.id}">${esc(w.code)} — ${esc(w.name)}</option>`).join("");
    const wRows = data.wards.map((w) => `<tr><td><span class="ward-code">${esc(w.code)}</span></td><td><strong>${esc(w.name)}</strong></td><td>${esc(w.floor)}</td><td>${w.daily_rate}</td><td>${w.bed_count}</td></tr>`).join("");
    const uRows = data.users
      .map(
        (u) => `<tr><td><code>${esc(u.username)}</code></td><td><strong>${esc(u.full_name)}</strong></td><td><span class="badge badge-reserved">${esc(u.role)}</span></td><td>${u.is_active ? `<span class="badge badge-available">Active</span>` : `<span class="badge badge-occupied">Inactive</span>`}</td><td style="white-space:nowrap;"><button type="button" class="btn btn-secondary btn-sm" data-reset-pw="${u.id}" data-reset-name="${esc(u.username)}">Reset Password</button> ${u.id !== state.user.id ? `<button type="button" class="btn btn-secondary btn-sm" data-toggle-user="${u.id}">${u.is_active ? "Deactivate" : "Activate"}</button>` : `<span class="card-sub">Current user</span>`}</td></tr>`
      )
      .join("");

    appEl.innerHTML = shellHtml(
      "Admin Setup",
      "Manage wards, bed capacity, and staff accounts",
      data.wards.length === 0 ? `<button type="button" class="btn btn-primary" id="load-sample-btn">Load Sample Wards &amp; Beds</button>` : "",
      `<div class="split-grid">
        <div class="card"><h2 class="card-title" style="margin-bottom:12px;">Add New Ward</h2>
          <form id="add-ward-form" class="form-grid">
            <div class="form-group"><label>Name</label><input type="text" name="name" required></div>
            <div class="form-group"><label>Code</label><input type="text" name="code" required></div>
            <div class="form-group"><label>Floor</label><input type="text" name="floor" required></div>
            <div class="form-group"><label>Daily Rate</label><input type="number" name="daily_rate" min="0" value="3000"></div>
            <div class="form-group full"><label>Description</label><input type="text" name="description"></div>
            <div class="form-group full"><button type="submit" class="btn btn-primary btn-sm">Create Ward</button></div>
          </form></div>
        <div class="card"><h2 class="card-title" style="margin-bottom:12px;">Add New Bed</h2>
          <form id="add-bed-form" class="form-grid">
            <div class="form-group"><label>Ward</label><select name="ward_id" required>${wOpts}</select></div>
            <div class="form-group"><label>Bed Code</label><input type="text" name="bed_code" required></div>
            <div class="form-group"><label>Type</label><select name="bed_type">${optList(state.meta.constants.bed_types)}</select></div>
            <div class="form-group"><label>Notes</label><input type="text" name="notes"></div>
            <div class="form-group full"><button type="submit" class="btn btn-primary btn-sm">Add Bed</button></div>
          </form></div>
      </div>
      <div class="card"><h2 class="card-title" style="margin-bottom:12px;">Existing Wards</h2>
        <div class="table-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>Floor</th><th>Rate</th><th>Beds</th></tr></thead><tbody>${wRows || `<tr><td colspan="5" class="empty-state">No wards configured.</td></tr>`}</tbody></table></div></div>
      <div class="card"><div class="card-header"><h2 class="card-title">Staff Accounts</h2><button type="button" class="btn btn-primary btn-sm" id="add-user-btn">+ Create User</button></div>
        <div class="table-wrap"><table><thead><tr><th>Username</th><th>Name</th><th>Role</th><th>Status</th><th>Action</th></tr></thead><tbody>${uRows}</tbody></table></div></div>`
    );
    wireShell();

    const sb = document.getElementById("load-sample-btn");
    if (sb) sb.addEventListener("click", () =>
      withButtonLock(sb, async () => {
        try { const res = await API.post("/admin/load-sample-data"); flash(res.message); navigate("dashboard"); } catch (err) { showFlashError(err.message); }
      })
    );
    document.getElementById("add-ward-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = e.target.querySelector('button[type="submit"]');
      await withButtonLock(submitBtn, async () => {
        try { const res = await API.post("/admin/wards", Object.fromEntries(new FormData(e.target).entries())); flash(res.message); viewAdmin(); } catch (err) { showFlashError(err.message); }
      });
    });
    document.getElementById("add-bed-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = e.target.querySelector('button[type="submit"]');
      const obj = Object.fromEntries(new FormData(e.target).entries());
      obj.ward_id = Number(obj.ward_id);
      await withButtonLock(submitBtn, async () => {
        try { const res = await API.post("/admin/beds", obj); flash(res.message); viewAdmin(); } catch (err) { showFlashError(err.message); }
      });
    });
    document.querySelectorAll("[data-reset-pw]").forEach((btn) =>
      btn.addEventListener("click", () => {
        openModal(
          `Reset Password — ${btn.dataset.resetName}`,
          `<form id="admin-reset-pw-form" style="display:flex; flex-direction:column; gap:12px;">
            <div class="form-group"><label>New Password (min 8 characters)</label><input type="password" name="new_password" minlength="8" required autocomplete="new-password"></div>
            <div class="form-group"><label>Confirm New Password</label><input type="password" name="confirm_password" minlength="8" required autocomplete="new-password"></div>
            <div style="display:flex; justify-content:flex-end; gap:8px;">
              <button type="button" class="btn btn-secondary" id="rpw-cancel">Cancel</button>
              <button type="submit" class="btn btn-primary">Reset Password</button>
            </div>
          </form>`,
          (root) => {
            root.querySelector("#rpw-cancel").addEventListener("click", closeModal);
            root.querySelector("#admin-reset-pw-form").addEventListener("submit", async (e) => {
              e.preventDefault();
              const fd = new FormData(e.target);
              if (fd.get("new_password") !== fd.get("confirm_password")) {
                return showModalError("Passwords do not match.");
              }
              const submitBtn = e.target.querySelector('button[type="submit"]');
              await withButtonLock(submitBtn, async () => {
                try {
                  const res = await API.post(`/admin/users/${btn.dataset.resetPw}/reset-password`, {
                    new_password: fd.get("new_password"),
                  });
                  closeModal();
                  flash(res.message, "success");
                  viewAdmin();
                } catch (err) {
                  showModalError(err.message);
                }
              });
            });
          }
        );
      })
    );
    document.querySelectorAll("[data-toggle-user]").forEach((btn) =>
      btn.addEventListener("click", () =>
        withButtonLock(btn, async () => {
          try { const res = await API.post(`/admin/users/${btn.dataset.toggleUser}/toggle`); flash(res.message, "info"); viewAdmin(); } catch (err) { showFlashError(err.message); }
        })
      )
    );
    document.getElementById("add-user-btn").addEventListener("click", () => {
      openModal(
        "Create Staff Account",
        `<form id="new-user-form" class="form-grid">
          <div class="form-group"><label>Username</label><input type="text" name="username" required></div>
          <div class="form-group"><label>Role</label><select name="role">${optList(state.meta.constants.roles)}</select></div>
          <div class="form-group full"><label>Full Name</label><input type="text" name="full_name" required></div>
          <div class="form-group full"><label>Password (min 6 chars)</label><input type="password" name="password" minlength="6" required></div>
          <div class="form-group full"><button type="submit" class="btn btn-primary">Create Account</button></div>
        </form>`,
        (root) =>
          root.querySelector("#new-user-form").addEventListener("submit", async (e) => {
            e.preventDefault();
            const submitBtn = e.target.querySelector('button[type="submit"]');
            await withButtonLock(submitBtn, async () => {
              try { const res = await API.post("/admin/users", Object.fromEntries(new FormData(e.target).entries())); closeModal(); flash(res.message); viewAdmin(); } catch (err) { showModalError(err.message); }
            });
          })
      );
    });
  }

  // -------------------------------------------------------------------------
  // Router & Bootstrap
  // -------------------------------------------------------------------------
  function navigate(route, param = null) {
    window.location.hash = param ? `#/${route}/${param}` : `#/${route}`;
  }

  async function renderCurrentRoute() {
    if (!state.meta) return;
    if (state.meta.needs_setup) return renderSetup();
    if (!state.user) return renderLogin();

    const hash = (window.location.hash || "#/dashboard").replace(/^#\/?/, "");
    const parts = hash.split("/");
    state.route = parts[0] || "dashboard";
    state.routeParam = parts[1] || null;

    try {
      if (state.route === "patients" && state.routeParam) {
        state.route = "patient-detail";
        await viewPatientDetail(state.routeParam);
      } else if (state.route === "patients") {
        await viewPatients();
      } else if (state.route === "appointments") {
        await window.PRDViews.viewAppointments(prdCtx());
      } else if (state.route === "billing") {
        await window.PRDViews.viewBilling(prdCtx());
      } else if (state.route === "equipment") {
        await window.PRDViews.viewEquipment(prdCtx());
      } else if (state.route === "waitlist") {
        await viewWaitlist();
      } else if (state.route === "reports") {
        await viewReports();
      } else if (state.route === "handover") {
        await viewHandover();
      } else if (state.route === "audit") {
        if (state.user.role !== "admin") {
          flash("Only administrators can view the audit log.", "danger");
          state.route = "dashboard";
          await viewDashboard();
        } else {
          await viewAudit();
        }
      } else if (state.route === "admin") {
        await viewAdmin();
      } else {
        state.route = "dashboard";
        await viewDashboard();
      }
    } catch (err) {
      if (err.status === 401) {
        API.setToken("");
        state.user = null;
        flash("Session expired. Please sign in again.", "warning");
        renderLogin();
      } else {
        flash(err.message, "danger");
        const stack = document.getElementById("flash-stack");
        if (stack) {
          renderFlashes(stack);
        } else {
          appEl.innerHTML = shellHtml(
            "Unable to Load View",
            "An error occurred while loading the requested page",
            `<a href="#/dashboard" class="btn btn-secondary">&larr; Back to Bed Grid</a>`,
            `<div class="empty-state">${esc(err.message)}</div>`
          );
          wireShell();
        }
      }
    }
  }

  window.addEventListener("hashchange", renderCurrentRoute);

  async function init() {
    try {
      state.meta = await API.get("/meta");
      document.title = state.meta.app_name;
      if (!state.meta.needs_setup && API.getToken()) {
        try {
          const me = await API.get("/auth/me");
          state.user = me.user;
        } catch (_e) {
          API.setToken("");
        }
      }
      renderCurrentRoute();
    } catch (err) {
      appEl.innerHTML = `<div class="login-page"><div class="login-card">
        <h2 style="margin-top:0;">Backend Unreachable</h2>
        <p style="color:#475569; font-size:13px;">Could not connect to the API at <code>${esc(window.HBMS_CONFIG.API_BASE_URL)}</code>. Make sure the backend server is running (<code>python backend/app.py</code>).</p>
        <p style="color:#b91c1c; font-size:12px;">${esc(err.message)}</p>
      </div></div>`;
    }
  }

  init();
})();
