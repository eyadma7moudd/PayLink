const state = {
  token: localStorage.getItem("paylink_token") || "",
  user: JSON.parse(localStorage.getItem("paylink_user") || "null"),
  billers: [],
  servicesByBiller: {},
  currentInquiry: null,
};

const $ = (id) => document.getElementById(id);

function toast(message, type = "ok") {
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  $("toast-container").appendChild(el);
  setTimeout(() => el.remove(), 4000);
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const res = await fetch(path, { ...options, headers });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    if (res.status === 401 && state.token) {
      logout();
    }
    const detail = Array.isArray(data?.detail)
      ? data.detail.map((d) => d.msg || JSON.stringify(d)).join(", ")
      : data?.detail || `Request failed (${res.status})`;
    throw new Error(detail);
  }
  return data;
}

// ---------- Auth ----------
function switchAuthTab(tabName) {
  document.querySelectorAll("[data-auth-tab]").forEach((b) => {
    b.classList.toggle("active", b.dataset.authTab === tabName);
  });
  ["login", "register", "otp"].forEach((t) => {
    $(`${t}-form`).classList.toggle("hidden", t !== tabName);
  });
}

document.querySelectorAll("[data-auth-tab]").forEach((btn) => {
  btn.addEventListener("click", () => switchAuthTab(btn.dataset.authTab));
});

document.querySelectorAll("[data-demo-phone]").forEach((btn) => {
  btn.addEventListener("click", () => {
    $("login-phone").value = btn.dataset.demoPhone;
    $("login-password").value = "Password123";
  });
});

$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const data = await api("/auth/login", {
      method: "POST",
      body: JSON.stringify({
        phone_number: $("login-phone").value.trim(),
        password: $("login-password").value,
      }),
    });
    state.token = data.access_token;
    state.user = data.user;
    localStorage.setItem("paylink_token", state.token);
    localStorage.setItem("paylink_user", JSON.stringify(state.user));
    toast(`Welcome, ${state.user.full_name}!`);
    enterApp();
  } catch (err) {
    toast(err.message, "err");
  }
});

$("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const data = await api("/auth/register", {
      method: "POST",
      body: JSON.stringify({
        full_name: $("reg-name").value.trim(),
        phone_number: $("reg-phone").value.trim(),
        email: $("reg-email").value.trim(),
        password: $("reg-password").value,
      }),
    });
    $("otp-user-id").value = data.user_id;
    $("otp-code").value = data.otp;
    $("otp-hint-box").textContent = `Account created! Local test OTP: ${data.otp}`;
    $("otp-hint-box").classList.remove("hidden");
    switchAuthTab("otp");
    toast("Registered! Verify your OTP.");
  } catch (err) {
    toast(err.message, "err");
  }
});

$("otp-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const userId = $("otp-user-id").value.trim();
  try {
    await api(`/auth/verify-otp?user_id=${encodeURIComponent(userId)}`, {
      method: "POST",
      body: JSON.stringify({ otp: $("otp-code").value.trim() }),
    });
    toast("Phone verified! You can log in now.");
    switchAuthTab("login");
  } catch (err) {
    toast(err.message, "err");
  }
});

$("resend-otp-btn").addEventListener("click", async () => {
  const userId = $("otp-user-id").value.trim();
  if (!userId) return toast("Enter User ID first", "err");
  try {
    const data = await api(`/auth/resend-otp?user_id=${encodeURIComponent(userId)}`, {
      method: "POST",
    });
    $("otp-code").value = data.otp;
    $("otp-hint-box").textContent = `New OTP: ${data.otp}`;
    $("otp-hint-box").classList.remove("hidden");
    toast("OTP resent.");
  } catch (err) {
    toast(err.message, "err");
  }
});

function logout() {
  state.token = "";
  state.user = null;
  localStorage.removeItem("paylink_token");
  localStorage.removeItem("paylink_user");
  $("app-shell").classList.add("hidden");
  $("auth-screen").classList.remove("hidden");
}

$("logout-btn").addEventListener("click", logout);

