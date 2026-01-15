/* Minimal API console (no frameworks). */
const $ = (id) => document.getElementById(id);

const storageKeys = {
  baseUrl: "pn_ui_baseUrl",
  token: "pn_ui_token",
  xUserId: "pn_ui_xUserId",
  botSecret: "pn_ui_botSecret",
};

const endpoints = [
  // Auth
  { id: "bootstrapAdmin", label: "POST /auth/bootstrap-admin — Создать первого admin", method: "POST", path: "/auth/bootstrap-admin",
    example: { full_name: "Admin", email: "admin@example.com", password: "admin123" }, auth: "none" },
  { id: "login", label: "POST /auth/login — Логин и JWT", method: "POST", path: "/auth/login",
    example: { email: "admin@example.com", password: "admin123" }, auth: "none" },

  // Users
  { id: "createUser", label: "POST /users — Создать пользователя (admin)", method: "POST", path: "/users",
    example: { full_name: "Dr. House", email: "house@example.com", password: "house123", role: "doctor", telegram_chat_id: null }, auth: "jwt" },
  { id: "listUsers", label: "GET /users — Список пользователей (admin)", method: "GET", path: "/users",
    example: null, auth: "jwt" },
  { id: "updateUser", label: "PATCH /users/{user_id} — Обновить пользователя (admin)", method: "PATCH", path: "/users/{user_id}",
    params: ["user_id"], example: { is_active: true, telegram_chat_id: "123456789" }, auth: "jwt" },

  // Patients
  { id: "createPatient", label: "POST /patients — Создать пациента (doctor/admin)", method: "POST", path: "/patients",
    example: { full_name: "John Doe", dob: "1980-01-01" }, auth: "jwt" },
  { id: "listPatients", label: "GET /patients — Список пациентов", method: "GET", path: "/patients",
    example: null, auth: "jwt" },
  { id: "getPatient", label: "GET /patients/{patient_id} — Карточка пациента", method: "GET", path: "/patients/{patient_id}",
    params: ["patient_id"], example: null, auth: "jwt" },
  { id: "addPatientLink", label: "POST /patients/{patient_id}/links — Привязать пользователя к пациенту", method: "POST", path: "/patients/{patient_id}/links",
    params: ["patient_id"], example: { user_id: 3, relation: "nurse" }, auth: "jwt" },
  { id: "bindTelegram", label: "POST /patients/{patient_id}/bind-telegram — Привязать Telegram (только если user(role=patient) уже есть)", method: "POST", path: "/patients/{patient_id}/bind-telegram",
    params: ["patient_id"], example: { telegram_chat_id: "123456789" }, auth: "jwt" },
  { id: "tgInvite", label: "POST /patients/{patient_id}/telegram-invite — Инвайт для Telegram (token)", method: "POST", path: "/patients/{patient_id}/telegram-invite",
    params: ["patient_id"], example: { ttl_minutes: 1440 }, auth: "jwt" },


  { id: "deletePatientLink", label: "DELETE /patients/{patient_id}/links/{link_id} — Удалить привязку", method: "DELETE", path: "/patients/{patient_id}/links/{link_id}",
    params: ["patient_id","link_id"], example: null, auth: "jwt" },

  // PN dictionary
  { id: "createEmulsion", label: "POST /pn/lipid-emulsions — Добавить эмульсию", method: "POST", path: "/pn/lipid-emulsions",
    example: { name: "Example Lipid 20%", kcal_per_ml: 2.0 }, auth: "jwt" },
  { id: "listEmulsions", label: "GET /pn/lipid-emulsions — Список эмульсий", method: "GET", path: "/pn/lipid-emulsions",
    example: null, auth: "jwt" },

  // Orders
  { id: "createOrder", label: "POST /pn/orders — Создать назначение (план)", method: "POST", path: "/pn/orders",
    example: {
      patient_id: 1,
      day: "2026-01-13",
      notes: null,
      components: [
        { type: "dextrose", grams: 200 },
        { type: "amino_acids", grams: 80 },
        { type: "lipids", ml: 250, lipid_emulsion_id: 1 }
      ]
    }, auth: "jwt" },
  { id: "listOrders", label: "GET /pn/orders — Список назначений", method: "GET", path: "/pn/orders",
    example: null, auth: "jwt" },
  { id: "todayOrder", label: "GET /pn/patients/{patient_id}/orders/today — Назначение на сегодня (без поиска order_id)", method: "GET", path: "/pn/patients/{patient_id}/orders/today",
    params: ["patient_id"], example: null, auth: "jwt" },
  { id: "getOrder", label: "GET /pn/orders/{order_id} — Получить назначение", method: "GET", path: "/pn/orders/{order_id}",
    params: ["order_id"], example: null, auth: "jwt" },
  { id: "updateOrder", label: "PUT /pn/orders/{order_id} — Редактировать draft", method: "PUT", path: "/pn/orders/{order_id}",
    params: ["order_id"], example: { notes: "обновлено", components: [{ type:"dextrose", grams: 180 }, { type:"amino_acids", grams: 80 }, { type:"lipids", ml: 200, lipid_emulsion_id: 1 }] }, auth: "jwt" },
  { id: "approveOrder", label: "POST /pn/orders/{order_id}/approve — Утвердить", method: "POST", path: "/pn/orders/{order_id}/approve",
    params: ["order_id"], example: null, auth: "jwt" },
  { id: "cancelOrder", label: "POST /pn/orders/{order_id}/cancel — Отменить", method: "POST", path: "/pn/orders/{order_id}/cancel",
    params: ["order_id"], example: null, auth: "jwt" },
  { id: "completeOrder", label: "POST /pn/orders/{order_id}/complete — Завершить", method: "POST", path: "/pn/orders/{order_id}/complete",
    params: ["order_id"], example: null, auth: "jwt" },
  { id: "patientView", label: "GET /pn/orders/{order_id}/patient-view — Короткий просмотр", method: "GET", path: "/pn/orders/{order_id}/patient-view",
    params: ["order_id"], example: null, auth: "jwt" },

  // Administrations
    { id: "addAdminByPatient", label: "POST /pn/patients/{patient_id}/administrations — Факт по пациенту+дню (без order_id)", method: "POST", path: "/pn/patients/{patient_id}/administrations",
    params: ["patient_id"], example: [
      { type: "dextrose", grams: 180, note: "частично" },
      { type: "amino_acids", grams: 80 },
      { type: "lipids", ml: 200, lipid_emulsion_id: 1, rate_ml_per_h: 20 }
    ], auth: "jwt" },
{ id: "addAdmin", label: "POST /pn/orders/{order_id}/administrations — Добавить факт (nurse)", method: "POST", path: "/pn/orders/{order_id}/administrations",
    params: ["order_id"], example: [
      { type: "dextrose", grams: 180, note: "частично" },
      { type: "amino_acids", grams: 80 },
      { type: "lipids", ml: 200, lipid_emulsion_id: 1, rate_ml_per_h: 20 }
    ], auth: "jwt" },
  { id: "listAdmin", label: "GET /pn/orders/{order_id}/administrations — Список фактов", method: "GET", path: "/pn/orders/{order_id}/administrations",
    params: ["order_id"], example: null, auth: "jwt" },

  // Summary
  { id: "summary", label: "GET /pn/orders/{order_id}/summary — План vs факт", method: "GET", path: "/pn/orders/{order_id}/summary",
    params: ["order_id"], example: null, auth: "jwt" },

  // Audit
    // Telegram bot
  { id: "botBind", label: "POST /telegram/bind — Бот: привязать Telegram по token", method: "POST", path: "/telegram/bind",
    example: { token: "PASTE_TOKEN_HERE", telegram_chat_id: "123456789", telegram_user_id: null, username: null, full_name: null }, auth: "none" },
  { id: "botMe", label: "GET /telegram/me?telegram_chat_id=... — Бот: кто я", method: "GET", path: "/telegram/me",
    example: null, auth: "none" },
  { id: "botStatus", label: "GET /telegram/status?telegram_chat_id=...&day=... — Бот: статус+ккал", method: "GET", path: "/telegram/status",
    example: null, auth: "none" },


{ id: "audit", label: "GET /audit — Журнал аудита (admin)", method: "GET", path: "/audit",
    example: null, auth: "jwt" },
];

