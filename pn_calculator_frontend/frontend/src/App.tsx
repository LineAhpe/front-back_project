import { type FormEvent, useEffect, useMemo, useState } from "react";
import * as QRCode from "qrcode";
import {
  approveOrder,
  cancelOrder,
  clearAuthToken,
  completeOrder,
  createLipidEmulsion,
  createOrder,
  createPatient,
  createPatientLink,
  createTelegramInvite,
  fetchPatientDetail,
  searchNurses,
  fetchLipidEmulsions,
  fetchOrder,
  fetchOrderSummary,
  fetchOrders,
  fetchPatients,
  getApiBaseUrl,
  login,
  previewOrderKcal,
  setAuthToken,
  updateOrder,
} from "./api";
import type {
  KcalTotals,
  LipidEmulsion,
  Order,
  OrderComponent,
  OrderSummary,
  Patient,
  PatientDetail,
  UserSummary,
} from "./types";
import { formatKcal, percentage, toNumber } from "./utils";

const todayISO = new Date().toISOString().slice(0, 10);
const TELEGRAM_BOT_URL = "https://t.me/GNKMedbot";

type ViewKey = "patients" | "orders" | "dictionary";

type OrderFormState = {
  day: string;
  notes: string;
  dextroseGrams: string;
  aminoGrams: string;
  lipidsMl: string;
  lipidEmulsionId: string;
  lipidKcalOverride: string;
};

const createEmptyOrderForm = (): OrderFormState => ({
  day: todayISO,
  notes: "",
  dextroseGrams: "",
  aminoGrams: "",
  lipidsMl: "",
  lipidEmulsionId: "",
  lipidKcalOverride: "",
});

const statusLabel = (status: Order["status"]) => {
  const map: Record<Order["status"], string> = {
    draft: "Черновик",
    approved: "Утверждено",
    cancelled: "Отменено",
    completed: "Выполнено",
  };
  return map[status] || status;
};

const loadUserFromStorage = () => {
  const raw = localStorage.getItem("pn_user");
  if (!raw) {
    return null;
  }
  try {
    return JSON.parse(raw) as UserSummary;
  } catch {
    return null;
  }
};

const storeUser = (user: UserSummary | null) => {
  if (!user) {
    localStorage.removeItem("pn_user");
    return;
  }
  localStorage.setItem("pn_user", JSON.stringify(user));
};

const orderToFormState = (order: Order): OrderFormState => {
  const next = createEmptyOrderForm();
  next.day = order.day;
  next.notes = order.notes || "";

  let dextrose = 0;
  let amino = 0;
  let lipids = 0;
  let lipidEmulsionId = "";
  let lipidOverride = "";

  (order.components || []).forEach((component) => {
    if (component.type === "dextrose") {
      dextrose += component.grams || 0;
    }
    if (component.type === "amino_acids") {
      amino += component.grams || 0;
    }
    if (component.type === "lipids") {
      lipids += component.ml || 0;
      if (!lipidEmulsionId && component.lipid_emulsion_id) {
        lipidEmulsionId = String(component.lipid_emulsion_id);
      }
      if (!lipidOverride && component.kcal_per_ml_override !== null && component.kcal_per_ml_override !== undefined) {
        lipidOverride = String(component.kcal_per_ml_override);
      }
    }
  });

  if (dextrose) {
    next.dextroseGrams = String(dextrose);
  }
  if (amino) {
    next.aminoGrams = String(amino);
  }
  if (lipids) {
    next.lipidsMl = String(lipids);
  }
  next.lipidEmulsionId = lipidEmulsionId;
  next.lipidKcalOverride = lipidOverride;

  return next;
};

const buildComponents = (form: OrderFormState, emulsions: LipidEmulsion[]) => {
  const components: OrderComponent[] = [];
  const dextrose = toNumber(form.dextroseGrams);
  const amino = toNumber(form.aminoGrams);
  const lipids = toNumber(form.lipidsMl);
  const override = toNumber(form.lipidKcalOverride);
  const emulsionId = form.lipidEmulsionId ? Number(form.lipidEmulsionId) : null;
  const emulsion = emulsions.find((item) => item.id === emulsionId) || null;

  if (dextrose !== null) {
    components.push({ type: "dextrose", grams: dextrose });
  }
  if (amino !== null) {
    components.push({ type: "amino_acids", grams: amino });
  }
  if (lipids !== null) {
    const comp: OrderComponent = { type: "lipids", ml: lipids };
    if (emulsion) {
      comp.lipid_emulsion_id = emulsion.id;
    }
    if (override !== null) {
      comp.kcal_per_ml = override;
    }
    components.push(comp);
  }

  return { components, lipids, emulsion, override };
};

