/* PRD v1.0 Frontend Views:
 * - Appointments (PRD 4.1)
 * - Billing & Charge Capture (PRD 4.5)
 * - Biomedical Equipment & Tickets (PRD 4.7)
 * - Patient EHR Panel: Vitals, E-Prescriptions, Printable Discharge Summary (PRD 4.2)
 */
(function () {
  "use strict";

  const { esc } = window.Charts;

  function ctxHelpers(ctx) {
    return {
      appEl: ctx.appEl,
      state: ctx.state,
      shellHtml: ctx.shellHtml,
      wireShell: ctx.wireShell,
      openModal: ctx.openModal,
      closeModal: ctx.closeModal,
      optList: ctx.optList,
      flash: ctx.flash,
      showModalError: ctx.showModalError,
      showFlashError: ctx.showFlashError,
      withButtonLock: ctx.withButtonLock,
    };
  }

  function billingCsvUrl() {
    const base = (window.HBMS_CONFIG.API_BASE_URL || "").replace(/\/$/, "");
    return `${base}/api/billing/export.csv?token=${encodeURIComponent(API.getToken())}`;
  }

  function equipmentCsvUrl() {
    const base = (window.HBMS_CONFIG.API_BASE_URL || "").replace(/\/$/, "");
    return `${base}/api/equipment/export.csv?token=${encodeURIComponent(API.getToken())}`;
  }

  // -------------------------------------------------------------------------
  // PRD 4.1 — OPD Appointments
  // -------------------------------------------------------------------------
  async function viewAppointments(ctx) {
    const { appEl, state, shellHtml, wireShell, openModal, closeModal, optList, flash, showModalError, showFlashError, withButtonLock } = ctxHelpers(ctx);
    const data = await API.get("/appointments");
    const rows = data.appointments
      .map(
        (ap) => `<tr>
        <td><strong>${esc(ap.appointment_date)}</strong><div class="card-sub">${esc(ap.time_slot)}</div></td>
        <td><a href="#/patients/${ap.patient_id}"><strong>${esc(ap.patient_name)}</strong></a><div class="card-sub">${esc(ap.mrn)}</div></td>
        <td>${esc(ap.doctor_name)}</td>
        <td><span class="bed-type-pill">${esc(ap.visit_type.replace("_", " "))}</span></td>
        <td>${esc(ap.reason)}</td>
        <td><span class="badge badge-${ap.status === "completed" ? "available" : ap.status === "cancelled" ? "occupied" : ap.status === "checked_in" ? "reserved" : "cleaning"}">${esc(ap.status.replace("_", " "))}</span></td>
        <td style="white-space:nowrap;">
          ${ap.status === "scheduled" ? `<button type="button" class="btn btn-secondary btn-sm" data-ap-status="checked_in" data-ap-id="${ap.id}">Check In</button>` : ""}
          ${ap.status === "scheduled" || ap.status === "checked_in" ? `<button type="button" class="btn btn-success btn-sm" data-ap-status="completed" data-ap-id="${ap.id}">Complete</button> <button type="button" class="btn btn-secondary btn-sm" data-ap-status="cancelled" data-ap-id="${ap.id}">Cancel</button>` : ""}
        </td>
      </tr>`
      )
      .join("") || `<tr><td colspan="7" class="empty-state">No appointments scheduled.</td></tr>`;

    appEl.innerHTML = shellHtml(
      "OPD Appointments",
      "Doctor availability, in-person & teleconsultation slot booking",
      `<button type="button" class="btn btn-primary" id="new-appt-btn">+ Book Appointment</button>`,
      `<div class="card"><div class="card-header"><h2 class="card-title">Appointments (${data.appointments.length})</h2></div>
        <div class="table-wrap"><table><thead><tr><th>Date / Slot</th><th>Patient</th><th>Doctor</th><th>Visit Type</th><th>Reason</th><th>Status</th><th>Action</th></tr></thead><tbody>${rows}</tbody></table></div></div>`
    );
    wireShell();

    document.querySelectorAll("[data-ap-status]").forEach((btn) =>
      btn.addEventListener("click", () =>
        withButtonLock(btn, async () => {
          try {
            const res = await API.patch(`/appointments/${btn.dataset.apId}`, { status: btn.dataset.apStatus });
            flash(res.message, "info");
            viewAppointments(ctx);
          } catch (err) { showFlashError(err.message); }
        })
      )
    );

    document.getElementById("new-appt-btn").addEventListener("click", () => {
      const pOpts = data.patients.map((p) => `<option value="${p.id}">${esc(p.full_name)} (${esc(p.mrn)})</option>`).join("");
      const dOpts = data.doctors.map((d) => `<option value="${d.id}">${esc(d.full_name)}</option>`).join("");
      const today = new Date().toISOString().slice(0, 10);
      openModal(
        "Book OPD Appointment",
        `<form id="appt-form" class="form-grid">
          <div class="form-group full"><label>Patient</label><select name="patient_id" required><option value="">-- Select patient --</option>${pOpts}</select></div>
          <div class="form-group full"><label>Doctor</label><select name="doctor_id" required><option value="">-- Select doctor --</option>${dOpts}</select></div>
          <div class="form-group"><label>Date</label><input type="text" name="appointment_date" value="${today}" placeholder="YYYY-MM-DD" required></div>
          <div class="form-group"><label>Time Slot</label><input type="text" name="time_slot" value="10:30" placeholder="HH:MM" required></div>
          <div class="form-group full"><label>Visit Type</label><select name="visit_type">${optList(state.meta.constants.visit_types)}</select></div>
          <div class="form-group full"><label>Reason</label><input type="text" name="reason" required placeholder="Consultation reason"></div>
          <div class="form-group full" style="display:flex; flex-direction:row; justify-content:flex-end; gap:8px;">
            <button type="button" class="btn btn-secondary" id="ap-cancel">Cancel</button>
            <button type="submit" class="btn btn-primary">Confirm Booking</button>
          </div>
        </form>`,
        (root) => {
          root.querySelector("#ap-cancel").addEventListener("click", closeModal);
          root.querySelector("#appt-form").addEventListener("submit", async (e) => {
            e.preventDefault();
            const fd = new FormData(e.target);
            const btn = e.target.querySelector('button[type="submit"]');
            await withButtonLock(btn, async () => {
              try {
                const res = await API.post("/appointments", {
                  patient_id: Number(fd.get("patient_id")),
                  doctor_id: Number(fd.get("doctor_id")),
                  appointment_date: fd.get("appointment_date"),
                  time_slot: fd.get("time_slot"),
                  visit_type: fd.get("visit_type"),
                  reason: fd.get("reason"),
                });
                closeModal(); flash(res.message); viewAppointments(ctx);
              } catch (err) { showModalError(err.message); }
            });
          });
        }
      );
    });
  }

  // -------------------------------------------------------------------------
  // PRD 4.5 — Billing & Automated Bed Charge Capture
  // -------------------------------------------------------------------------
  async function viewBilling(ctx) {
    const { appEl, state, shellHtml, wireShell, openModal, closeModal, optList, flash, showModalError, withButtonLock } = ctxHelpers(ctx);
    const data = await API.get("/billing/invoices");
    const t = data.totals;
    const rows = data.invoices
      .map((inv) => {
        const balance = Math.max(0, Number(inv.total_amount) - Number(inv.paid_amount));
        return `<tr>
          <td><code>${esc(inv.invoice_number)}</code></td>
          <td><a href="#/patients/${inv.patient_id}"><strong>${esc(inv.patient_name)}</strong></a><div class="card-sub">${esc(inv.mrn)}</div></td>
          <td>${inv.bed_code ? `${esc(inv.bed_code)} (${esc(inv.ward_code)})` : "-"}</td>
          <td>${inv.bed_days}d &times; ${Number(inv.daily_rate).toFixed(0)}</td>
          <td>${Number(inv.extra_charges).toFixed(2)}</td>
          <td><strong>${Number(inv.total_amount).toFixed(2)}</strong></td>
          <td>${Number(inv.paid_amount).toFixed(2)}</td>
          <td><span class="badge badge-${inv.payment_status === "paid" ? "available" : inv.payment_status === "partial" ? "cleaning" : "occupied"}">${esc(inv.payment_status)}</span></td>
          <td style="white-space:nowrap;">
            ${balance > 0 ? `<button type="button" class="btn btn-primary btn-sm" data-pay-id="${inv.id}" data-pay-num="${esc(inv.invoice_number)}" data-pay-bal="${balance.toFixed(2)}">Record Payment</button>` : `<span class="card-sub">Settled (${esc(inv.payment_mode)})</span>`}
          </td>
        </tr>`;
      })
      .join("") || `<tr><td colspan="9" class="empty-state">No invoices generated yet.</td></tr>`;

    appEl.innerHTML = shellHtml(
      "Billing & Charge Capture",
      "Auto-calculated inpatient bed charges, multi-mode payments, and invoice exports",
      `<a href="${billingCsvUrl()}" class="btn btn-secondary no-print">Export CSV</a> <button type="button" class="btn btn-primary" id="new-inv-btn">+ Generate Invoice</button>`,
      `<div class="kpi-grid">
        <div class="kpi-card primary"><div class="kpi-label">Total Billed</div><div class="kpi-value">${t.total_billed.toFixed(0)}</div><div class="kpi-foot">${data.invoices.length} invoices</div></div>
        <div class="kpi-card available"><div class="kpi-label">Collected</div><div class="kpi-value">${t.total_collected.toFixed(0)}</div><div class="kpi-foot">Recorded payments</div></div>
        <div class="kpi-card occupied"><div class="kpi-label">Outstanding</div><div class="kpi-value">${t.total_outstanding.toFixed(0)}</div><div class="kpi-foot">Pending balance</div></div>
      </div>
      <div class="card"><div class="card-header"><h2 class="card-title">Invoices (${data.invoices.length})</h2></div>
        <div class="table-wrap"><table><thead><tr><th>Invoice #</th><th>Patient</th><th>Bed</th><th>Bed Stay</th><th>Extra</th><th>Total</th><th>Paid</th><th>Status</th><th>Action</th></tr></thead><tbody>${rows}</tbody></table></div></div>`
    );
    wireShell();

    document.getElementById("new-inv-btn").addEventListener("click", () => {
      const aOpts = data.admissions.map((a) => `<option value="${a.id}">${esc(a.patient_name)} (${esc(a.mrn)}) — ${esc(a.bed_code)} (${a.daily_rate}/day)</option>`).join("");
      openModal(
        "Generate Invoice (Auto Bed Charges)",
        `<form id="inv-form" class="form-grid">
          <div class="form-group full"><label>Select Admission (auto-calculates ward rate &times; days)</label><select name="admission_id" required><option value="">-- Choose admission --</option>${aOpts}</select></div>
          <div class="form-group"><label>Extra Charges (Lab/Meds)</label><input type="number" name="extra_charges" min="0" step="0.01" value="0"></div>
          <div class="form-group"><label>Discount</label><input type="number" name="discount" min="0" step="0.01" value="0"></div>
          <div class="form-group full"><label>Preferred Payment Mode</label><select name="payment_mode">${optList(state.meta.constants.payment_modes)}</select></div>
          <div class="form-group full"><label>Notes</label><input type="text" name="notes" placeholder="Optional billing notes"></div>
          <div class="form-group full" style="display:flex; flex-direction:row; justify-content:flex-end; gap:8px;">
            <button type="button" class="btn btn-secondary" id="iv-cancel">Cancel</button>
            <button type="submit" class="btn btn-primary">Generate Invoice</button>
          </div>
        </form>`,
        (root) => {
          root.querySelector("#iv-cancel").addEventListener("click", closeModal);
          root.querySelector("#inv-form").addEventListener("submit", async (e) => {
            e.preventDefault();
            const fd = new FormData(e.target);
            const btn = e.target.querySelector('button[type="submit"]');
            await withButtonLock(btn, async () => {
              try {
                const res = await API.post("/billing/invoices", {
                  admission_id: Number(fd.get("admission_id")),
                  extra_charges: Number(fd.get("extra_charges") || 0),
                  discount: Number(fd.get("discount") || 0),
                  payment_mode: fd.get("payment_mode"),
                  notes: fd.get("notes"),
                });
                closeModal(); flash(res.message); viewBilling(ctx);
              } catch (err) { showModalError(err.message); }
            });
          });
        }
      );
    });

    document.querySelectorAll("[data-pay-id]").forEach((btn) =>
      btn.addEventListener("click", () => {
        openModal(
          `Record Payment — ${btn.dataset.payNum}`,
          `<form id="pay-form" style="display:flex; flex-direction:column; gap:12px;">
            <div class="form-group"><label>Amount (Balance: ${esc(btn.dataset.payBal)})</label><input type="number" name="amount" min="0.01" step="0.01" value="${esc(btn.dataset.payBal)}" required></div>
            <div class="form-group"><label>Payment Mode</label><select name="payment_mode">${optList(state.meta.constants.payment_modes)}</select></div>
            <div style="display:flex; justify-content:flex-end; gap:8px;">
              <button type="button" class="btn btn-secondary" id="py-cancel">Cancel</button>
              <button type="submit" class="btn btn-success">Save Payment</button>
            </div>
          </form>`,
          (root) => {
            root.querySelector("#py-cancel").addEventListener("click", closeModal);
            root.querySelector("#pay-form").addEventListener("submit", async (e) => {
              e.preventDefault();
              const fd = new FormData(e.target);
              const sbtn = e.target.querySelector('button[type="submit"]');
              await withButtonLock(sbtn, async () => {
                try {
                  const res = await API.post(`/billing/invoices/${btn.dataset.payId}/pay`, {
                    amount: Number(fd.get("amount")),
                    payment_mode: fd.get("payment_mode"),
                  });
                  closeModal(); flash(res.message); viewBilling(ctx);
                } catch (err) { showModalError(err.message); }
              });
            });
          }
        );
      })
    );
  }

  // -------------------------------------------------------------------------
  // PRD 4.7 — Biomedical Equipment & Maintenance Tickets
  // -------------------------------------------------------------------------
  async function viewEquipment(ctx) {
    const { appEl, state, shellHtml, wireShell, openModal, closeModal, optList, flash, showModalError, showFlashError, withButtonLock } = ctxHelpers(ctx);
    const data = await API.get("/equipment");
    const canEdit = ["admin", "doctor", "nurse"].includes(state.user.role);

    const aRows = data.assets
      .map(
        (a) => `<tr>
        <td><code>${esc(a.asset_tag)}</code></td>
        <td><strong>${esc(a.name)}</strong><div class="card-sub">${esc(a.serial_number || "-")} &bull; ${esc(a.vendor_name || "-")}</div></td>
        <td><span class="bed-type-pill">${esc(a.category.replace("_", " "))}</span></td>
        <td>${esc(a.ward_code || "Unassigned")}${a.bed_code ? ` / ${esc(a.bed_code)}` : ""}</td>
        <td>${esc(a.next_pm_date || "-")}</td>
        <td>${esc(a.amc_expiry_date || "-")}</td>
        <td><span class="badge badge-${a.status === "operational" ? "available" : a.status === "maintenance_due" ? "cleaning" : "occupied"}">${esc(a.status.replace("_", " "))}</span></td>
        <td style="white-space:nowrap;">
          <button type="button" class="btn btn-secondary btn-sm" data-ticket-asset="${a.id}" data-ticket-tag="${esc(a.asset_tag)}">Report Fault</button>
        </td>
      </tr>`
      )
      .join("") || `<tr><td colspan="8" class="empty-state">No biomedical assets registered.</td></tr>`;

    const tRows = data.tickets
      .map(
        (t) => `<tr>
        <td><code>${esc(t.asset_tag)}</code> <div class="card-sub">${esc(t.asset_name)}</div></td>
        <td><span class="badge badge-${esc(t.priority)}">${esc(t.priority)}</span></td>
        <td>${esc(t.issue_description)}</td>
        <td>${esc(t.assigned_to || "-")}</td>
        <td><span class="badge badge-${t.status === "resolved" ? "available" : t.status === "in_progress" ? "reserved" : "occupied"}">${esc(t.status.replace("_", " "))}</span></td>
        <td style="white-space:nowrap;">
          ${canEdit && t.status !== "resolved" ? `<button type="button" class="btn btn-success btn-sm" data-resolve-ticket="${t.id}">Resolve</button>` : `<span class="card-sub">${esc(t.resolution_notes || "Done")}</span>`}
        </td>
      </tr>`
      )
      .join("") || `<tr><td colspan="6" class="empty-state">No maintenance tickets logged.</td></tr>`;

    appEl.innerHTML = shellHtml(
      "Biomedical Equipment",
      "Asset registry, preventive maintenance schedules, AMC tracking, and breakdown tickets",
      `<a href="${equipmentCsvUrl()}" class="btn btn-secondary no-print">Export CSV</a> ${canEdit ? `<button type="button" class="btn btn-primary" id="new-asset-btn">+ Register Asset</button>` : ""}`,
      `<div class="card"><div class="card-header"><h2 class="card-title">Equipment Registry (${data.assets.length})</h2></div>
        <div class="table-wrap"><table><thead><tr><th>Tag</th><th>Asset</th><th>Category</th><th>Location</th><th>Next PM</th><th>AMC Expiry</th><th>Status</th><th>Action</th></tr></thead><tbody>${aRows}</tbody></table></div></div>
      <div class="card"><div class="card-header"><h2 class="card-title">Breakdown Work Orders (${data.tickets.length})</h2></div>
        <div class="table-wrap"><table><thead><tr><th>Asset</th><th>Priority</th><th>Issue</th><th>Assigned To</th><th>Status</th><th>Action</th></tr></thead><tbody>${tRows}</tbody></table></div></div>`
    );
    wireShell();

    const addBtn = document.getElementById("new-asset-btn");
    if (addBtn) {
      addBtn.addEventListener("click", () => {
        const wOpts = data.wards.map((w) => `<option value="${w.id}">${esc(w.code)} — ${esc(w.name)}</option>`).join("");
        openModal(
          "Register Biomedical Asset",
          `<form id="asset-form" class="form-grid">
            <div class="form-group full"><label>Asset Name</label><input type="text" name="name" required></div>
            <div class="form-group"><label>Category</label><select name="category">${optList(state.meta.constants.equipment_categories)}</select></div>
            <div class="form-group"><label>Serial Number</label><input type="text" name="serial_number"></div>
            <div class="form-group"><label>Ward</label><select name="ward_id"><option value="">Unassigned</option>${wOpts}</select></div>
            <div class="form-group"><label>Vendor</label><input type="text" name="vendor_name"></div>
            <div class="form-group"><label>Next PM Date</label><input type="text" name="next_pm_date" placeholder="YYYY-MM-DD"></div>
            <div class="form-group"><label>AMC Expiry Date</label><input type="text" name="amc_expiry_date" placeholder="YYYY-MM-DD"></div>
            <div class="form-group full" style="display:flex; flex-direction:row; justify-content:flex-end; gap:8px;">
              <button type="button" class="btn btn-secondary" id="as-cancel">Cancel</button>
              <button type="submit" class="btn btn-primary">Register Asset</button>
            </div>
          </form>`,
          (root) => {
            root.querySelector("#as-cancel").addEventListener("click", closeModal);
            root.querySelector("#asset-form").addEventListener("submit", async (e) => {
              e.preventDefault();
              const obj = Object.fromEntries(new FormData(e.target).entries());
              obj.ward_id = obj.ward_id ? Number(obj.ward_id) : null;
              const sbtn = e.target.querySelector('button[type="submit"]');
              await withButtonLock(sbtn, async () => {
                try { const res = await API.post("/equipment", obj); closeModal(); flash(res.message); viewEquipment(ctx); } catch (err) { showModalError(err.message); }
              });
            });
          }
        );
      });
    }

    document.querySelectorAll("[data-ticket-asset]").forEach((btn) =>
      btn.addEventListener("click", () => {
        openModal(
          `Report Fault — ${btn.dataset.ticketTag}`,
          `<form id="ticket-form" style="display:flex; flex-direction:column; gap:12px;">
            <div class="form-group"><label>Priority</label><select name="priority">${optList(state.meta.constants.priorities, "urgent")}</select></div>
            <div class="form-group"><label>Assigned Technician / Team</label><input type="text" name="assigned_to" placeholder="Optional"></div>
            <div class="form-group"><label>Issue Description</label><textarea name="issue_description" rows="3" required></textarea></div>
            <div style="display:flex; justify-content:flex-end; gap:8px;">
              <button type="button" class="btn btn-secondary" id="tk-cancel">Cancel</button>
              <button type="submit" class="btn btn-danger">Open Ticket</button>
            </div>
          </form>`,
          (root) => {
            root.querySelector("#tk-cancel").addEventListener("click", closeModal);
            root.querySelector("#ticket-form").addEventListener("submit", async (e) => {
              e.preventDefault();
              const obj = Object.fromEntries(new FormData(e.target).entries());
              const sbtn = e.target.querySelector('button[type="submit"]');
              await withButtonLock(sbtn, async () => {
                try { const res = await API.post(`/equipment/${btn.dataset.ticketAsset}/tickets`, obj); closeModal(); flash(res.message, "warning"); viewEquipment(ctx); } catch (err) { showModalError(err.message); }
              });
            });
          }
        );
      })
    );

    document.querySelectorAll("[data-resolve-ticket]").forEach((btn) =>
      btn.addEventListener("click", () =>
        withButtonLock(btn, async () => {
          try {
            const res = await API.patch(`/tickets/${btn.dataset.resolveTicket}`, { status: "resolved", resolution_notes: "Resolved & verified operational" });
            flash(res.message, "success");
            viewEquipment(ctx);
          } catch (err) { showFlashError(err.message); }
        })
      )
    );
  }

  // -------------------------------------------------------------------------
  // PRD 4.2 — Patient EHR Panel (mounted inside Patient Detail view)
  // -------------------------------------------------------------------------
  async function mountPatientEhr(patientId, containerEl, ctx) {
    const { state, openModal, closeModal, optList, flash, showModalError, showFlashError, withButtonLock } = ctxHelpers(ctx);
    const [vitalsData, rxData] = await Promise.all([
      API.get(`/patients/${patientId}/vitals`),
      API.get(`/patients/${patientId}/prescriptions`),
    ]);
    const canVitals = ["admin", "doctor", "nurse"].includes(state.user.role);
    const canRx = ["admin", "doctor"].includes(state.user.role);

    const vRows = vitalsData.vitals
      .map(
        (v) => `<tr>
        <td style="white-space:nowrap;">${esc((v.recorded_at || "").slice(0, 16))}</td>
        <td>${v.bp_systolic != null && v.bp_diastolic != null ? `${v.bp_systolic}/${v.bp_diastolic}` : "-"}</td>
        <td>${v.heart_rate ?? "-"}</td>
        <td>${v.temperature_c ?? "-"}</td>
        <td>${v.spo2 != null ? `${v.spo2}%` : "-"}</td>
        <td>${esc(v.notes || "-")}</td>
      </tr>`
      )
      .join("") || `<tr><td colspan="6" class="empty-state">No vitals recorded yet.</td></tr>`;

    const rxRows = rxData.prescriptions
      .map(
        (rx) => `<tr>
        <td><strong>${esc(rx.medication_name)}</strong> ${rx.allergy_alert_triggered ? `<span class="badge badge-critical">Allergy Alert</span>` : ""}</td>
        <td>${esc(rx.dosage)} &bull; ${esc(rx.frequency)} (${esc(rx.route)})</td>
        <td>${rx.duration_days}d</td>
        <td><span class="badge badge-${rx.status === "active" ? "available" : "maintenance"}">${esc(rx.status)}</span></td>
        <td style="white-space:nowrap;">${canRx && rx.status === "active" ? `<button type="button" class="btn btn-secondary btn-sm" data-rx-done="${rx.id}">Complete</button>` : ""}</td>
      </tr>`
      )
      .join("") || `<tr><td colspan="5" class="empty-state">No prescriptions issued yet.</td></tr>`;

    containerEl.innerHTML = `
      <div class="split-grid">
        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Vitals Log (${vitalsData.vitals.length})</h2>
            ${canVitals ? `<button type="button" class="btn btn-primary btn-sm" id="add-vitals-btn">+ Record Vitals</button>` : ""}
          </div>
          <div class="table-wrap"><table><thead><tr><th>Time</th><th>BP</th><th>HR</th><th>Temp &deg;C</th><th>SpO2</th><th>Notes</th></tr></thead><tbody>${vRows}</tbody></table></div>
        </div>
        <div class="card">
          <div class="card-header">
            <h2 class="card-title">E-Prescriptions (${rxData.prescriptions.length})</h2>
            ${canRx ? `<button type="button" class="btn btn-primary btn-sm" id="add-rx-btn">+ Prescribe</button>` : ""}
          </div>
          <div class="table-wrap"><table><thead><tr><th>Medication</th><th>Regimen</th><th>Dur.</th><th>Status</th><th></th></tr></thead><tbody>${rxRows}</tbody></table></div>
        </div>
      </div>`;

    const vb = containerEl.querySelector("#add-vitals-btn");
    if (vb) vb.addEventListener("click", () => {
      openModal(
        "Record Patient Vitals",
        `<form id="vitals-form" class="form-grid">
          <div class="form-group"><label>BP Systolic</label><input type="number" name="bp_systolic" placeholder="120"></div>
          <div class="form-group"><label>BP Diastolic</label><input type="number" name="bp_diastolic" placeholder="80"></div>
          <div class="form-group"><label>Heart Rate (bpm)</label><input type="number" name="heart_rate" min="20" max="300" placeholder="76"></div>
          <div class="form-group"><label>Temp (&deg;C)</label><input type="number" name="temperature_c" step="0.1" placeholder="37.0"></div>
          <div class="form-group"><label>SpO2 (%)</label><input type="number" name="spo2" min="0" max="100" placeholder="98"></div>
          <div class="form-group"><label>Resp. Rate</label><input type="number" name="respiratory_rate" placeholder="16"></div>
          <div class="form-group full"><label>Notes</label><input type="text" name="notes"></div>
          <div class="form-group full" style="display:flex; flex-direction:row; justify-content:flex-end; gap:8px;">
            <button type="button" class="btn btn-secondary" id="vt-cancel">Cancel</button>
            <button type="submit" class="btn btn-primary">Save Vitals</button>
          </div>
        </form>`,
        (root) => {
          root.querySelector("#vt-cancel").addEventListener("click", closeModal);
          root.querySelector("#vitals-form").addEventListener("submit", async (e) => {
            e.preventDefault();
            const obj = Object.fromEntries(new FormData(e.target).entries());
            const sbtn = e.target.querySelector('button[type="submit"]');
            await withButtonLock(sbtn, async () => {
              try { const res = await API.post(`/patients/${patientId}/vitals`, obj); closeModal(); flash(res.message); mountPatientEhr(patientId, containerEl, ctx); } catch (err) { showModalError(err.message); }
            });
          });
        }
      );
    });

    const rb = containerEl.querySelector("#add-rx-btn");
    if (rb) rb.addEventListener("click", () => {
      openModal(
        "Issue E-Prescription",
        `<form id="rx-form" class="form-grid">
          <div class="form-group full"><label>Medication Name</label><input type="text" name="medication_name" required placeholder="e.g. Amoxicillin"></div>
          <div class="form-group"><label>Dosage</label><input type="text" name="dosage" required placeholder="500mg"></div>
          <div class="form-group"><label>Frequency</label><input type="text" name="frequency" required placeholder="Twice daily"></div>
          <div class="form-group"><label>Route</label><select name="route">${optList(state.meta.constants.prescription_routes)}</select></div>
          <div class="form-group"><label>Duration (days)</label><input type="number" name="duration_days" min="1" value="5"></div>
          <div class="form-group full"><label>Instructions</label><input type="text" name="instructions" placeholder="After meals"></div>
          <div class="form-group full" style="display:flex; flex-direction:row; justify-content:flex-end; gap:8px;">
            <button type="button" class="btn btn-secondary" id="rx-cancel">Cancel</button>
            <button type="submit" class="btn btn-primary">Save Prescription</button>
          </div>
        </form>`,
        (root) => {
          root.querySelector("#rx-cancel").addEventListener("click", closeModal);
          root.querySelector("#rx-form").addEventListener("submit", async (e) => {
            e.preventDefault();
            const obj = Object.fromEntries(new FormData(e.target).entries());
            const sbtn = e.target.querySelector('button[type="submit"]');
            await withButtonLock(sbtn, async () => {
              try {
                const res = await API.post(`/patients/${patientId}/prescriptions`, obj);
                closeModal();
                flash(res.message, res.allergy_alert ? "warning" : "success");
                mountPatientEhr(patientId, containerEl, ctx);
              } catch (err) { showModalError(err.message); }
            });
          });
        }
      );
    });

    containerEl.querySelectorAll("[data-rx-done]").forEach((btn) =>
      btn.addEventListener("click", () =>
        withButtonLock(btn, async () => {
          try {
            const res = await API.patch(`/prescriptions/${btn.dataset.rxDone}`, { status: "completed" });
            flash(res.message, "info");
            mountPatientEhr(patientId, containerEl, ctx);
          } catch (err) { showFlashError(err.message); }
        })
      )
    );
  }

  async function openDischargeSummary(admissionId, ctx) {
    const { openModal, closeModal } = ctxHelpers(ctx);
    const data = await API.get(`/admissions/${admissionId}/discharge-summary`);
    const s = data.summary;
    const a = s.admission;
    const rxList = s.prescriptions.map((r) => `<li><strong>${esc(r.medication_name)}</strong> ${esc(r.dosage)} — ${esc(r.frequency)} (${r.duration_days}d)</li>`).join("") || "<li>None recorded</li>";
    openModal(
      `Discharge Summary — ${a.full_name}`,
      `<dl class="detail-kv">
        <dt>MRN</dt><dd><code>${esc(a.mrn)}</code></dd>
        <dt>Ward / Bed</dt><dd>${esc(a.ward_name)} / ${esc(a.bed_code)}</dd>
        <dt>Diagnosis</dt><dd>${esc(a.diagnosis)}</dd>
        <dt>Attending</dt><dd>${esc(a.attending_doctor)}</dd>
        <dt>Stay</dt><dd>${s.bed_days} day(s) &bull; Est. Bed Charges: ${s.estimated_bed_charges.toFixed(2)}</dd>
        <dt>Notes</dt><dd>${esc(a.discharge_notes || "None")}</dd>
      </dl>
      <h4 style="margin:10px 0 4px;">Medications</h4>
      <ul style="margin:0 0 12px; padding-left:18px; font-size:13px;">${rxList}</ul>
      <div style="display:flex; justify-content:flex-end; gap:8px;" class="no-print">
        <button type="button" class="btn btn-secondary" onclick="window.print()">Print Summary</button>
        <button type="button" class="btn btn-primary" id="ds-close">Close</button>
      </div>`,
      (root) => root.querySelector("#ds-close").addEventListener("click", closeModal)
    );
  }

  window.PRDViews = {
    viewAppointments,
    viewBilling,
    viewEquipment,
    mountPatientEhr,
    openDischargeSummary,
  };
})();