// ---------- Navigation ----------
function showView(name) {
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === name);
  });
  document.querySelectorAll(".view").forEach((v) => {
    v.classList.toggle("hidden", v.id !== `view-${name}`);
  });
  if (name === "wallet") loadWallet();
  if (name === "pay") loadBillers();
  if (name === "payments") loadPayments();
  if (name === "notifications") loadNotifications();
  if (name === "staff") loadStaffView();
  if (name === "admin") loadAdminConsole();
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => showView(btn.dataset.view));
});

function enterApp() {
  $("auth-screen").classList.add("hidden");
  $("app-shell").classList.remove("hidden");

  const role = state.user.role;
  $("user-role-badge").textContent = role;
  $("user-name-display").textContent = state.user.full_name;
  $("user-phone-display").textContent = state.user.phone_number;
  $("user-id-display").textContent = state.user.id;

  const isStaff = role === "SUPPORT" || role === "ADMIN";
  const isAdmin = role === "ADMIN";
  document.querySelectorAll(".staff-only").forEach((el) => el.classList.toggle("hidden", !isStaff));
  document.querySelectorAll(".admin-only").forEach((el) => el.classList.toggle("hidden", !isAdmin));

  $("topup-method").value = role === "AGENT" ? "CASH" : "CARD";
  $("topup-target-wrap").classList.toggle("hidden", role !== "AGENT");
  $("inquiry-customer-wrap").classList.toggle("hidden", role !== "AGENT");

  showView("wallet");
  loadNotificationsCount();
}