const App = () => {
  const [token, setToken] = useState(localStorage.getItem("pn_token") || "");
  const [user, setUser] = useState<UserSummary | null>(() => loadUserFromStorage());
  const [view, setView] = useState<ViewKey>("patients");

  const [patients, setPatients] = useState<Patient[]>([]);
  const [patientsLoading, setPatientsLoading] = useState(false);
  const [patientsError, setPatientsError] = useState<string | null>(null);
  const [patientDetail, setPatientDetail] = useState<PatientDetail | null>(null);
  const [patientDetailLoading, setPatientDetailLoading] = useState(false);
  const [patientDetailError, setPatientDetailError] = useState<string | null>(null);

  const [orders, setOrders] = useState<Order[]>([]);
  const [ordersLoading, setOrdersLoading] = useState(false);
  const [ordersError, setOrdersError] = useState<string | null>(null);

  const [selectedPatientId, setSelectedPatientId] = useState<number | null>(null);
  const [selectedOrderId, setSelectedOrderId] = useState<number | null>(null);
  const [orderDetail, setOrderDetail] = useState<Order | null>(null);
  const [summary, setSummary] = useState<OrderSummary | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [orderDetailLoading, setOrderDetailLoading] = useState(false);

  const [lipidEmulsions, setLipidEmulsions] = useState<LipidEmulsion[]>([]);
  const [emulsionsLoading, setEmulsionsLoading] = useState(false);
  const [emulsionsError, setEmulsionsError] = useState<string | null>(null);

  const [patientFilter, setPatientFilter] = useState("");
  const [newPatientName, setNewPatientName] = useState("");
  const [newPatientDob, setNewPatientDob] = useState("");
  const [patientCreateError, setPatientCreateError] = useState<string | null>(null);
  const [patientCreateLoading, setPatientCreateLoading] = useState(false);

  const [nurseSearchQuery, setNurseSearchQuery] = useState("");
  const [nurseSearchResults, setNurseSearchResults] = useState<UserSummary[]>([]);
  const [selectedNurse, setSelectedNurse] = useState<UserSummary | null>(null);
  const [nurseSearchLoading, setNurseSearchLoading] = useState(false);
  const [nurseSearchError, setNurseSearchError] = useState<string | null>(null);
  const [nurseLinkError, setNurseLinkError] = useState<string | null>(null);
  const [nurseLinkSuccess, setNurseLinkSuccess] = useState<string | null>(null);
  const [nurseLinkLoading, setNurseLinkLoading] = useState(false);

  const [orderForm, setOrderForm] = useState<OrderFormState>(() => createEmptyOrderForm());
  const [orderMode, setOrderMode] = useState<"create" | "edit">("create");
  const [orderFormError, setOrderFormError] = useState<string | null>(null);
  const [orderFormLoading, setOrderFormLoading] = useState(false);
  const [previewTotals, setPreviewTotals] = useState<KcalTotals | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const [orderDayFilter, setOrderDayFilter] = useState("");

  const [newEmulsionName, setNewEmulsionName] = useState("");
  const [newEmulsionKcal, setNewEmulsionKcal] = useState("");
  const [emulsionCreateError, setEmulsionCreateError] = useState<string | null>(null);
  const [emulsionCreateLoading, setEmulsionCreateLoading] = useState(false);

  const [inviteTtlMinutes, setInviteTtlMinutes] = useState("1440");
  const [inviteToken, setInviteToken] = useState<string | null>(null);
  const [inviteExpiresAt, setInviteExpiresAt] = useState<string | null>(null);
  const [inviteQrDataUrl, setInviteQrDataUrl] = useState<string | null>(null);
  const [inviteLoading, setInviteLoading] = useState(false);
  const [inviteError, setInviteError] = useState<string | null>(null);

  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loginLoading, setLoginLoading] = useState(false);

  const patientMap = useMemo(() => {
    const map = new Map<number, Patient>();
    patients.forEach((patient) => map.set(patient.id, patient));
    return map;
  }, [patients]);

  const refreshPatients = async () => {
    setPatientsLoading(true);
    setPatientsError(null);
    try {
      const data = await fetchPatients();
      setPatients(data.items || []);
    } catch (error) {
      setPatientsError(error instanceof Error ? error.message : "Не удалось загрузить пациентов");
    } finally {
      setPatientsLoading(false);
    }
  };

  const refreshEmulsions = async () => {
    setEmulsionsLoading(true);
    setEmulsionsError(null);
    try {
      const data = await fetchLipidEmulsions();
      setLipidEmulsions(data.items || []);
    } catch (error) {
      setEmulsionsError(error instanceof Error ? error.message : "Не удалось загрузить липидные эмульсии");
    } finally {
      setEmulsionsLoading(false);
    }
  };

  const refreshPatientDetail = async (patientId: number) => {
    setPatientDetailLoading(true);
    setPatientDetailError(null);
    try {
      const data = await fetchPatientDetail(patientId);
      setPatientDetail(data);
    } catch (error) {
      setPatientDetail(null);
      setPatientDetailError(error instanceof Error ? error.message : "Не удалось загрузить данные пациента");
    } finally {
      setPatientDetailLoading(false);
    }
  };

  const refreshOrders = async (params?: { patient_id?: number | null; day?: string | null }) => {
    setOrdersLoading(true);
    setOrdersError(null);
    try {
      const data = await fetchOrders(params);
      setOrders(data.items || []);
    } catch (error) {
      setOrdersError(error instanceof Error ? error.message : "Не удалось загрузить назначения");
    } finally {
      setOrdersLoading(false);
    }
  };

  const refreshOrderDetail = async (orderId: number) => {
    setOrderDetailLoading(true);
    try {
      const data = await fetchOrder(orderId);
      setOrderDetail(data);
    } catch (error) {
      setOrderDetail(null);
    } finally {
      setOrderDetailLoading(false);
    }
  };

  const refreshSummary = async (orderId: number) => {
    setSummaryLoading(true);
    try {
      const data = await fetchOrderSummary(orderId);
      setSummary(data);
    } catch (error) {
      setSummary(null);
    } finally {
      setSummaryLoading(false);
    }
  };

  useEffect(() => {
    if (!token) {
      return;
    }
    refreshPatients();
    refreshEmulsions();
  }, [token]);

  useEffect(() => {
    if (!token || !selectedPatientId) {
      setPatientDetail(null);
      return;
    }
    refreshPatientDetail(selectedPatientId);
  }, [token, selectedPatientId]);

  useEffect(() => {
    if (!patients.length) {
      setSelectedPatientId(null);
      return;
    }
    if (!selectedPatientId || !patients.some((patient) => patient.id === selectedPatientId)) {
      setSelectedPatientId(patients[0].id);
    }
  }, [patients, selectedPatientId]);

  useEffect(() => {
    if (!token) {
      return;
    }
    if (view === "orders") {
      refreshOrders({ day: orderDayFilter || null });
      return;
    }
    if (selectedPatientId) {
      refreshOrders({ patient_id: selectedPatientId });
    }
  }, [token, view, selectedPatientId, orderDayFilter]);

  useEffect(() => {
    if (!orders.length) {
      setSelectedOrderId(null);
      setOrderDetail(null);
      setSummary(null);
      return;
    }
    if (!selectedOrderId || !orders.some((order) => order.id === selectedOrderId)) {
      setSelectedOrderId(orders[0].id);
    }
  }, [orders, selectedOrderId]);

  useEffect(() => {
    if (!selectedOrderId) {
      setOrderDetail(null);
      setSummary(null);
      return;
    }
    refreshOrderDetail(selectedOrderId);
    refreshSummary(selectedOrderId);
  }, [selectedOrderId]);

  useEffect(() => {
    setOrderMode("create");
    setOrderForm(createEmptyOrderForm());
    setOrderFormError(null);
    setPatientDetailError(null);
  }, [selectedPatientId]);

  useEffect(() => {
    setInviteToken(null);
    setInviteExpiresAt(null);
    setInviteError(null);
    setInviteQrDataUrl(null);
    setNurseSearchQuery("");
    setNurseSearchResults([]);
    setSelectedNurse(null);
    setNurseSearchError(null);
    setNurseLinkError(null);
    setNurseLinkSuccess(null);
  }, [selectedPatientId]);

  useEffect(() => {
    if (!token) {
      return;
    }
    const { components, lipids, emulsion, override } = buildComponents(orderForm, lipidEmulsions);
    if (!components.length) {
      setPreviewTotals(null);
      setPreviewError(null);
      setPreviewLoading(false);
      return;
    }
    if (lipids !== null && !emulsion && override === null) {
      setPreviewTotals(null);
      setPreviewError("Для липидов нужна эмульсия или ккал/мл вручную");
      setPreviewLoading(false);
      return;
    }
    setPreviewLoading(true);
    setPreviewError(null);
    let isActive = true;
    const timer = setTimeout(() => {
      previewOrderKcal(components)
        .then((data) => {
          if (isActive) {
            setPreviewTotals(data.plan_kcal);
          }
        })
        .catch((error) => {
          if (isActive) {
            setPreviewTotals(null);
            setPreviewError(error instanceof Error ? error.message : "Не удалось рассчитать калории");
          }
        })
        .finally(() => {
          if (isActive) {
            setPreviewLoading(false);
          }
        });
    }, 350);
    return () => {
      isActive = false;
      clearTimeout(timer);
    };
  }, [token, orderForm, lipidEmulsions]);

  const filteredPatients = useMemo(() => {
    const query = patientFilter.trim().toLowerCase();
    if (!query) {
      return patients;
    }
    return patients.filter((patient) => patient.full_name.toLowerCase().includes(query));
  }, [patients, patientFilter]);

  const planTotals = previewTotals;

  const handleLogin = async (event: FormEvent) => {
    event.preventDefault();
    setLoginLoading(true);
    setLoginError(null);
    try {
      const data = await login(loginEmail, loginPassword);
      setAuthToken(data.access_token);
      setToken(data.access_token);
      setUser(data.user);
      storeUser(data.user);
    } catch (error) {
      setLoginError(error instanceof Error ? error.message : "Не удалось войти");
    } finally {
      setLoginLoading(false);
    }
  };

  const handleLogout = () => {
    clearAuthToken();
    setToken("");
    setUser(null);
    storeUser(null);
    setPatients([]);
    setOrders([]);
    setOrderDetail(null);
    setSummary(null);
  };

  const handleCreatePatient = async () => {
    if (!newPatientName.trim()) {
      setPatientCreateError("Имя пациента обязательно");
      return;
    }
    setPatientCreateLoading(true);
    setPatientCreateError(null);
    try {
      const data = await createPatient(newPatientName.trim(), newPatientDob || null);
      setNewPatientName("");
      setNewPatientDob("");
      await refreshPatients();
      setSelectedPatientId(data.id);
    } catch (error) {
      setPatientCreateError(error instanceof Error ? error.message : "Не удалось создать пациента");
    } finally {
      setPatientCreateLoading(false);
    }
  };

  const handleSearchNurses = async () => {
    const query = nurseSearchQuery.trim();
    if (!query) {
      setNurseSearchError("Введите ФИО медсестры");
      setNurseSearchResults([]);
      return;
    }
    setNurseSearchLoading(true);
    setNurseSearchError(null);
    try {
      const data = await searchNurses(query);
      const items = data.items || [];
      setNurseSearchResults(items);
      setSelectedNurse(null);
      if (!items.length) {
        setNurseSearchError("Совпадений не найдено");
      }
    } catch (error) {
      setNurseSearchError(error instanceof Error ? error.message : "Не удалось найти медсестёр");
    } finally {
      setNurseSearchLoading(false);
    }
  };

  const handleAttachNurse = async () => {
    if (!selectedPatientId) {
      setNurseLinkError("Сначала выберите пациента");
      return;
    }
    if (!selectedNurse) {
      setNurseLinkError("Выберите медсестру из списка");
      return;
    }
    setNurseLinkLoading(true);
    setNurseLinkError(null);
    setNurseLinkSuccess(null);
    try {
      await createPatientLink(selectedPatientId, selectedNurse.id, "nurse");
      setNurseLinkSuccess(`Медсестра ${selectedNurse.full_name} прикреплена`);
      setSelectedNurse(null);
      await refreshPatientDetail(selectedPatientId);
    } catch (error) {
      setNurseLinkError(error instanceof Error ? error.message : "Не удалось прикрепить медсестру");
    } finally {
      setNurseLinkLoading(false);
    }
  };

  const handleSubmitOrder = async () => {
    if (!selectedPatientId) {
      setOrderFormError("Сначала выберите пациента");
      return;
    }
    if (!orderForm.day) {
      setOrderFormError("Дата назначения обязательна");
      return;
    }
    const { components, lipids, emulsion, override } = buildComponents(orderForm, lipidEmulsions);

    if (!components.length) {
      setOrderFormError("Добавьте хотя бы один компонент");
      return;
    }

    if (lipids !== null && !emulsion && override === null) {
      setOrderFormError("Для липидов нужна эмульсия или ккал/мл вручную");
      return;
    }

    setOrderFormLoading(true);
    setOrderFormError(null);
    try {
      let targetOrderId: number | null = null;
      if (orderMode === "edit") {
        if (!orderDetail) {
          setOrderFormError("Выберите черновик для редактирования");
          return;
        }
        await updateOrder(orderDetail.id, {
          notes: orderForm.notes || null,
          components,
        });
        targetOrderId = orderDetail.id;
      } else {
        const created = await createOrder({
          patient_id: selectedPatientId,
          day: orderForm.day,
          notes: orderForm.notes || null,
          components,
        });
        targetOrderId = created.id;
      }

      await refreshOrders({ patient_id: selectedPatientId });
      if (targetOrderId) {
        setSelectedOrderId(targetOrderId);
        await refreshOrderDetail(targetOrderId);
        await refreshSummary(targetOrderId);
      }
      setOrderForm(createEmptyOrderForm());
      setOrderMode("create");
    } catch (error) {
      setOrderFormError(error instanceof Error ? error.message : "Не удалось сохранить назначение");
    } finally {
      setOrderFormLoading(false);
    }
  };

  const handleLoadDraft = () => {
    if (!orderDetail || orderDetail.status !== "draft") {
      return;
    }
    setOrderForm(orderToFormState(orderDetail));
    setOrderMode("edit");
  };

  const handleApprove = async () => {
    if (!orderDetail) {
      return;
    }
    try {
      await approveOrder(orderDetail.id);
      await refreshOrders({ patient_id: orderDetail.patient_id });
      await refreshOrderDetail(orderDetail.id);
      await refreshSummary(orderDetail.id);
    } catch (error) {
      setOrdersError(error instanceof Error ? error.message : "Не удалось утвердить назначение");
    }
  };

  const handleCancel = async () => {
    if (!orderDetail) {
      return;
    }
    try {
      await cancelOrder(orderDetail.id);
      await refreshOrders({ patient_id: orderDetail.patient_id });
      await refreshOrderDetail(orderDetail.id);
      await refreshSummary(orderDetail.id);
    } catch (error) {
      setOrdersError(error instanceof Error ? error.message : "Не удалось отменить назначение");
    }
  };

  const handleComplete = async () => {
    if (!orderDetail) {
      return;
    }
    try {
      await completeOrder(orderDetail.id);
      await refreshOrders({ patient_id: orderDetail.patient_id });
      await refreshOrderDetail(orderDetail.id);
      await refreshSummary(orderDetail.id);
    } catch (error) {
      setOrdersError(error instanceof Error ? error.message : "Не удалось завершить назначение");
    }
  };

  const handleCreateEmulsion = async () => {
    const kcalValue = toNumber(newEmulsionKcal);
    if (!newEmulsionName.trim() || kcalValue === null) {
      setEmulsionCreateError("Название и ккал/мл обязательны");
      return;
    }
    setEmulsionCreateLoading(true);
    setEmulsionCreateError(null);
    try {
      await createLipidEmulsion(newEmulsionName.trim(), kcalValue);
      setNewEmulsionName("");
      setNewEmulsionKcal("");
      await refreshEmulsions();
    } catch (error) {
      setEmulsionCreateError(error instanceof Error ? error.message : "Не удалось создать эмульсию");
    } finally {
      setEmulsionCreateLoading(false);
    }
  };

  const handleCreateInvite = async () => {
    if (!selectedPatientId) {
      setInviteError("Сначала выберите пациента");
      return;
    }
    const ttlValue = toNumber(inviteTtlMinutes);
    if (ttlValue === null || ttlValue <= 0) {
      setInviteError("Укажите корректный срок действия в минутах");
      return;
    }
    setInviteLoading(true);
    setInviteError(null);
    try {
      const data = await createTelegramInvite(selectedPatientId, ttlValue);
      setInviteToken(data.token);
      setInviteExpiresAt(data.expires_at);
    } catch (error) {
      setInviteError(error instanceof Error ? error.message : "Не удалось создать инвайт");
    } finally {
      setInviteLoading(false);
    }
  };

  if (!token) {
    return (
      <div className="login-shell">
        <div className="login-card reveal">
          <div className="login-brand">
            <span className="brand-mark">PN</span>
            <div>
              <div className="brand-title">Клинический контроль ПП</div>
              <div className="brand-subtitle">Консоль врача</div>
            </div>
          </div>
          <form className="login-form" onSubmit={handleLogin}>
            <label>
              Эл. почта
              <input
                type="email"
                value={loginEmail}
                onChange={(event) => setLoginEmail(event.target.value)}
                placeholder="house@example.com"
                required
              />
            </label>
            <label>
              Пароль
              <input
                type="password"
                value={loginPassword}
                onChange={(event) => setLoginPassword(event.target.value)}
                placeholder="Введите пароль"
                required
              />
            </label>
            {loginError && <div className="error-banner">{loginError}</div>}
            <button className="btn primary" type="submit" disabled={loginLoading}>
              {loginLoading ? "Вход..." : "Войти"}
            </button>
          </form>
          <div className="login-footer">API: {getApiBaseUrl()}</div>
        </div>
      </div>
    );
  }

  const selectedPatient = selectedPatientId ? patientMap.get(selectedPatientId) || null : null;
  const completion = summary ? percentage(summary.fact_kcal.total, summary.plan_kcal.total) : null;
  const inviteExpiryLabel = inviteExpiresAt ? new Date(inviteExpiresAt).toLocaleString("ru-RU") : null;
  const currentNurses = useMemo(
    () => (patientDetail?.links || []).filter((link) => link.relation === "nurse"),
    [patientDetail]
  );
  const inviteLink = useMemo(() => {
    if (!inviteToken) {
      return null;
    }
    return `${TELEGRAM_BOT_URL}?start=${inviteToken}`;
  }, [inviteToken]);

  useEffect(() => {
    if (!inviteLink) {
      setInviteQrDataUrl(null);
      return;
    }
    let isActive = true;
    QRCode.toDataURL(inviteLink, { width: 220, margin: 1 })
      .then((url) => {
        if (isActive) {
          setInviteQrDataUrl(url);
        }
      })
      .catch(() => {
        if (isActive) {
          setInviteQrDataUrl(null);
        }
      });
    return () => {
      isActive = false;
    };
  }, [inviteLink]);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">PN</div>
          <div>
            <div className="brand-title">Клинический контроль ПП</div>
            <div className="brand-subtitle">Рабочее место врача</div>
          </div>
        </div>
        <nav className="nav">
          {[
            { key: "patients", label: "Пациенты" },
            { key: "orders", label: "Назначения" },
            { key: "dictionary", label: "Липиды" },
          ].map((item) => (
            <button
              key={item.key}
              className={`nav-button ${view === item.key ? "active" : ""}`}
              onClick={() => setView(item.key as ViewKey)}
              type="button"
            >
              {item.label}
            </button>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div className="user-chip">
            <div className="user-avatar">{user?.full_name?.slice(0, 1).toUpperCase() || "D"}</div>
            <div>
              <div className="user-name">{user?.full_name || "Врач"}</div>
              <div className="user-role">{user?.email || ""}</div>
            </div>
          </div>
          <button className="btn ghost" type="button" onClick={handleLogout}>
            Выйти
          </button>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <div className="eyebrow">Парентеральное питание</div>
            <h1>{view === "patients" ? "Планы пациентов" : view === "orders" ? "Назначения" : "Справочник липидов"}</h1>
          </div>
          <div className="topbar-actions">
            <div className="status-pill">API {getApiBaseUrl()}</div>
          </div>
        </header>

        {view === "patients" && (
          <section className="content-grid">
            <div className="card reveal">
              <div className="card-header">
                <div>
                  <div className="card-title">Пациенты</div>
                  <div className="card-subtitle">Привязаны к вашему профилю</div>
                </div>
                <div className="pill">{patients.length} всего</div>
              </div>
              <div className="search-row">
                <input
                  type="search"
                  placeholder="Поиск пациента"
                  value={patientFilter}
                  onChange={(event) => setPatientFilter(event.target.value)}
                />
                <button className="btn ghost" type="button" onClick={refreshPatients} disabled={patientsLoading}>
                  Обновить
                </button>
              </div>
              {patientsError && <div className="error-banner">{patientsError}</div>}
              {patientsLoading ? (
                <div className="empty-state">Загрузка пациентов...</div>
              ) : filteredPatients.length ? (
                <div className="list">
                  {filteredPatients.map((patient) => (
                    <button
                      key={patient.id}
                      className={`list-row ${selectedPatientId === patient.id ? "selected" : ""}`}
                      onClick={() => setSelectedPatientId(patient.id)}
                      type="button"
                    >
                      <div>
                        <div className="list-title">{patient.full_name}</div>
                        <div className="list-meta">Дата рождения: {patient.dob || "не указана"}</div>
                      </div>
                      <div className="pill">ID {patient.id}</div>
                    </button>
                  ))}
                </div>
              ) : (
                <div className="empty-state">Пациенты пока не привязаны.</div>
              )}
            </div>

            <div className="stack">
              <div className="card reveal delay-1">
                <div className="card-header">
                  <div>
                    <div className="card-title">Новый пациент</div>
                    <div className="card-subtitle">Создать и привязать</div>
                  </div>
                </div>
                <div className="form-grid">
                  <label>
                    ФИО
                    <input
                      value={newPatientName}
                      onChange={(event) => setNewPatientName(event.target.value)}
                      placeholder="Иван Иванов"
                    />
                  </label>
                  <label>
                    Дата рождения
                    <input
                      type="date"
                      value={newPatientDob}
                      onChange={(event) => setNewPatientDob(event.target.value)}
                    />
                  </label>
                </div>
                {patientCreateError && <div className="error-banner">{patientCreateError}</div>}
                <button className="btn primary" type="button" onClick={handleCreatePatient} disabled={patientCreateLoading}>
                  {patientCreateLoading ? "Создание..." : "Создать пациента"}
                </button>
              </div>

              <div className="card reveal delay-2">
                <div className="card-header">
                  <div>
                    <div className="card-title">Выбранный пациент</div>
                    <div className="card-subtitle">План и контроль за сутки</div>
                  </div>
                  {selectedPatient && <div className="pill">#{selectedPatient.id}</div>}
                </div>
                {selectedPatient ? (
                  <div className="patient-summary">
                    <div>
                      <div className="patient-name">{selectedPatient.full_name}</div>
                      <div className="patient-meta">Дата рождения: {selectedPatient.dob || "не указана"}</div>
                    </div>
                    <div className="status-pill">Привязан</div>
                  </div>
                ) : (
                  <div className="empty-state">Выберите пациента, чтобы увидеть назначения.</div>
                )}

                <div className="card-section">
                  <div className="section-title">Назначения</div>
                  {ordersError && <div className="error-banner">{ordersError}</div>}
                  {ordersLoading ? (
                    <div className="empty-state">Загрузка назначений...</div>
                  ) : orders.length ? (
                    <div className="list compact">
                      {orders.map((order) => (
                        <button
                          key={order.id}
                          className={`list-row ${selectedOrderId === order.id ? "selected" : ""}`}
                          onClick={() => setSelectedOrderId(order.id)}
                          type="button"
                        >
                          <div>
                            <div className="list-title">{order.day}</div>
                            <div className="list-meta">Назначение #{order.id}</div>
                          </div>
                          <div className={`status-badge ${order.status}`}>{statusLabel(order.status)}</div>
                        </button>
                      ))}
                    </div>
                  ) : (
                    <div className="empty-state">Назначений пока нет.</div>
                  )}
                </div>

                <div className="card-section">
                  <div className="section-title">Прикрепление медсестры</div>
                  <div className="card-subtitle">Найдите медсестру по ФИО и выберите из списка</div>
                  <div className="card-section">
                    <div className="section-title">Текущие медсестры</div>
                    {patientDetailLoading ? (
                      <div className="empty-state">Загрузка списка...</div>
                    ) : patientDetailError ? (
                      <div className="error-banner">{patientDetailError}</div>
                    ) : currentNurses.length ? (
                      <div className="list compact">
                        {currentNurses.map((link) => (
                          <div key={link.id} className="list-row static">
                            <div>
                              <div className="list-title">{link.user?.full_name || `Медсестра #${link.user_id}`}</div>
                              <div className="list-meta">{link.user?.email || "Почта не указана"}</div>
                            </div>
                            <div className="pill">ID {link.user_id}</div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="empty-state">Медсестра не прикреплена.</div>
                    )}
                  </div>
                  <div className="search-row">
                    <input
                      type="search"
                      value={nurseSearchQuery}
                      onChange={(event) => setNurseSearchQuery(event.target.value)}
                      placeholder="Введите ФИО медсестры"
                    />
                    <button className="btn ghost" type="button" onClick={handleSearchNurses} disabled={nurseSearchLoading}>
                      {nurseSearchLoading ? "Поиск..." : "Найти"}
                    </button>
                  </div>
                  {nurseSearchError && <div className="error-banner">{nurseSearchError}</div>}
                  {nurseSearchResults.length ? (
                    <div className="list compact">
                      {nurseSearchResults.map((nurse) => (
                        <button
                          key={nurse.id}
                          className={`list-row ${selectedNurse?.id === nurse.id ? "selected" : ""}`}
                          onClick={() => setSelectedNurse(nurse)}
                          type="button"
                        >
                          <div>
                            <div className="list-title">{nurse.full_name}</div>
                            <div className="list-meta">{nurse.email}</div>
                          </div>
                          <div className="pill">ID {nurse.id}</div>
                        </button>
                      ))}
                    </div>
                  ) : (
                    <div className="empty-state">Введите ФИО и нажмите «Найти».</div>
                  )}
                  {selectedNurse && (
                    <div className="selected-banner">
                      Выбрана медсестра: {selectedNurse.full_name}
                    </div>
                  )}
                  {nurseLinkError && <div className="error-banner">{nurseLinkError}</div>}
                  {nurseLinkSuccess && <div className="success-banner">{nurseLinkSuccess}</div>}
                  <button
                    className="btn primary"
                    type="button"
                    onClick={handleAttachNurse}
                    disabled={nurseLinkLoading || !selectedPatientId || !selectedNurse}
                  >
                    {nurseLinkLoading ? "Прикрепление..." : "Прикрепить медсестру"}
                  </button>
                </div>

                <div className="card-section">
                  <div className="section-title">Telegram-инвайт</div>
                  <div className="card-subtitle">Выдайте пациенту команду для бота</div>
                  <div className="form-grid">
                    <label>
                      Срок действия (мин)
                      <input
                        value={inviteTtlMinutes}
                        onChange={(event) => setInviteTtlMinutes(event.target.value)}
                        placeholder="1440"
                      />
                    </label>
                  </div>
                  {inviteError && <div className="error-banner">{inviteError}</div>}
                  <button
                    className="btn primary"
                    type="button"
                    onClick={handleCreateInvite}
                    disabled={inviteLoading || !selectedPatientId}
                  >
                    {inviteLoading ? "Создание инвайта..." : "Создать инвайт"}
                  </button>
                  {inviteToken && (
                    <div className="invite-box">
                      <div className="invite-row">
                        <span className="invite-label">Токен</span>
                        <span className="invite-value">{inviteToken}</span>
                      </div>
                      <div className="invite-row">
                        <span className="invite-label">Действует до</span>
                        <span className="invite-value">{inviteExpiryLabel || "--"}</span>
                      </div>
                      {inviteLink && (
                        <div className="invite-row">
                          <span className="invite-label">Ссылка</span>
                          <a className="invite-link" href={inviteLink} target="_blank" rel="noreferrer">
                            {inviteLink}
                          </a>
                        </div>
                      )}
                      <div className="invite-instruction">Передайте пациенту:</div>
                      <div className="invite-command">/start {inviteToken}</div>
                      <div className="invite-qr">
                        <span className="invite-label">QR-код</span>
                        {inviteQrDataUrl ? (
                          <img src={inviteQrDataUrl} alt="QR-код для Telegram-бота" />
                        ) : (
                          <div className="invite-qr-placeholder">Генерация QR-кода...</div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>

            <div className="card reveal delay-1">
              <div className="card-header">
                <div>
                  <div className="card-title">Конструктор плана</div>
                  <div className="card-subtitle">Черновик и корректировка суточного плана</div>
                </div>
                <div className={`pill ${orderMode === "edit" ? "accent" : ""}`}>
                  {orderMode === "edit" ? "Редактирование черновика" : "Новый черновик"}
                </div>
              </div>
              <div className="form-grid">
                <label>
                  Дата
                  <input
                    type="date"
                    value={orderForm.day}
                    onChange={(event) => setOrderForm((prev) => ({ ...prev, day: event.target.value }))}
                  />
                </label>
                <label>
                  Примечания
                  <input
                    value={orderForm.notes}
                    onChange={(event) => setOrderForm((prev) => ({ ...prev, notes: event.target.value }))}
                    placeholder="Клинические заметки"
                  />
                </label>
              </div>

              <div className="divider" />

              <div className="form-grid triple">
                <label>
                  Декстроза (г)
                  <input
                    value={orderForm.dextroseGrams}
                    onChange={(event) => setOrderForm((prev) => ({ ...prev, dextroseGrams: event.target.value }))}
                    placeholder="200"
                  />
                </label>
                <label>
                  Аминокислоты (г)
                  <input
                    value={orderForm.aminoGrams}
                    onChange={(event) => setOrderForm((prev) => ({ ...prev, aminoGrams: event.target.value }))}
                    placeholder="80"
                  />
                </label>
                <label>
                  Липиды (мл)
                  <input
                    value={orderForm.lipidsMl}
                    onChange={(event) => setOrderForm((prev) => ({ ...prev, lipidsMl: event.target.value }))}
                    placeholder="250"
                  />
                </label>
              </div>

              <div className="form-grid">
                <label>
                  Липидная эмульсия
                  <select
                    value={orderForm.lipidEmulsionId}
                    onChange={(event) => setOrderForm((prev) => ({ ...prev, lipidEmulsionId: event.target.value }))}
                  >
                    <option value="">Выберите эмульсию</option>
                    {lipidEmulsions.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name} ({item.kcal_per_ml} ккал/мл)
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Ккал на мл (ручной ввод)
                  <input
                    value={orderForm.lipidKcalOverride}
                    onChange={(event) => setOrderForm((prev) => ({ ...prev, lipidKcalOverride: event.target.value }))}
                    placeholder="2.0"
                  />
                </label>
              </div>

              <div className="metric-grid">
                <div className="metric">
                  <div className="metric-label">План, ккал</div>
                  <div className="metric-value">{formatKcal(planTotals?.total)}</div>
                </div>
                <div className="metric">
                  <div className="metric-label">Декстроза, ккал</div>
                  <div className="metric-value">{formatKcal(planTotals?.dextrose)}</div>
                </div>
                <div className="metric">
                  <div className="metric-label">Аминокислоты, ккал</div>
                  <div className="metric-value">{formatKcal(planTotals?.amino_acids)}</div>
                </div>
                <div className="metric">
                  <div className="metric-label">Липиды, ккал</div>
                  <div className="metric-value">{formatKcal(planTotals?.lipids)}</div>
                </div>
              </div>
              {previewError && <div className="error-banner">{previewError}</div>}
              <div className="card-subtitle">
                {previewLoading ? "Расчет на сервере..." : "Расчет в реальном времени через бэкенд."}
              </div>

              {orderFormError && <div className="error-banner">{orderFormError}</div>}

              <div className="button-row">
                <button className="btn primary" type="button" onClick={handleSubmitOrder} disabled={orderFormLoading}>
                  {orderFormLoading ? "Сохранение..." : orderMode === "edit" ? "Обновить назначение" : "Создать назначение"}
                </button>
                <button
                  className="btn ghost"
                  type="button"
                  onClick={handleLoadDraft}
                  disabled={!orderDetail || orderDetail.status !== "draft"}
                >
                  Загрузить выбранный черновик
                </button>
                <button
                  className="btn ghost"
                  type="button"
                  onClick={() => {
                    setOrderForm(createEmptyOrderForm());
                    setOrderMode("create");
                  }}
                >
                  Сбросить форму
                </button>
              </div>
            </div>

            <div className="card reveal delay-2">
              <div className="card-header">
                <div>
                  <div className="card-title">План и факт</div>
                  <div className="card-subtitle">Сравнение за сутки</div>
                </div>
                {summary && <div className={`status-badge ${summary.order.status}`}>{statusLabel(summary.order.status as Order["status"])}</div>}
              </div>
              {orderDetailLoading || summaryLoading ? (
                <div className="empty-state">Загрузка сводки...</div>
              ) : summary ? (
                <div className="comparison">
                  <div className="comparison-grid">
                    <div className="comparison-card">
                      <div className="metric-label">План всего</div>
                      <div className="metric-value">{formatKcal(summary.plan_kcal.total)}</div>
                      <div className="metric-meta">Декстроза {formatKcal(summary.plan_kcal.dextrose)} ккал</div>
                      <div className="metric-meta">Аминокислоты {formatKcal(summary.plan_kcal.amino_acids)} ккал</div>
                      <div className="metric-meta">Липиды {formatKcal(summary.plan_kcal.lipids)} ккал</div>
                    </div>
                    <div className="comparison-card">
                      <div className="metric-label">Факт всего</div>
                      <div className="metric-value">{formatKcal(summary.fact_kcal.total)}</div>
                      <div className="metric-meta">Декстроза {formatKcal(summary.fact_kcal.dextrose)} ккал</div>
                      <div className="metric-meta">Аминокислоты {formatKcal(summary.fact_kcal.amino_acids)} ккал</div>
                      <div className="metric-meta">Липиды {formatKcal(summary.fact_kcal.lipids)} ккал</div>
                    </div>
                    <div className="comparison-card">
                      <div className="metric-label">План минус факт</div>
                      <div className="metric-value">{formatKcal(summary.diff_plan_minus_fact_kcal.total)}</div>
                      <div className="metric-meta">Компонентов: {summary.counts.plan_components}</div>
                      <div className="metric-meta">Введений: {summary.counts.administrations}</div>
                    </div>
                  </div>
                  <div className="progress-row">
                    <div>
                      <div className="metric-label">Выполнение</div>
                      <div className="metric-value">{completion === null ? "--" : `${completion}%`}</div>
                    </div>
                    <div className="progress">
                      <div className="progress-fill" style={{ width: `${completion ?? 0}%` }} />
                    </div>
                    <div className="status-pill">Обновлено по отметкам медсестры</div>
                  </div>
                  <div className="button-row">
                    <button
                      className="btn primary"
                      type="button"
                      onClick={handleApprove}
                      disabled={!orderDetail || orderDetail.status !== "draft"}
                    >
                      Утвердить план
                    </button>
                    <button
                      className="btn ghost"
                      type="button"
                      onClick={handleComplete}
                      disabled={!orderDetail || orderDetail.status !== "approved"}
                    >
                      Отметить выполненным
                    </button>
                    <button
                      className="btn ghost"
                      type="button"
                      onClick={handleCancel}
                      disabled={!orderDetail || ["cancelled", "completed"].includes(orderDetail.status)}
                    >
                      Отменить назначение
                    </button>
                  </div>
                </div>
              ) : (
                <div className="empty-state">Выберите назначение, чтобы увидеть сводку.</div>
              )}
            </div>
          </section>
        )}

        {view === "orders" && (
          <section className="content-grid single">
            <div className="card reveal">
              <div className="card-header">
                <div>
                  <div className="card-title">Назначения</div>
                  <div className="card-subtitle">Последние назначения ваших пациентов</div>
                </div>
                <div className="pill">{orders.length} назначений</div>
              </div>
              <div className="search-row">
                <label className="inline-label">
                  Фильтр по дате
                  <input
                    type="date"
                    value={orderDayFilter}
                    onChange={(event) => setOrderDayFilter(event.target.value)}
                  />
                </label>
                <button className="btn ghost" type="button" onClick={() => refreshOrders({ day: orderDayFilter || null })}>
                  Обновить
                </button>
              </div>
              {ordersError && <div className="error-banner">{ordersError}</div>}
              {ordersLoading ? (
                <div className="empty-state">Загрузка назначений...</div>
              ) : orders.length ? (
                <div className="table">
                  <div className="table-header">
                    <span>Дата</span>
                    <span>Пациент</span>
                    <span>Статус</span>
                    <span>ID назначения</span>
                  </div>
                  {orders.map((order) => (
                    <button
                      key={order.id}
                      className={`table-row ${selectedOrderId === order.id ? "selected" : ""}`}
                      onClick={() => setSelectedOrderId(order.id)}
                      type="button"
                    >
                      <span>{order.day}</span>
                      <span>{patientMap.get(order.patient_id)?.full_name || `Пациент ${order.patient_id}`}</span>
                      <span className={`status-badge ${order.status}`}>{statusLabel(order.status)}</span>
                      <span>#{order.id}</span>
                    </button>
                  ))}
                </div>
              ) : (
                <div className="empty-state">В этом периоде нет назначений.</div>
              )}
            </div>

            <div className="card reveal delay-1">
              <div className="card-header">
                <div>
                  <div className="card-title">Детали назначения</div>
                  <div className="card-subtitle">План и фактическое выполнение</div>
                </div>
                {orderDetail && <div className={`status-badge ${orderDetail.status}`}>{statusLabel(orderDetail.status)}</div>}
              </div>
              {orderDetailLoading ? (
                <div className="empty-state">Загрузка назначения...</div>
              ) : orderDetail ? (
                <div className="order-detail">
                  <div className="detail-grid">
                    <div>
                      <div className="metric-label">Пациент</div>
                      <div className="metric-value">{patientMap.get(orderDetail.patient_id)?.full_name || `Пациент ${orderDetail.patient_id}`}</div>
                    </div>
                    <div>
                      <div className="metric-label">Дата</div>
                      <div className="metric-value">{orderDetail.day}</div>
                    </div>
                    <div>
                      <div className="metric-label">Примечания</div>
                      <div className="metric-value">{orderDetail.notes || "--"}</div>
                    </div>
                  </div>
                  {summary && (
                    <div className="comparison-grid">
                      <div className="comparison-card">
                        <div className="metric-label">План, ккал</div>
                        <div className="metric-value">{formatKcal(summary.plan_kcal.total)}</div>
                        <div className="metric-meta">Декстроза {formatKcal(summary.plan_kcal.dextrose)} ккал</div>
                      </div>
                      <div className="comparison-card">
                        <div className="metric-label">Факт, ккал</div>
                        <div className="metric-value">{formatKcal(summary.fact_kcal.total)}</div>
                        <div className="metric-meta">Липиды {formatKcal(summary.fact_kcal.lipids)} ккал</div>
                      </div>
                      <div className="comparison-card">
                        <div className="metric-label">Отклонение</div>
                        <div className="metric-value">{formatKcal(summary.diff_plan_minus_fact_kcal.total)}</div>
                        <div className="metric-meta">Выполнение {completion === null ? "--" : `${completion}%`}</div>
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="empty-state">Выберите назначение, чтобы увидеть детали.</div>
              )}
            </div>
          </section>
        )}

        {view === "dictionary" && (
          <section className="content-grid single">
            <div className="card reveal">
              <div className="card-header">
                <div>
                  <div className="card-title">Липидные эмульсии</div>
                  <div className="card-subtitle">Редактируемый клинический справочник</div>
                </div>
                <div className="pill">{lipidEmulsions.length} позиций</div>
              </div>
              {emulsionsError && <div className="error-banner">{emulsionsError}</div>}
              {emulsionsLoading ? (
                <div className="empty-state">Загрузка эмульсий...</div>
              ) : lipidEmulsions.length ? (
                <div className="list compact">
                  {lipidEmulsions.map((item) => (
                    <div key={item.id} className="list-row static">
                      <div>
                        <div className="list-title">{item.name}</div>
                        <div className="list-meta">{item.kcal_per_ml} ккал/мл</div>
                      </div>
                      <div className="pill">#{item.id}</div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty-state">Эмульсий пока нет. Добавьте первую.</div>
              )}
            </div>

            <div className="card reveal delay-1">
              <div className="card-header">
                <div>
                  <div className="card-title">Добавить эмульсию</div>
                  <div className="card-subtitle">Используется в будущих планах</div>
                </div>
              </div>
              <div className="form-grid">
                <label>
                  Название
                  <input
                    value={newEmulsionName}
                    onChange={(event) => setNewEmulsionName(event.target.value)}
                    placeholder="Пример: Липиды 20%"
                  />
                </label>
                <label>
                  ккал на мл
                  <input
                    value={newEmulsionKcal}
                    onChange={(event) => setNewEmulsionKcal(event.target.value)}
                    placeholder="2.0"
                  />
                </label>
              </div>
              {emulsionCreateError && <div className="error-banner">{emulsionCreateError}</div>}
              <button className="btn primary" type="button" onClick={handleCreateEmulsion} disabled={emulsionCreateLoading}>
                {emulsionCreateLoading ? "Сохранение..." : "Сохранить эмульсию"}
              </button>
            </div>
          </section>
        )}
      </main>
    </div>
  );
};

export default App;