function pretty(obj) {
  if (obj === null || obj === undefined) return "";
  return JSON.stringify(obj, null, 2);
}

function nowTime() {
  return new Date().toLocaleTimeString();
}

function getBaseUrl() {
  const v = $("baseUrl").value.trim();
  if (!v) return "";
  return v.replace(/\/$/, "");
}

function getToken() {
  return $("token").value.trim();
}

function getXUserId() {
  return $("xUserId").value.trim();
}

function getBotSecret() {
  return $("botSecret").value.trim();
}

function fillSelect() {
  const sel = $("endpointSelect");
  sel.innerHTML = "";
  endpoints.forEach((e) => {
    const opt = document.createElement("option");
    opt.value = e.id;
    opt.textContent = e.label;
    sel.appendChild(opt);
  });
}

function renderPathParams(ep) {
  const holder = $("pathParams");
  holder.innerHTML = "";
  const params = ep.params || [];
  if (!params.length) return;

  params.forEach((p) => {
    const row = document.createElement("div");
    row.className = "row";
    const label = document.createElement("span");
    label.textContent = p;
    const input = document.createElement("input");
    input.id = "pp_" + p;
    input.placeholder = p + " (например 1)";
    row.appendChild(label);
    row.appendChild(input);
    holder.appendChild(row);
  });
}