// ---------- Wallet ----------
async function loadWallet() {
  try {
    const [bal, hist] = await Promise.all([api("/wallet/balance"), api("/wallet/history?limit=20")]);
    $("wallet-available").textContent = `${bal.available_balance} ${bal.currency}`;
    $("wallet-held").textContent = `${bal.held_balance} ${bal.currency}`;
    $("wallet-id-display").textContent = bal.wallet_id;

    const tbody = $("wallet-history-body");
    if (!hist.transactions.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="muted center">No transactions yet</td></tr>`;
      return;
    }
    tbody.innerHTML = hist.transactions
      .map(
        (t) => `
      <tr>
        <td>${t.entry_type}</td>
        <td>${t.bucket}</td>
        <td><strong>${t.amount}</strong></td>
        <td class="mono small">${t.reference}</td>
        <td class="small muted">${new Date(t.created_at).toLocaleString()}</td>
      </tr>`
      )
      .join("");
  } catch (err) {
    toast(err.message, "err");
  }
}

$("refresh-wallet-btn").addEventListener("click", loadWallet);
$("topup-method").addEventListener("change", () => {
  $("topup-target-wrap").classList.toggle("hidden", $("topup-method").value !== "CASH");
});

$("topup-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const method = $("topup-method").value;
  const payload = { amount: Number($("topup-amount").value), method };
  if (method === "CASH") {
    payload.target_user_id = $("topup-target-user").value.trim();
  }
  try {
    await api("/wallet/top-ups", { method: "POST", body: JSON.stringify(payload) });
    toast("Wallet topped up!");
    $("topup-amount").value = "";
    loadWallet();
  } catch (err) {
    toast(err.message, "err");
  }
});

// ---------- Billers & Payment ----------
async function loadBillers() {
  try {
    state.billers = await api("/billers");
    const select = $("biller-select");
    select.innerHTML = state.billers
      .map((b) => `<option value="${b.id}">${b.name} (${b.code} - ${b.protocol})</option>`)
      .join("");
    if (state.billers.length) {
      await loadServicesForBiller(state.billers[0].id);
    }
  } catch (err) {
    toast(err.message, "err");
  }
}

async function loadServicesForBiller(billerId) {
  const services = await api(`/billers/${billerId}/services`);
  state.servicesByBiller[billerId] = services;
  const sel = $("service-select");
  sel.innerHTML = services
    .map((s) => `<option value="${s.id}">${s.name} (${s.code})</option>`)
    .join("");
  renderDynamicFields();
}

function renderDynamicFields() {
  const billerId = $("biller-select").value;
  const serviceId = $("service-select").value;
  const svc = (state.servicesByBiller[billerId] || []).find((s) => s.id === serviceId);
  const container = $("dynamic-fields");
  if (!svc) {
    container.innerHTML = "";
    return;
  }
  container.innerHTML = svc.required_fields
    .map((f) => {
      const placeholder = f === "phone_number" ? "01012345678" : "123456";
      return `
      <label>
        ${f}
        <input type="text" data-input-field="${f}" placeholder="${placeholder}" required />
      </label>`;
    })
    .join("");
}

$("biller-select").addEventListener("change", (e) => loadServicesForBiller(e.target.value));
$("service-select").addEventListener("change", renderDynamicFields);
$("refresh-billers-btn").addEventListener("click", loadBillers);

$("inquiry-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const inputValues = {};
  document.querySelectorAll("[data-input-field]").forEach((inp) => {
    inputValues[inp.dataset.inputField] = inp.value.trim();
  });
  const customerId =
    state.user.role === "AGENT"
      ? $("inquiry-customer-id").value.trim()
      : state.user.id;

  try {
    const inq = await api("/bill-inquiries", {
      method: "POST",
      body: JSON.stringify({
        customer_id: customerId,
        service_id: $("service-select").value,
        input_values: inputValues,
      }),
    });
    state.currentInquiry = inq;
    $("inq-id").textContent = inq.id;
    $("inq-ref").textContent = inq.biller_reference;
    $("inq-bill").textContent = `${inq.bill_amount} EGP`;
    $("inq-fee").textContent = `${inq.fee_amount} EGP`;
    $("inq-total").textContent = `${inq.total_amount} EGP`;
    $("inq-exp").textContent = new Date(inq.expires_at).toLocaleString();
    $("inquiry-empty").classList.add("hidden");
    $("inquiry-result").classList.remove("hidden");
    $("payment-result").classList.add("hidden");
    toast("Inquiry created!");
  } catch (err) {
    toast(err.message, "err");
  }
});

$("pay-now-btn").addEventListener("click", async () => {
  if (!state.currentInquiry) return;
  const body = { inquiry_id: state.currentInquiry.id };
  if (state.user.role === "AGENT") {
    body.customer_id = state.currentInquiry.customer_id;
  }
  const idemKey = `ui-${crypto.randomUUID()}`;
  try {
    const payment = await api("/payments", {
      method: "POST",
      headers: { "Idempotency-Key": idemKey },
      body: JSON.stringify(body),
    });
    renderPaymentOutcome(payment);
    loadNotificationsCount();
    toast(`Payment ${payment.state}: ${payment.reference}`);
  } catch (err) {
    toast(err.message, "err");
  }
});

function renderPaymentOutcome(p) {
  const box = $("payment-result");
  box.classList.remove("hidden");
  const isAsync = p.state === "SentToBiller";
  box.innerHTML = `
    <div class="stack">
      <div><strong>Reference:</strong> <span class="mono">${p.reference}</span></div>
      <div><strong>State:</strong> <span class="state-pill state-${p.state}">${p.state}</span></div>
      <div><strong>Total:</strong> ${p.total_amount} EGP</div>
      <div class="muted">${p.message || ""}</div>
      ${
        isAsync
          ? `<button type="button" id="sim-cb-btn" class="btn btn-outline btn-sm">Simulate TopUpNet Callback (Success)</button>`
          : ""
      }
    </div>`;
  if (isAsync) {
    $("sim-cb-btn").addEventListener("click", async () => {
      try {
        await api("/integrations/topupnet/callback", {
          method: "POST",
          body: JSON.stringify({
            callback_id: `cb-${p.reference}`,
            payment_reference: p.reference,
            status: "success",
            biller_reference: `TU-${p.reference}`,
          }),
        });
        const updated = await api(`/payments/${encodeURIComponent(p.reference)}`);
        renderPaymentOutcome(updated);
        loadNotificationsCount();
        toast("Callback processed! Payment completed.");
      } catch (err) {
        toast(err.message, "err");
      }
    });
  }
}

// ---------- Payments & Refunds ----------
async function loadPayments() {
  if (state.user.role !== "CUSTOMER") {
    $("payments-body").innerHTML = `<tr><td colspan="7" class="muted center">Use Reference Lookup above for staff/agent accounts.</td></tr>`;
    return;
  }
  try {
    const items = await api("/payments?limit=30");
    const tbody = $("payments-body");
    if (!items.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="muted center">No payments yet</td></tr>`;
      return;
    }
    tbody.innerHTML = items
      .map(
        (p) => `
      <tr>
        <td class="mono small">${p.reference}</td>
        <td><span class="state-pill state-${p.state}">${p.state}</span></td>
        <td>${p.bill_amount}</td>
        <td>${p.fee_amount}</td>
        <td><strong>${p.total_amount}</strong></td>
        <td>${p.channel}</td>
        <td class="row-actions">
          <button class="btn btn-sm btn-outline" data-inspect-ref="${p.reference}">Details</button>
          ${
            p.state === "Completed"
              ? `<button class="btn btn-sm btn-outline" data-refund-id="${p.id}">Refund</button>`
              : ""
          }
        </td>
      </tr>`
      )
      .join("");

    document.querySelectorAll("[data-inspect-ref]").forEach((b) => {
      b.addEventListener("click", () => inspectPayment(b.dataset.inspectRef));
    });
    document.querySelectorAll("[data-refund-id]").forEach((b) => {
      b.addEventListener("click", () => requestRefund(b.dataset.refundId));
    });
  } catch (err) {
    toast(err.message, "err");
  }
}

