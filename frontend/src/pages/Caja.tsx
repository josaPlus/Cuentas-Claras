import { FormEvent, useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError, Bill, ReviewPayment, User } from "../api";
import { DemoBanner, fmt, ProgressBar, useInterval, useLive } from "../ui";

const OUTCOME_LABEL: Record<ReviewPayment["outcome"], string> = {
  duplicate: "Pago duplicado",
  late: "Pago tardío (la cuenta ya no tenía cupo)",
  underpaid: "Pago incompleto",
  unmatched: "Pago sin parte asociada",
};

export default function Caja() {
  const navigate = useNavigate();
  const [user, setUser] = useState<User | null>(null);
  const [open, setOpen] = useState<Bill[]>([]);
  const [closed, setClosed] = useState<Bill[]>([]);
  const [review, setReview] = useState<ReviewPayment[]>([]);
  const [demo, setDemo] = useState(false);
  const [restaurant, setRestaurant] = useState("");

  const load = useCallback(async () => {
    try {
      const [o, p, r] = await Promise.all([api.listBills("open"), api.listBills("paid"), api.review()]);
      setOpen(o.bills);
      setClosed(p.bills.slice(0, 10));
      setReview(r.payments);
      setDemo(o.demo);
      setRestaurant(o.restaurant);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) navigate("/login");
    }
  }, [navigate]);

  useEffect(() => {
    api
      .me()
      .then((r) => {
        setUser(r.user);
        load();
      })
      .catch(() => navigate("/login"));
  }, [navigate, load]);

  useLive(user ? "/api/caja/events" : null, load);
  useInterval(load, 30000);

  async function logout() {
    await api.logout();
    navigate("/login");
  }

  if (!user) return <main className="container">Cargando…</main>;

  return (
    <>
      <DemoBanner show={demo} />
      <main className="container stack-lg">
        <header className="row between">
          <div>
            <p className="eyebrow">{restaurant}</p>
            <h1>Caja</h1>
          </div>
          <button className="secondary small" onClick={logout}>
            Salir
          </button>
        </header>

        <NewBill onCreated={(id) => navigate(`/caja/cuentas/${id}`)} />

        <section className="stack">
          <h2>Cuentas abiertas</h2>
          {open.length === 0 && <p className="muted">No hay cuentas abiertas.</p>}
          <div className="grid">
            {open.map((b) => (
              <BillCard key={b.id} bill={b} />
            ))}
          </div>
        </section>

        <section className="stack">
          <h2>
            Pagos por revisar {review.length > 0 && <span className="badge">{review.length}</span>}
          </h2>
          {review.length === 0 ? (
            <p className="muted">Todo en orden: no hay pagos por revisar.</p>
          ) : (
            <ul className="list card">
              {review.map((p) => (
                <li key={p.transaction_id} className="row between">
                  <div>
                    <strong>{OUTCOME_LABEL[p.outcome]}</strong>
                    <div className="muted small">
                      {fmt(p.amount)} · {new Date(p.received_at).toLocaleString("es-MX")} ·{" "}
                      {p.bill_id ? <Link to={`/caja/cuentas/${p.bill_id}`}>ver cuenta</Link> : "sin cuenta"} ·
                      ref {p.transaction_id.slice(-8)}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        {closed.length > 0 && (
          <section className="stack">
            <h2>Cerradas recientemente</h2>
            <div className="grid">
              {closed.map((b) => (
                <BillCard key={b.id} bill={b} />
              ))}
            </div>
          </section>
        )}
      </main>
    </>
  );
}

function BillCard({ bill }: { bill: Bill }) {
  return (
    <Link to={`/caja/cuentas/${bill.id}`} className="card bill-card">
      <div className="row between">
        <strong>{bill.table_label}</strong>
        {bill.status === "paid" ? <span className="pill pill-paid">Cerrada ✓</span> : <span className="muted small">{bill.parts} personas</span>}
      </div>
      <ProgressBar paid={bill.paid} reserved={bill.reserved} total={bill.total} />
      <div className="row between small">
        <span>
          {fmt(bill.paid)} de {fmt(bill.total)}
        </span>
        {bill.status === "open" && <span className="muted">falta {fmt(bill.remaining)}</span>}
      </div>
    </Link>
  );
}

function NewBill({ onCreated }: { onCreated: (id: number) => void }) {
  const [show, setShow] = useState(false);
  const [table, setTable] = useState("");
  const [total, setTotal] = useState("");
  const [parts, setParts] = useState("2");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const amount = Number(total.replace(/[$,\s]/g, ""));
    if (!(amount > 0)) return setError("Escribe un total mayor a $0.");
    setLoading(true);
    try {
      const r = await api.createBill(table, amount.toFixed(2), Number(parts));
      onCreated(r.bill.id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  if (!show)
    return (
      <button className="big" onClick={() => setShow(true)}>
        + Nueva cuenta
      </button>
    );

  return (
    <form className="card stack" onSubmit={submit}>
      <h2>Nueva cuenta</h2>
      <label>
        Mesa
        <input value={table} onChange={(e) => setTable(e.target.value)} placeholder="Mesa 4" required autoFocus maxLength={60} />
      </label>
      <div className="row gap">
        <label className="grow">
          Total
          <input inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} placeholder="$0.00" required />
        </label>
        <label className="narrow-field">
          Personas
          <input type="number" min={1} max={50} value={parts} onChange={(e) => setParts(e.target.value)} required />
        </label>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="row gap">
        <button type="submit" disabled={loading} className="grow">
          {loading ? "Abriendo…" : "Abrir cuenta"}
        </button>
        <button type="button" className="secondary" onClick={() => setShow(false)}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
