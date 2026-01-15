export type Role = "admin" | "doctor" | "nurse" | "patient";

export type UserSummary = {
  id: number;
  full_name: string;
  email: string;
  role: Role;
};

export type Patient = {
  id: number;
  full_name: string;
  dob: string | null;
};

export type PatientLink = {
  id: number;
  user_id: number;
  relation: "doctor" | "nurse" | "patient";
  user?: UserSummary | null;
};

export type PatientDetail = Patient & {
  links: PatientLink[];
};

export type LipidEmulsion = {
  id: number;
  name: string;
  kcal_per_ml: number;
};

export type ComponentType = "dextrose" | "amino_acids" | "lipids";

export type OrderComponent = {
  id?: number;
  type: ComponentType;
  grams?: number | null;
  ml?: number | null;
  lipid_emulsion_id?: number | null;
  kcal_per_ml?: number | null;
  kcal_per_ml_override?: number | null;
};

export type Order = {
  id: number;
  patient_id: number;
  day: string;
  status: "draft" | "approved" | "cancelled" | "completed";
  notes?: string | null;
  ordered_by_user_id?: number | null;
  components?: OrderComponent[];
};

export type KcalTotals = {
  dextrose: number;
  amino_acids: number;
  lipids: number;
  total: number;
};

export type OrderSummary = {
  order: {
    id: number;
    patient_id: number;
    day: string;
    status: string;
  };
  plan_kcal: KcalTotals;
  fact_kcal: KcalTotals;
  diff_plan_minus_fact_kcal: KcalTotals;
  counts: {
    plan_components: number;
    administrations: number;
  };
};

export type TelegramInvite = {
  patient_id: number;
  token: string;
  expires_at: string;
  how_to_use?: string;
};

export type LoginResponse = {
  access_token: string;
  user: UserSummary;
};

export type ListResponse<T> = {
  items: T[];
};