async function inspectPayment(reference) {
  try {
    const detail = await api(`/payments/${encodeURIComponent(reference)}`);
    const box = $("payment-detail-box");
    box.classList.remove("hidden");
    const histHtml = (detail.history || [])
      .map(
        (h) =>
          `<li><span class="state-pill state-${h.to_state}">${h.to_state}</span> <span class="muted small">(${h.from_state || "START"} -> ${h.to_state}) at ${new Date(h.created_at).toLocaleString()}</span></li>`
      )
      .join("");
    box.innerHTML = `
      <div class="result-box">
        <div><strong>${detail.reference}</strong> — <span class="state-pill state-${detail.state}">${detail.state}</span></div>
        <div class="small muted">ID: ${detail.id} | Total: ${detail.total_amount} EGP</div>
        <ul style="margin: 0.5rem 0 0; padding-left: 1.2rem;">${histHtml}</ul>
      </div>`;
  } catch (err) {
    toast(err.message, "err");
  }
}

async function requestRefund(paymentId) {
  const reason = prompt("Reason for refund:", "Customer requested refund");
  if (!reason) return;
  try {
    await api(`/payments/${paymentId}/refund-requests`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    });
    toast("Refund request submitted!");
  } catch (err) {
    toast(err.message, "err");
  }
}

$("refresh-payments-btn").addEventListener("click", loadPayments);
$("lookup-payment-form").addEventListener("submit", (e) => {
  e.preventDefault();
  inspectPayment($("lookup-ref-input").value.trim());
});

// ---------- Notifications ----------
async function loadNotificationsCount() {
  try {
    const list = await api("/notifications?limit=50");
    const badge = $("notif-count");
    badge.textContent = list.length;
    badge.classList.toggle("hidden", list.length === 0);
  } catch {
    // ignore
  }
}

