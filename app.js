(() => {
  const config = window.KHATA_API_CONFIG || {};
  const configuredUrl = String(config.baseUrl || "").trim().replace(/\/+$/, "");
  const sessionKey = "khataApiToken";
  let apiBaseUrl = "";
  let currentToken = null;
  let currentPhone = "";
  let currentAccount = null;
  let selectedCustomer = "";
  let editingIndex = -1;
  let editingCustomerId = null;

  try {
    const url = new URL(configuredUrl);
    const secure = url.protocol === "https:";
    const localDev = url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname);
    if ((secure || localDev) && url.origin === configuredUrl) apiBaseUrl = url.origin;
  } catch {
    apiBaseUrl = "";
  }

  function showMessage(id, text, isError = true) {
    const element = document.getElementById(id);
    element.textContent = text;
    element.style.color = isError ? "var(--red)" : "var(--green)";
  }

  async function api(path, { method = "GET", body, auth = true } = {}) {
    if (!apiBaseUrl) throw new Error("Set the backend URL in api-config.js and reload.");
    const headers = {};
    if (auth && currentToken) headers.Authorization = "Bearer " + currentToken;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const response = await fetch(apiBaseUrl + path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body)
    });
    const text = await response.text();
    let data = null;
    if (text) {
      try { data = JSON.parse(text); }
      catch { data = text; }
    }
    if (response.status === 401 && auth) {
      clearSession();
      throw new Error("Your session expired. Request a new sign-in code.");
    }
    if (!response.ok) {
      const detail = data?.detail;
      throw new Error(Array.isArray(detail) ? detail.map(item => item.msg).join(", ") : detail || "Request failed (" + response.status + ").");
    }
    return data;
  }

  function clearSession() {
    currentToken = null;
    currentPhone = "";
    currentAccount = null;
    sessionStorage.removeItem(sessionKey);
    sessionStorage.removeItem("khataPhone");
  }

  async function requestOtp() {
    const phone = document.getElementById("loginPhone").value.trim();
    if (!phone) {
      showMessage("authMessage", "Enter your phone number.");
      return;
    }
    try {
      const result = await api("/auth/request-otp", { method: "POST", body: { phone }, auth: false });
      currentPhone = phone;
      document.getElementById("loginFields").classList.add("hidden");
      document.getElementById("otpFields").classList.remove("hidden");
      document.getElementById("authSubtitle").textContent = "Enter the one-time code sent to " + phone + ".";
      document.getElementById("loginOtp").focus();
      if (result.dev_otp) {
        showMessage("authMessage", "Development OTP: " + result.dev_otp, false);
      } else {
        showMessage("authMessage", "A sign-in code was requested.", false);
      }
    } catch (error) {
      showMessage("authMessage", error.message);
    }
  }

  async function verifyOtp() {
    const otp = document.getElementById("loginOtp").value.trim();
    if (!/^\d{6}$/.test(otp)) {
      showMessage("authMessage", "Enter the 6-digit code.");
      return;
    }
    try {
      const result = await api("/auth/verify-otp", {
        method: "POST",
        body: { phone: currentPhone, otp },
        auth: false
      });
      currentToken = result.token;
      sessionStorage.setItem(sessionKey, currentToken);
      try {
        await loadDashboard();
      } catch (error) {
        clearSession();
        resetOtpFlow();
        throw error;
      }
    } catch (error) {
      showMessage("authMessage", error.message);
    }
  }

  function resetOtpFlow() {
    document.getElementById("loginFields").classList.remove("hidden");
    document.getElementById("otpFields").classList.add("hidden");
    document.getElementById("loginOtp").value = "";
    document.getElementById("authSubtitle").textContent = "Sign in using a one-time code sent to your phone.";
    showMessage("authMessage", "");
  }

  async function logout() {
    clearSession();
    document.getElementById("auth").classList.remove("hidden");
    document.getElementById("dashboard").classList.add("hidden");
    document.getElementById("loginOtp").value = "";
    resetOtpFlow();
  }

  async function loadDashboard() {
    const [business, summary, customers, transactions] = await Promise.all([
      api("/business"),
      api("/dashboard"),
      api("/customers"),
      api("/transactions")
    ]);
    currentAccount = {
      business,
      summary,
      customers,
      transactions: transactions.map(item => ({
        ...item,
        amount: Number(item.amount),
        date: formatDate(item.txn_date)
      }))
    };
    currentPhone = currentPhone || sessionStorage.getItem("khataPhone") || "";
    if (currentPhone) sessionStorage.setItem("khataPhone", currentPhone);
    document.getElementById("auth").classList.add("hidden");
    document.getElementById("dashboard").classList.remove("hidden");
    document.getElementById("sidebarName").textContent = business.name || "My Shop";
    document.getElementById("sidebarPhone").textContent = currentPhone || "Phone account";
    document.getElementById("avatar").textContent = (business.name || "My Shop").split(/\s+/).map(item => item[0]).join("").slice(0, 2).toUpperCase();
    navigateTo("overview");
    renderTransactions();
  }

  function navigateTo(view, button, keepCustomerFilter = false) {
    if (!keepCustomerFilter) selectedCustomer = "";
    document.querySelectorAll(".nav button").forEach(item => item.classList.remove("active"));
    if (button) button.classList.add("active");
    else {
      const navButton = Array.from(document.querySelectorAll(".nav button"))
        .find(item => item.title.toLowerCase().replace(/\s+/g, "-") === view);
      if (navButton) navButton.classList.add("active");
    }
    document.getElementById("overviewStats").classList.toggle("hidden", view !== "overview");
    document.querySelectorAll(".overview-only").forEach(item => item.classList.toggle("hidden", view !== "overview"));
    document.getElementById("transactionPanel").classList.toggle("hidden", view !== "overview" && view !== "transactions");
    document.getElementById("customerPanel").classList.toggle("hidden", view !== "customers");
    document.getElementById("creditScorePanel").classList.toggle("hidden", view !== "credit-score");
    document.getElementById("reportsPanel").classList.toggle("hidden", view !== "reports");
    document.getElementById("settingsPanel").classList.toggle("hidden", view !== "settings");
    document.getElementById("addTransactionButton").classList.toggle("hidden", ["credit-score", "reports", "settings"].includes(view));
    document.getElementById("searchControl").classList.toggle("hidden", ["credit-score", "reports", "settings"].includes(view));
    const businessName = currentAccount?.business.name || "My Shop";
    const content = {
      overview: ["Good morning, " + businessName, "Your customer balances and ledger activity."],
      customers: ["Customers", "Manage customer profiles, balances, and statements."],
      transactions: ["Ledger entries", "Record credit given and payments received."],
      "credit-score": ["Credit score", "Real credit bureau scores are not connected to this service."],
      reports: ["Reports", "Review and export your ledger activity."],
      settings: ["Business settings", "Update your business profile and UPI details."]
    }[view] || ["Dashboard", ""];
    document.getElementById("pageHeading").textContent = content[0];
    document.getElementById("pageSubtitle").textContent = content[1];
    if (view === "settings") renderSettings();
    renderTransactions();
    renderReports();
    renderCreditScore();
  }

  function openModal(index = -1) {
    editingIndex = index;
    const customers = currentAccount.customers;
    const select = document.getElementById("transactionCustomer");
    select.innerHTML = '<option value="">Select a customer</option>';
    customers.forEach(customer => {
      const option = document.createElement("option");
      option.value = customer.id;
      option.textContent = customer.name + (customer.phone ? " · " + customer.phone : "");
      select.appendChild(option);
    });
    document.getElementById("modalTitle").textContent = index < 0 ? "New ledger entry" : "Edit ledger entry";
    document.getElementById("saveTransactionButton").textContent = index < 0 ? "Save entry" : "Save changes";
    showMessage("transactionMessage", "");
    if (index >= 0) {
      const item = currentAccount.transactions[index];
      select.value = String(item.customer_id);
      document.getElementById("description").value = item.note || "";
      document.getElementById("amount").value = item.amount;
      document.getElementById("entryType").value = item.kind;
      document.getElementById("transactionDate").value = item.txn_date;
    } else {
      select.value = "";
      document.getElementById("description").value = "";
      document.getElementById("amount").value = "";
      document.getElementById("entryType").value = "given";
      document.getElementById("transactionDate").value = todayIso();
      document.getElementById("sendSms").checked = false;
    }
    document.getElementById("transactionModal").classList.remove("hidden");
  }

  function closeModal() {
    document.getElementById("transactionModal").classList.add("hidden");
    editingIndex = -1;
  }

  async function addTransaction() {
    const customerId = document.getElementById("transactionCustomer").value;
    const note = document.getElementById("description").value.trim();
    const amount = Number(document.getElementById("amount").value);
    const kind = document.getElementById("entryType").value;
    const txnDate = document.getElementById("transactionDate").value;
    if (!customerId || !note || !Number.isFinite(amount) || amount <= 0 || !txnDate) {
      showMessage("transactionMessage", "Choose a customer and enter a note, valid amount, and date.");
      return;
    }
    const body = { kind, amount, note, txn_date: txnDate, send_sms: document.getElementById("sendSms").checked };
    const endpoint = editingIndex < 0
      ? "/customers/" + encodeURIComponent(customerId) + "/transactions"
      : "/transactions/" + encodeURIComponent(currentAccount.transactions[editingIndex].id);
    const method = editingIndex < 0 ? "POST" : "PUT";
    try {
      const result = await api(endpoint, { method, body });
      closeModal();
      await loadDashboard();
      if (result.sms === "provider_unconfigured") {
        document.getElementById("pageSubtitle").textContent = "Entry saved. SMS was not sent because no provider is configured.";
      }
    } catch (error) {
      showMessage("transactionMessage", error.message);
    }
  }

  async function deleteTransaction(index) {
    if (!confirm("Delete this ledger entry? It will be soft-deleted and excluded from balances.")) return;
    try {
      await api("/transactions/" + encodeURIComponent(currentAccount.transactions[index].id), { method: "DELETE" });
      await loadDashboard();
    } catch (error) {
      alert("Could not delete the entry: " + error.message);
    }
  }

  function openCustomerModal(customerId = null) {
    editingCustomerId = customerId;
    const customer = customerId && currentAccount.customers.find(item => String(item.id) === String(customerId));
    document.getElementById("customerModalTitle").textContent = customer ? "Edit customer" : "Add customer";
    document.getElementById("newCustomerName").value = customer?.name || "";
    document.getElementById("newCustomerPhone").value = customer?.phone || "";
    document.getElementById("newCustomerDueDate").value = customer?.due_date || "";
    showMessage("customerMessage", "");
    document.getElementById("customerModal").classList.remove("hidden");
  }

  function closeCustomerModal() {
    document.getElementById("customerModal").classList.add("hidden");
    editingCustomerId = null;
  }

  async function addCustomer() {
    const name = document.getElementById("newCustomerName").value.trim();
    const phone = document.getElementById("newCustomerPhone").value.trim();
    const dueDate = document.getElementById("newCustomerDueDate").value || null;
    if (!name) {
      showMessage("customerMessage", "Enter a customer name.");
      return;
    }
    try {
      const customer = { name, phone: phone || null, due_date: dueDate };
      await api(editingCustomerId ? "/customers/" + editingCustomerId : "/customers", {
        method: editingCustomerId ? "PUT" : "POST",
        body: customer
      });
      closeCustomerModal();
      await loadDashboard();
      navigateTo("customers");
    } catch (error) {
      showMessage("customerMessage", error.message);
    }
  }

  async function deleteCustomer(customerId) {
    if (!confirm("Archive this customer? Their ledger will be hidden but retained in the database.")) return;
    try {
      await api("/customers/" + encodeURIComponent(customerId), { method: "DELETE" });
      await loadDashboard();
      navigateTo("customers");
    } catch (error) {
      alert("Could not archive the customer: " + error.message);
    }
  }

  async function downloadStatement(customerId, format) {
    try {
      const response = await fetch(apiBaseUrl + "/customers/" + encodeURIComponent(customerId) + "/statement." + format, {
        headers: { Authorization: "Bearer " + currentToken }
      });
      if (response.status === 401) {
        clearSession();
        throw new Error("Your session expired. Request a new sign-in code.");
      }
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.detail || "Statement download failed.");
      }
      const blob = await response.blob();
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "customer-statement-" + customerId + "." + format;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (error) {
      alert(error.message);
    }
  }

  function renderTransactions() {
    if (!currentAccount) return;
    const rows = currentAccount.transactions;
    const query = document.getElementById("searchInput").value.trim().toLowerCase();
    const filtered = rows.filter(item => {
      const matchesSearch = (item.customer_name || "").toLowerCase().includes(query) ||
        (item.note || "").toLowerCase().includes(query) ||
        item.kind.includes(query);
      return matchesSearch && (!selectedCustomer || String(item.customer_id) === String(selectedCustomer));
    });
    const received = rows.reduce((sum, item) => sum + (item.kind === "received" ? item.amount : 0), 0);
    const overdue = currentAccount.customers.reduce((sum, customer) => {
      return dueStatus(customer) === "Overdue" ? sum + Math.max(0, Number(customer.balance)) : sum;
    }, 0);
    document.getElementById("received").textContent = formatCurrency(received);
    document.getElementById("receivable").textContent = formatCurrency(currentAccount.summary.to_receive);
    document.getElementById("toGive").textContent = formatCurrency(currentAccount.summary.to_give);
    document.getElementById("overdue").textContent = formatCurrency(overdue);

    const tbody = document.getElementById("transactions");
    tbody.innerHTML = "";
    if (!filtered.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty-row">No ledger entries found.</td></tr>';
    } else {
      filtered.forEach(item => {
        const index = rows.indexOf(item);
        const row = document.createElement("tr");
        const status = item.kind === "received" ? "Paid" : item.due_date && item.due_date < todayIso() ? "Overdue" : "Pending";
        const kindLabel = item.kind === "given" ? "Credit given" : "Payment received";
        const signedAmount = (item.kind === "given" ? "+" : "−") + formatCurrency(item.amount);
        row.innerHTML =
          '<td><div class="customer"><span class="avatar">' + escapeHtml(initials(item.customer_name)) + '</span><strong>' + escapeHtml(item.customer_name) + '</strong></div></td>' +
          '<td>' + escapeHtml(item.note || "") + '</td>' +
          '<td><strong>' + signedAmount + '</strong></td>' +
          '<td>' + escapeHtml(formatDate(item.txn_date)) + '</td>' +
          '<td><span class="status ' + status.toLowerCase() + '">' + kindLabel + ' · ' + status + '</span></td>' +
          '<td><div class="row-actions"><button onclick="openModal(' + index + ')">Edit</button><button class="delete-action" onclick="deleteTransaction(' + index + ')">Delete</button></div></td>';
        tbody.appendChild(row);
      });
    }

    const activityList = document.getElementById("activityList");
    activityList.innerHTML = "";
    rows.slice(0, 3).forEach(item => {
      const activity = document.createElement("div");
      activity.className = "activity-item";
      const signedAmount = (item.kind === "given" ? "+" : "−") + formatCurrency(item.amount);
      activity.innerHTML = '<div class="activity-avatar">' + escapeHtml(initials(item.customer_name)) + '</div><div class="activity-info"><strong>' + escapeHtml(item.customer_name) + '</strong><small>' + escapeHtml(item.note || "") + '</small></div><div class="activity-amount">' + signedAmount + '<small>' + (item.kind === "given" ? "Credit given" : "Payment received") + '</small></div>';
      activityList.appendChild(activity);
    });

    const balances = new Map();
    rows.forEach(item => {
      const balance = balances.get(item.customer_id) || { entries: 0, given: 0 };
      balance.entries++;
      if (item.kind === "given") balance.given += item.amount;
      balances.set(item.customer_id, balance);
    });
    const customerBody = document.getElementById("customers");
    customerBody.innerHTML = "";
    const visibleCustomers = currentAccount.customers.filter(customer => customer.name.toLowerCase().includes(query));
    if (!visibleCustomers.length) {
      customerBody.innerHTML = '<tr><td colspan="5" class="empty-row">' +
        (currentAccount.customers.length ? "No customers found." : "No customers yet. Add a customer to get started.") +
        "</td></tr>";
    }
    visibleCustomers.forEach(customer => {
      const stats = balances.get(customer.id) || { entries: 0, given: 0 };
      const row = document.createElement("tr");
      row.innerHTML =
        '<td><strong>' + escapeHtml(customer.name) + '</strong><br><small>' + escapeHtml(customer.phone || "No phone added") + '</small></td>' +
        '<td>' + stats.entries + '</td><td>' + formatCurrency(stats.given) + '</td>' +
        '<td>' + formatCurrency(customer.balance) + '</td>' +
        '<td><div class="row-actions">' +
        '<button onclick="openCustomerModal(' + customer.id + ')">Edit</button>' +
        '<button class="customer-link" onclick="viewCustomerTransactions(' + customer.id + ')">Ledger</button>' +
        '<button class="customer-link" onclick="downloadStatement(' + customer.id + ', \'csv\')">CSV</button>' +
        '<button class="customer-link" onclick="downloadStatement(' + customer.id + ', \'pdf\')">PDF</button>' +
        '<button class="delete-action" onclick="deleteCustomer(' + customer.id + ')">Archive</button>' +
        "</div></td>";
      customerBody.appendChild(row);
    });
    renderCashFlow(rows);
  }

  function renderCashFlow(rows) {
    const days = Array.from({ length: 7 }, (_, index) => {
      const date = new Date();
      date.setHours(0, 0, 0, 0);
      date.setDate(date.getDate() - (6 - index));
      return { date, given: 0, received: 0 };
    });
    rows.forEach(item => {
      const entryDate = parseDate(item.txn_date);
      const day = days.find(value => value.date.toDateString() === entryDate.toDateString());
      if (!day) return;
      if (item.kind === "received") day.received += item.amount;
      else day.given += item.amount;
    });
    const max = Math.max(0, ...days.flatMap(day => [day.given, day.received]));
    const bars = document.getElementById("chartBars");
    const labels = document.getElementById("chartLabels");
    bars.innerHTML = "";
    labels.innerHTML = "";
    days.forEach(day => {
      const group = document.createElement("div");
      group.className = "bar-group";
      [[day.given, "bar light", "Credit given"], [day.received, "bar receive", "Payments received"]].forEach(([amount, className, label]) => {
        const bar = document.createElement("div");
        bar.className = className;
        bar.style.height = max ? Math.max(4, Number(amount) / max * 88) + "%" : "0%";
        bar.style.visibility = Number(amount) ? "visible" : "hidden";
        bar.title = label + ": " + formatCurrency(amount);
        group.appendChild(bar);
      });
      bars.appendChild(group);
      const label = document.createElement("span");
      label.textContent = day.date.toLocaleDateString("en-IN", { weekday: "short" });
      labels.appendChild(label);
    });
  }

  function renderReports() {
    if (!currentAccount) return;
    const entries = getReportTransactions();
    const received = entries.reduce((sum, item) => sum + (item.kind === "received" ? item.amount : 0), 0);
    const outstanding = getOutstanding(entries);
    document.getElementById("reportCount").textContent = entries.length;
    document.getElementById("reportReceived").textContent = formatCurrency(received);
    document.getElementById("reportOutstanding").textContent = formatCurrency(outstanding);
    const body = document.getElementById("reportTransactions");
    body.innerHTML = "";
    if (!entries.length) {
      body.innerHTML = '<tr><td colspan="6" class="empty-row">No entries in this period.</td></tr>';
      return;
    }
    entries.forEach(item => {
      const row = document.createElement("tr");
      const kind = item.kind === "given" ? "Credit given" : "Payment received";
      const status = item.kind === "received" ? "Paid" : item.due_date && item.due_date < todayIso() ? "Overdue" : "Pending";
      const signedAmount = (item.kind === "given" ? "+" : "−") + formatCurrency(item.amount);
      row.innerHTML =
        "<td>" + escapeHtml(formatDate(item.txn_date)) + "</td>" +
        "<td>" + escapeHtml(item.customer_name) + "</td>" +
        "<td>" + escapeHtml(item.note || "") + "</td>" +
        "<td>" + kind + "</td><td><strong>" + signedAmount + "</strong></td>" +
        '<td><span class="status ' + status.toLowerCase() + '">' + status + "</span></td>";
      body.appendChild(row);
    });
  }

  function getReportTransactions() {
    const entries = currentAccount.transactions;
    const period = document.getElementById("reportPeriod").value;
    if (period === "all") return entries;
    const cutoff = new Date();
    cutoff.setDate(cutoff.getDate() - Number(period) + 1);
    const from = cutoff.toISOString().slice(0, 10);
    const today = todayIso();
    return entries.filter(item => item.txn_date >= from && item.txn_date <= today);
  }

  function getOutstanding(entries) {
    const balances = new Map();
    entries.forEach(item => {
      const amount = item.kind === "given" ? item.amount : -item.amount;
      balances.set(item.customer_id, (balances.get(item.customer_id) || 0) + amount);
    });
    return Array.from(balances.values()).reduce((sum, amount) => sum + Math.max(0, amount), 0);
  }

  function downloadReport() {
    if (!currentAccount) return;
    const rows = getReportTransactions();
    const csvCell = value => {
      const text = String(value ?? "").replace(/^[=+\-@\t\r]/, "'$&");
      return '"' + text.replace(/"/g, '""') + '"';
    };
    const csv = [["Date", "Customer", "Note", "Entry type", "Amount (INR)"],
      ...rows.map(item => [item.txn_date, item.customer_name, item.note, item.kind, item.amount])]
      .map(row => row.map(csvCell).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "khata-ledger-report.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function renderCreditScore() {
    document.getElementById("creditScoreValue").textContent = "—";
  }

  function renderSettings() {
    const business = currentAccount.business;
    document.getElementById("settingsName").value = business.name || "";
    document.getElementById("settingsCategory").value = business.category || "";
    document.getElementById("settingsLanguage").value = business.language || "en";
    document.getElementById("settingsUpiId").value = business.upi_id || "";
    showMessage("settingsMessage", "");
  }

  async function saveSettings(event) {
    event.preventDefault();
    const body = {
      name: document.getElementById("settingsName").value.trim(),
      category: document.getElementById("settingsCategory").value.trim() || null,
      language: document.getElementById("settingsLanguage").value,
      upi_id: document.getElementById("settingsUpiId").value.trim() || null
    };
    try {
      currentAccount.business = await api("/business", { method: "PUT", body });
      document.getElementById("sidebarName").textContent = body.name;
      document.getElementById("avatar").textContent = initials(body.name);
      showMessage("settingsMessage", "Business profile saved.", false);
    } catch (error) {
      showMessage("settingsMessage", error.message);
    }
  }

  function viewCustomerTransactions(customerId) {
    selectedCustomer = String(customerId);
    navigateTo("transactions", null, true);
  }

  function dueStatus(customer) {
    if (Number(customer.balance) <= 0) return "Paid";
    return customer.due_date && customer.due_date < todayIso() ? "Overdue" : "Pending";
  }

  function todayIso() {
    const date = new Date();
    return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  }

  function parseDate(value) {
    if (!value) return new Date(NaN);
    return new Date(value.length === 10 ? value + "T00:00:00" : value);
  }

  function formatDate(value) {
    const date = parseDate(value);
    return Number.isNaN(date.getTime()) ? "" : date.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
  }

  function initials(value) {
    return String(value || "Customer").trim().split(/\s+/).map(item => item[0] || "").join("").slice(0, 2).toUpperCase();
  }

  function formatCurrency(amount) {
    return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(Number(amount) || 0);
  }

  function escapeHtml(value) {
    const element = document.createElement("div");
    element.textContent = String(value ?? "");
    return element.innerHTML;
  }

  async function initializeApp() {
    if (!apiBaseUrl) {
      showMessage("authMessage", "Configure the FastAPI URL in api-config.js before signing in.");
      return;
    }
    currentToken = sessionStorage.getItem(sessionKey);
    currentPhone = sessionStorage.getItem("khataPhone") || "";
    if (!currentToken) return;
    try {
      await loadDashboard();
    } catch (error) {
      clearSession();
      showMessage("authMessage", error.message);
    }
  }

  Object.assign(window, {
    requestOtp, verifyOtp, resetOtpFlow, logout, navigateTo, openModal, closeModal,
    addTransaction, deleteTransaction, openCustomerModal, closeCustomerModal, addCustomer,
    deleteCustomer, downloadStatement, renderTransactions, renderReports, downloadReport, saveSettings,
    viewCustomerTransactions
  });
  initializeApp();
})();
