import type {
  LipidEmulsion,
  ListResponse,
  LoginResponse,
  KcalTotals,
  Order,
  OrderComponent,
  OrderSummary,
  Patient,
  PatientDetail,
  TelegramInvite,
  UserSummary,
} from "./types";

const API_URL = (import.meta.env.VITE_API_URL as string) || "http://localhost:8000";
const DEV_USER_ID = (import.meta.env.VITE_DEV_USER_ID as string) || "";

let authToken = localStorage.getItem("pn_token") || "";

export const setAuthToken = (token: string) => {
  authToken = token;
  localStorage.setItem("pn_token", token);
};

export const clearAuthToken = () => {
  authToken = "";
  localStorage.removeItem("pn_token");
};

export const getApiBaseUrl = () => API_URL;

type RequestOptions = {
  method?: string;
  body?: unknown;
  params?: Record<string, string | number | null | undefined>;
};

const request = async <T>(path: string, options: RequestOptions = {}) => {
  const url = new URL(`${API_URL}${path}`);
  if (options.params) {
    Object.entries(options.params).forEach(([key, value]) => {
      if (value !== null && value !== undefined && value !== "") {
        url.searchParams.set(key, String(value));
      }
    });
  }

  const headers: Record<string, string> = {};
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  } else if (DEV_USER_ID) {
    headers["X-User-Id"] = DEV_USER_ID;
  }

  const response = await fetch(url.toString(), {
    method: options.method || (options.body ? "POST" : "GET"),
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  const text = await response.text();
  let payload: unknown = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    const message =
      (payload as { error?: string; message?: string } | null)?.error ||
      (payload as { error?: string; message?: string } | null)?.message ||
      response.statusText;
    throw new Error(message || "Request failed");
  }

  return payload as T;
};

export const login = (email: string, password: string) =>
  request<LoginResponse>("/auth/login", {
    method: "POST",
    body: { email, password },
  });

export const fetchPatients = () => request<ListResponse<Patient>>("/patients");

export const fetchPatientDetail = (patient_id: number) => request<PatientDetail>(`/patients/${patient_id}`);

export const createPatient = (full_name: string, dob?: string | null) =>
  request<Patient>("/patients", {
    method: "POST",
    body: { full_name, dob: dob || null },
  });

export const createPatientLink = (patient_id: number, user_id: number, relation: "nurse" | "doctor" | "patient") =>
  request<{ id: number; patient_id: number; user_id: number; relation: string }>(`/patients/${patient_id}/links`, {
    method: "POST",
    body: { user_id, relation },
  });

export const searchNurses = (search: string) =>
  request<ListResponse<UserSummary>>("/nurses", {
    params: { search },
  });

export const previewOrderKcal = (components: OrderComponent[]) =>
  request<{ plan_kcal: KcalTotals }>("/pn/orders/preview", {
    method: "POST",
    body: { components },
  });

export const createTelegramInvite = (patient_id: number, ttl_minutes: number) =>
  request<TelegramInvite>(`/patients/${patient_id}/telegram-invite`, {
    method: "POST",
    body: { ttl_minutes },
  });

export const fetchLipidEmulsions = () =>
  request<ListResponse<LipidEmulsion>>("/pn/lipid-emulsions");

export const createLipidEmulsion = (name: string, kcal_per_ml: number) =>
  request<LipidEmulsion>("/pn/lipid-emulsions", {
    method: "POST",
    body: { name, kcal_per_ml },
  });

export const fetchOrders = (params?: { patient_id?: number | null; day?: string | null }) =>
  request<ListResponse<Order>>("/pn/orders", {
    params: {
      patient_id: params?.patient_id,
      day: params?.day,
    },
  });

export const fetchOrder = (order_id: number) => request<Order>(`/pn/orders/${order_id}`);

export const createOrder = (payload: {
  patient_id: number;
  day: string;
  notes?: string | null;
  components: OrderComponent[];
}) =>
  request<Order>("/pn/orders", {
    method: "POST",
    body: payload,
  });

export const updateOrder = (order_id: number, payload: { notes?: string | null; components?: OrderComponent[] }) =>
  request<{ id: number; status: string }>(`/pn/orders/${order_id}`, {
    method: "PUT",
    body: payload,
  });

export const approveOrder = (order_id: number) =>
  request<{ id: number; status: string; approved_at: string }>(`/pn/orders/${order_id}/approve`, {
    method: "POST",
  });

export const cancelOrder = (order_id: number) =>
  request<{ id: number; status: string }>(`/pn/orders/${order_id}/cancel`, {
    method: "POST",
  });

export const completeOrder = (order_id: number) =>
  request<{ id: number; status: string }>(`/pn/orders/${order_id}/complete`, {
    method: "POST",
  });

export const fetchOrderSummary = (order_id: number) =>
  request<OrderSummary>(`/pn/orders/${order_id}/summary`);