async function loadNotifications() {
  try {
    const list = await api("/notifications?limit=50");
    const tbody = $("notifications-body");
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="muted center">No notifications yet</td></tr>`;
      return;
    }
    tbody.innerHTML = list
      .map(
        (n) => `
      <tr>
        <td><strong>${n.channel}</strong></td>
        <td><span class="state-pill state-${n.status}">${n.status}</span></td>
        <td class="mono small">${n.payment_id}</td>
        <td>${n.attempts}</td>
        <td class="small muted">${new Date(n.created_at).toLocaleString()}</td>
      </tr>`
      )
      .join("");
    loadNotificationsCount();
  } catch (err) {
    toast(err.message, "err");
  }
}
$("refresh-notifs-btn").addEventListener("click", loadNotifications);

// ---------- KYC Verification ----------
$("kyc-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api("/verification/requests", {
      method: "POST",
      body: JSON.stringify({
        identity_type: $("kyc-type").value,
        identity_number: $("kyc-number").value.trim(),
      }),
    });
    const box = $("kyc-result");
    box.classList.remove("hidden");
    box.innerHTML = `<div><strong>Request ID:</strong> <span class="mono">${res.id}</span></div><div><strong>Status:</strong> <span class="state-pill state-${res.status}">${res.status}</span></div>`;
    toast("Verification request submitted!");
  } catch (err) {
    toast(err.message, "err");
  }
});

// ---------- Support & Refunds ----------
async function loadStaffView() {
  await Promise.all([loadRefundRequests(), loadNotificationTemplates()]);
}

async function loadNotificationTemplates() {
  try {
    const tpls = await api("/notifications/templates");
    $("templates-list").innerHTML = tpls.length
      ? tpls
          .map(
            (t) => `<div class="result-box" style="margin-top:0;"><strong>${t.code}</strong> (${t.channel})<div class="small muted">${t.body}</div></div>`
          )
          .join("")
      : `<div class="muted small">No custom templates yet (using built-in defaults)</div>`;
  } catch (err) {
    toast(err.message, "err");
  }
}

$("retry-notifs-btn").addEventListener("click", async () => {
  try {
    const res = await api("/notifications/retry", { method: "POST" });
    toast(`Retried ${res.processed} pending notifications.`);
  } catch (err) {
    toast(err.message, "err");
  }
});

async function loadRefundRequests() {
  try {
    const items = await api("/refund-requests?limit=50");
    const tbody = $("refunds-body");
    if (!items.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="muted center">No pending refund requests</td></tr>`;
      return;
    }
    tbody.innerHTML = items
      .map(
        (r) => `
      <tr>
        <td class="mono small">${r.id}</td>
        <td class="mono small">${r.payment_id}</td>
        <td>${r.reason}</td>
        <td><span class="state-pill state-${r.status}">${r.status}</span></td>
        <td class="row-actions">
          <button class="btn btn-sm btn-primary" data-decide-id="${r.id}" data-approve="true">Approve</button>
          <button class="btn btn-sm btn-danger" data-decide-id="${r.id}" data-approve="false">Reject</button>
        </td>
      </tr>`
      )
      .join("");

    document.querySelectorAll("[data-decide-id]").forEach((b) => {
      b.addEventListener("click", async () => {
        try {
          await api(`/refund-requests/${b.dataset.decideId}/decision`, {
            method: "POST",
            body: JSON.stringify({ approve: b.dataset.approve === "true" }),
          });
          toast("Decision recorded!");
          loadRefundRequests();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });
  } catch (err) {
    toast(err.message, "err");
  }
}

$("refresh-refunds-btn").addEventListener("click", loadRefundRequests);
$("block-user-btn").addEventListener("click", async () => {
  const uid = $("control-user-id").value.trim();
  const reason = $("control-reason").value.trim() || "Blocked by staff";
  try {
    await api(`/accounts/${uid}/block`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    });
    toast("Account blocked.");
  } catch (err) {
    toast(err.message, "err");
  }
});
$("unblock-user-btn").addEventListener("click", async () => {
  const uid = $("control-user-id").value.trim();
  try {
    await api(`/accounts/${uid}/unblock`, { method: "POST" });
    toast("Account unblocked.");
  } catch (err) {
    toast(err.message, "err");
  }
});

// ---------- Admin Console ----------
async function loadAdminConsole() {
  try {
    const [rules, configs, audit, billers, kycPending, promotions] = await Promise.all([
      api("/fees/rules"),
      api("/admin/config"),
      api("/admin/audit?limit=25"),
      api("/billers"),
      api("/verification/requests"),
      api("/fees/promotions"),
    ]);

    const billerNameById = Object.fromEntries(billers.map((b) => [b.id, `${b.name} (${b.code})`]));

    const defaultFeeParams = {
      FIXED: { fee: "5.00" },
      PERCENTAGE: { rate: "0.02", minimum: "1.00" },
      TIERED: { threshold: "100.00", lower_fee: "3.00", upper_fee: "10.00" },
    };

    $("fee-rules-list").innerHTML = rules
      .map(
        (r) => `
      <div class="result-box" style="margin-top:0;">
        <div class="kv">
          <span><strong>${billerNameById[r.biller_id] || "Biller"}</strong></span>
          <code class="small muted">${r.biller_id}</code>
        </div>
        <div class="kv">
          <span>Strategy</span>
          <select data-fee-strategy="${r.id}">
            ${["FIXED", "PERCENTAGE", "TIERED"]
              .map(
                (s) =>
                  `<option value="${s}" ${s === r.strategy_type ? "selected" : ""}>${s}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="inline-form" style="margin-top:0.5rem;">
          <input type="text" data-fee-params="${r.id}" value='${JSON.stringify(r.parameters)}' />
          <button class="btn btn-sm btn-outline" data-save-fee="${r.id}">Update</button>
        </div>
      </div>`
      )
      .join("");

    document.querySelectorAll("[data-fee-strategy]").forEach((sel) => {
      sel.addEventListener("change", () => {
        const id = sel.dataset.feeStrategy;
        const input = document.querySelector(`[data-fee-params="${id}"]`);
        input.value = JSON.stringify(defaultFeeParams[sel.value]);
      });
    });

    document.querySelectorAll("[data-save-fee]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.saveFee;
        const strategy = document.querySelector(`[data-fee-strategy="${id}"]`).value;
        const raw = document.querySelector(`[data-fee-params="${id}"]`).value;
        try {
          await api(`/fees/rules/${id}`, {
            method: "PUT",
            body: JSON.stringify({
              strategy_type: strategy,
              parameters: JSON.parse(raw),
            }),
          });
          toast("Fee rule updated!");
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    $("config-list").innerHTML = configs.length
      ? configs
          .map(
            (c) => `<div class="kv"><code>${c.setting_key}</code><span>${c.setting_value}</span></div>`
          )
          .join("")
      : `<div class="muted small">No config settings yet</div>`;

    const billerOptions = billers
      .map((b) => `<option value="${b.id}">${b.name} (${b.code})</option>`)
      .join("");
    $("recon-biller-id").innerHTML = billerOptions;
    $("svc-biller-id").innerHTML = billerOptions;
    $("promo-biller-id").innerHTML = billerOptions;
    const todayIso = new Date().toISOString().slice(0, 10);
    if (!$("recon-date").value) {
      $("recon-date").value = todayIso;
    }
    if (!$("promo-start").value) {
      $("promo-start").value = todayIso;
    }
    if (!$("promo-end").value) {
      $("promo-end").value = todayIso;
    }

    $("promotions-list").innerHTML = promotions.length
      ? promotions
          .map(
            (p) => `
          <div class="result-box" style="margin-top:0;">
            <div class="kv">
              <span><strong>${billerNameById[p.biller_id] || p.biller_id}</strong></span>
              <button class="btn btn-sm btn-danger" data-del-promo="${p.id}">Delete</button>
            </div>
            <div class="small muted">${p.start_date} &rarr; ${p.end_date}</div>
          </div>`
          )
          .join("")
      : `<div class="muted small">No promotions configured</div>`;

    document.querySelectorAll("[data-del-promo]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api(`/fees/promotions/${btn.dataset.delPromo}`, { method: "DELETE" });
          toast("Promotion deleted!");
          loadAdminConsole();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    $("kyc-pending-list").innerHTML = kycPending.length
      ? kycPending
          .map(
            (k) => `
          <div class="result-box" style="margin-top:0;">
            <div><strong>${k.identity_type}</strong> — <span class="mono small">${k.user_id}</span></div>
            <div class="row-actions" style="margin-top:0.5rem;">
              <button class="btn btn-sm btn-primary" data-kyc-id="${k.id}" data-kyc-dec="APPROVED">Approve</button>
              <button class="btn btn-sm btn-danger" data-kyc-id="${k.id}" data-kyc-dec="REJECTED">Reject</button>
            </div>
          </div>`
          )
          .join("")
      : `<div class="muted small">No pending KYC requests</div>`;

    document.querySelectorAll("[data-kyc-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api(`/verification/requests/${btn.dataset.kycId}/review`, {
            method: "POST",
            body: JSON.stringify({ decision: btn.dataset.kycDec }),
          });
          toast(`KYC ${btn.dataset.kycDec}!`);
          loadAdminConsole();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    const auditBody = $("audit-body");
    auditBody.innerHTML = audit.items.length
      ? audit.items
          .map(
            (a) => `
          <tr>
            <td><strong>${a.action}</strong></td>
            <td class="mono small">${a.actor_id || "-"}</td>
            <td class="small">${a.entity_type} (${a.entity_id || "-"})</td>
            <td class="small muted">${new Date(a.created_at).toLocaleString()}</td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="4" class="muted center">No audit records</td></tr>`;
  } catch (err) {
    toast(err.message, "err");
  }
}

$("refresh-admin-btn").addEventListener("click", loadAdminConsole);
$("config-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const key = $("cfg-key").value.trim().toUpperCase();
  try {
    await api(`/admin/config/${encodeURIComponent(key)}`, {
      method: "PUT",
      body: JSON.stringify({ setting_value: $("cfg-val").value.trim() }),
    });
    toast("Config saved!");
    $("cfg-key").value = "";
    $("cfg-val").value = "";
    loadAdminConsole();
  } catch (err) {
    toast(err.message, "err");
  }
});

$("recon-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api("/admin/reconciliation/reports", {
      method: "POST",
      body: JSON.stringify({
        biller_id: $("recon-biller-id").value,
        file_date: $("recon-date").value,
        file_name: $("recon-filename").value.trim(),
        content: $("recon-csv").value,
      }),
    });
    const box = $("recon-result");
    box.classList.remove("hidden");
    box.innerHTML = `
      <div><strong>Report ID:</strong> <span class="mono">${res.id}</span></div>
      <div><strong>Status:</strong> ${res.status} | <strong>Differences:</strong> ${res.differences.length}</div>
      <pre class="small mono" style="margin:0.5rem 0 0; overflow:auto;">${JSON.stringify(res.differences, null, 2)}</pre>
    `;
    toast("Reconciliation report created!");
  } catch (err) {
    toast(err.message, "err");
  }
});

$("create-agent-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/agents", {
      method: "POST",
      body: JSON.stringify({
        full_name: $("agent-name").value.trim(),
        phone_number: $("agent-phone").value.trim(),
        email: $("agent-email").value.trim(),
        password: $("agent-pass").value,
      }),
    });
    toast("Agent created!");
    e.target.reset();
  } catch (err) {
    toast(err.message, "err");
  }
});

$("create-biller-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/admin/billers", {
      method: "POST",
      body: JSON.stringify({
        code: $("biller-code").value.trim(),
        name: $("biller-name").value.trim(),
        protocol: $("biller-protocol").value,
        base_url: $("biller-url").value.trim(),
      }),
    });
    toast("Biller added!");
    e.target.reset();
    loadAdminConsole();
  } catch (err) {
    toast(err.message, "err");
  }
});

$("create-service-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const fields = $("svc-fields")
      .value.split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    await api("/admin/biller-services", {
      method: "POST",
      body: JSON.stringify({
        biller_id: $("svc-biller-id").value,
        code: $("svc-code").value.trim(),
        name: $("svc-name").value.trim(),
        service_type: $("svc-type").value.trim(),
        required_fields: fields,
        min_amount: Number($("svc-min").value),
        max_amount: Number($("svc-max").value),
      }),
    });
    toast("Biller service added!");
    e.target.reset();
  } catch (err) {
    toast(err.message, "err");
  }
});

$("template-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/notifications/templates", {
      method: "POST",
      body: JSON.stringify({
        code: $("tpl-code").value.trim(),
        channel: $("tpl-channel").value,
        body: $("tpl-body").value,
      }),
    });
    toast("Notification template saved!");
  } catch (err) {
    toast(err.message, "err");
  }
});

$("promotion-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/fees/promotions", {
      method: "POST",
      body: JSON.stringify({
        biller_id: $("promo-biller-id").value,
        start_date: $("promo-start").value,
        end_date: $("promo-end").value,
      }),
    });
    toast("Promotion added!");
    loadAdminConsole();
  } catch (err) {
    toast(err.message, "err");
  }
});

// Init
if (state.token && state.user) {
  enterApp();
}