function resolvePath(ep) {
  let p = ep.path;
  (ep.params || []).forEach((name) => {
    const v = document.getElementById("pp_" + name)?.value?.trim();
    p = p.replace("{" + name + "}", encodeURIComponent(v || "{" + name + "}"));
  });
  const q = $("query").value.trim();
  if (q) p += (p.includes("?") ? "&" : "?") + q;
  return p;
}

function setEndpoint(ep) {
  $("method").value = ep.method;
  $("path").value = ep.path;
  $("query").value = "";
  renderPathParams(ep);
  $("body").value = ep.example ? pretty(ep.example) : "";
}

function currentEndpoint() {
  const id = $("endpointSelect").value;
  return endpoints.find((e) => e.id === id) || endpoints[0];
}

function saveSettings() {
  localStorage.setItem(storageKeys.baseUrl, $("baseUrl").value);
  localStorage.setItem(storageKeys.token, $("token").value);
  localStorage.setItem(storageKeys.xUserId, $("xUserId").value);
  localStorage.setItem(storageKeys.botSecret, $("botSecret").value);
}

function loadSettings() {
  $("baseUrl").value = localStorage.getItem(storageKeys.baseUrl) || "";
  $("token").value = localStorage.getItem(storageKeys.token) || "";
  $("xUserId").value = localStorage.getItem(storageKeys.xUserId) || "";
  $("botSecret").value = localStorage.getItem(storageKeys.botSecret) || "";
}

async function sendRequest(ep) {
  const base = getBaseUrl();
  const url = (base || "") + resolvePath(ep);

  const headers = {};
  const token = getToken();
  if (token) headers["Authorization"] = "Bearer " + token;

  const xuid = getXUserId();
  if (xuid) headers["X-User-Id"] = xuid;

  const botSecret = getBotSecret();
  if (botSecret) headers["X-Bot-Secret"] = botSecret;

  if (ep.method !== "GET" && ep.method !== "DELETE") {
    headers["Content-Type"] = "application/json";
  }

  let body = undefined;
  if (ep.method !== "GET" && ep.method !== "DELETE") {
    const raw = $("body").value.trim();
    if (raw) {
      try {
        body = JSON.stringify(JSON.parse(raw));
      } catch (e) {
        throw new Error("JSON body невалиден: " + e.message);
      }
    }
  }

  const t0 = performance.now();
  const resp = await fetch(url, { method: ep.method, headers, body });
  const t1 = performance.now();

  $("respStatus").textContent = resp.status + " " + resp.statusText;
  $("respTime").textContent = (t1 - t0).toFixed(0) + " ms (" + nowTime() + ")";

  const text = await resp.text();
  try {
    const obj = JSON.parse(text);
    $("resp").textContent = JSON.stringify(obj, null, 2);
  } catch {
    $("resp").textContent = text || "(empty)";
  }

  return { resp, text };
}

