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

  if (!user) return <main className="container muted">Cargando…</main>;

  return (
    <>
      <DemoBanner show={demo} />
      <main className="container stack-lg">
        <header className="caja-head">
          <div>
            <p className="kicker">{restaurant}</p>
            <h1>Caja</h1>
          </div>
          <button className="secondary small" onClick={logout}>
            Cerrar sesión
          </button>
        </header>

        <NewBill onCreated={(id) => navigate(`/caja/cuentas/${id}`)} />

        {review.length > 0 && (
          <section className="ticket plain review stack">
            <h2>
              Pagos por revisar <span className="badge">{review.length}</span>
            </h2>
            <ul className="list">
              {review.map((p) => (
                <li key={p.transaction_id} className="stack gap-sm">
                  <strong>
                    {OUTCOME_LABEL[p.outcome]}: {fmt(p.amount)}
                  </strong>
                  <div className="meta">
                    <span>{new Date(p.received_at).toLocaleString("es-MX")}</span>
                    <span>Referencia {p.transaction_id.slice(-8)}</span>
                    {p.bill_id ? <Link to={`/caja/cuentas/${p.bill_id}`}>Ver cuenta</Link> : <span>Sin cuenta</span>}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section className="stack">
          <div className="section-title">
            <h2>Cuentas abiertas</h2>
            {review.length === 0 && <span className="muted small">Sin pagos por revisar</span>}
          </div>
          {open.length === 0 ? (
            <p className="empty">No hay cuentas abiertas. Abre una cuando una mesa pida la cuenta.</p>
          ) : (
            <div className="grid">
              {open.map((b) => (
                <BillCard key={b.id} bill={b} />
              ))}
            </div>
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
  const isClosed = bill.status === "paid";
  return (
    <Link to={`/caja/cuentas/${bill.id}`} className={isClosed ? "ticket bill-card is-closed" : "ticket bill-card"}>
      <div className="row between">
        <span className="table">{bill.table_label}</span>
        {isClosed ? <span className="pill pill-paid">Pagada</span> : <span className="muted small">{bill.parts} personas</span>}
      </div>
      <ProgressBar paid={bill.paid} reserved={bill.reserved} total={bill.total} />
      <div className="row between small">
        {isClosed ? (
          <span>{fmt(bill.total)}</span>
        ) : (
          <>
            <span className="muted">
              {fmt(bill.paid)} de {fmt(bill.total)}
            </span>
            <span className="left">Falta {fmt(bill.remaining)}</span>
          </>
        )}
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
        Abrir cuenta nueva
      </button>
    );

  return (
    <form className="ticket stack new-bill-form" onSubmit={submit}>
      <h2>Cuenta nueva</h2>
      <label>
        Mesa
        <input value={table} onChange={(e) => setTable(e.target.value)} placeholder="Mesa 4" required autoFocus maxLength={60} />
      </label>
      <div className="row">
        <label className="grow">
          Total de la cuenta
          <input inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} placeholder="$0.00" required />
        </label>
        <label className="narrow-field">
          Personas
          <input type="number" min={1} max={50} value={parts} onChange={(e) => setParts(e.target.value)} required />
        </label>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="row">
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
