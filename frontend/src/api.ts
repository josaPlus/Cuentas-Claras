export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Sin conexión. Revisa tu internet e intenta de nuevo.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new ApiError(res.status, data.detail ?? "Algo salió mal. Intenta de nuevo.");
  }
  return data as T;
}

export type Money = string; // "123.45"
export type ShareStatus = "pending" | "paid" | "expired" | "failed";
export type BillStatus = "open" | "paid" | "cancelled";

export interface User {
  id: number;
  email: string;
  name: string;
}

export interface Totals {
  total: Money;
  paid: Money;
  reserved: Money;
  remaining: Money;
  available: Money;
  per_part: Money;
  equal_amount: Money | null;
  equal_is_rest: boolean;
  active_parts: number;
  free_parts: number;
}

export interface Bill extends Totals {
  id: number;
  public_token: string;
  public_url: string;
  table_label: string;
  parts: number;
  status: BillStatus;
  created_at: string;
  closed_at: string | null;
}

export interface Share {
  id: number;
  payer_name: string;
  amount: Money;
  charge_amount: Money;
  method: "pn" | "qr";
  mode: "equal" | "custom";
  status: ShareStatus;
  status_label: string;
  created_at: string;
  expires_at: string;
  paid_at: string | null;
  phone?: string | null;
  error?: string | null;
  notice?: string | null;
}

export interface BillDetail {
  bill: Bill;
  shares: Share[];
  demo: boolean;
}

export interface ReviewPayment {
  transaction_id: string;
  share_id: number | null;
  bill_id: number | null;
  event_type: string;
  amount: Money;
  outcome: "duplicate" | "late" | "underpaid" | "unmatched";
  received_at: string;
}

export interface PublicBill extends Totals {
  table_label: string;
  restaurant: string;
  status: BillStatus;
  parts: number;
  shares: Share[];
  demo: boolean;
  demo_charge: Money | null;
  dev_simulate: boolean;
}

export interface PublicShare {
  share: Share & { qr_image: string | null; qr_string: string | null; notice: string | null; pay_until: string };
  bill: PublicBill;
  public_token: string;
}

export interface NewShare {
  payer_name: string;
  phone?: string;
  method: "pn" | "qr";
  mode: "equal" | "custom";
  amount?: string;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ user: User }>("POST", "/api/auth/login", { email, password }),
  logout: () => request<{ ok: boolean }>("POST", "/api/auth/logout"),
  me: () => request<{ user: User }>("GET", "/api/auth/me"),

  listBills: (status: "open" | "paid" | "all" = "open") =>
    request<{ bills: Bill[]; demo: boolean; restaurant: string }>("GET", `/api/bills?status=${status}`),
  createBill: (table_label: string, total: string, parts: number) =>
    request<BillDetail>("POST", "/api/bills", { table_label, total, parts }),
  getBill: (id: number | string) => request<BillDetail>("GET", `/api/bills/${id}`),
  cancelBill: (id: number) => request<BillDetail>("POST", `/api/bills/${id}/cancel`),
  review: () => request<{ payments: ReviewPayment[] }>("GET", "/api/review"),

  publicBill: (token: string) => request<PublicBill>("GET", `/api/public/bills/${token}`),
  createShare: (token: string, body: NewShare) =>
    request<{ share_token: string; method: string; notice: string | null }>(
      "POST",
      `/api/public/bills/${token}/shares`,
      body,
    ),
  publicShare: (shareToken: string) => request<PublicShare>("GET", `/api/public/shares/${shareToken}`),
  simulatePayment: (shareToken: string) =>
    request<{ status: string }>("POST", `/api/dev/simulate-payment/${shareToken}`),
};