function buildCurl(ep) {
  const base = getBaseUrl() || window.location.origin;
  const url = base.replace(/\/$/, "") + resolvePath(ep);

  const parts = ["curl -i -X " + ep.method];
  const token = getToken();
  if (token) parts.push("-H " + JSON.stringify("Authorization: Bearer " + token));
  const xuid = getXUserId();
  if (xuid) parts.push("-H " + JSON.stringify("X-User-Id: " + xuid));
  const botSecret = getBotSecret();
  if (botSecret) parts.push("-H " + JSON.stringify("X-Bot-Secret: " + botSecret));
  if (ep.method !== "GET" && ep.method !== "DELETE") {
    parts.push("-H " + JSON.stringify("Content-Type: application/json"));
    const raw = $("body").value.trim();
    if (raw) parts.push("-d " + JSON.stringify(raw));
  }
  parts.push(JSON.stringify(url));
  return parts.join(" \\\n  ");
}

// Auth helpers
async function doBootstrap() {
  const payload = {
    full_name: $("bootName").value.trim(),
    email: $("bootEmail").value.trim(),
    password: $("bootPass").value.trim(),
  };
  $("endpointSelect").value = "bootstrapAdmin";
  setEndpoint(currentEndpoint());
  $("body").value = pretty(payload);

  await doSend();
}

async function doLogin() {
  const payload = {
    email: $("loginEmail").value.trim(),
    password: $("loginPass").value.trim(),
  };
  $("endpointSelect").value = "login";
  setEndpoint(currentEndpoint());
  $("body").value = pretty(payload);

  const { text } = await doSend(true);
  try {
    const obj = JSON.parse(text);
    if (obj.access_token) {
      $("token").value = obj.access_token;
      saveSettings();
      $("loginInfo").textContent = "JWT сохранён. Пользователь: " + (obj.user?.role || "—");
    } else {
      $("loginInfo").textContent = "";
    }
  } catch {
    $("loginInfo").textContent = "";
  }
}

async function doSend(silentThrow=false) {
  const ep = currentEndpoint();
  try {
    saveSettings();
    const res = await sendRequest(ep);
    return res;
  } catch (e) {
    $("respStatus").textContent = "Ошибка";
    $("respTime").textContent = nowTime();
    $("resp").textContent = String(e);
    if (!silentThrow) throw e;
    return { resp: null, text: "" };
  }
}

function init() {
  loadSettings();
  fillSelect();
  setEndpoint(endpoints[0]);

  $("endpointSelect").addEventListener("change", () => {
    setEndpoint(currentEndpoint());
  });

  $("btnSend").addEventListener("click", () => doSend());
  $("btnFillExample").addEventListener("click", () => {
    const ep = currentEndpoint();
    $("body").value = ep.example ? pretty(ep.example) : "";
  });

  $("btnCopyCurl").addEventListener("click", async () => {
    const ep = currentEndpoint();
    const c = buildCurl(ep);
    try {
      await navigator.clipboard.writeText(c);
      $("respStatus").textContent = "curl скопирован";
      $("respTime").textContent = nowTime();
    } catch {
      $("respStatus").textContent = "Не удалось скопировать curl";
      $("respTime").textContent = nowTime();
    }
  });

  $("btnSaveToken").addEventListener("click", () => {
    saveSettings();
    $("respStatus").textContent = "Сохранено";
    $("respTime").textContent = nowTime();
  });
  $("btnClearToken").addEventListener("click", () => {
    $("token").value = "";
    saveSettings();
    $("respStatus").textContent = "Токен очищен";
    $("respTime").textContent = nowTime();
  });

  $("btnBootstrap").addEventListener("click", () => doBootstrap());
  $("btnLogin").addEventListener("click", () => doLogin());
}

document.addEventListener("DOMContentLoaded", init);
