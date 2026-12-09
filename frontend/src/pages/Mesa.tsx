import { FormEvent, useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, PublicBill } from "../api";
import { Amounts, DemoBanner, fmt, ProgressBar, StatusPill, useInterval, useLive } from "../ui";

const STORE = "cc_diner";

export default function Mesa() {
  const { publicToken } = useParams();
  const navigate = useNavigate();
  const [bill, setBill] = useState<PublicBill | null>(null);
  const [error, setError] = useState("");

  const saved = JSON.parse(localStorage.getItem(STORE) ?? "{}");
  const [mode, setMode] = useState<"equal" | "custom" | null>(null);
  const [name, setName] = useState<string>(saved.name ?? "");
  const [phone, setPhone] = useState<string>(saved.phone ?? "");
  const [method, setMethod] = useState<"pn" | "qr">("pn");
  const [amount, setAmount] = useState("");
  const [formError, setFormError] = useState("");
  const [sending, setSending] = useState(false);

  const load = useCallback(async () => {
    try {
      setBill(await api.publicBill(publicToken!));
    } catch (err) {
      setError((err as Error).message);
    }
  }, [publicToken]);

  useEffect(() => {
    load();
  }, [load]);
  useLive(`/api/public/bills/${publicToken}/events`, load);
  useInterval(load, 20000);

  if (error) return <main className="container narrow"><p className="error">{error}</p></main>;
  if (!bill) return <main className="container narrow">Cargando…</main>;

  const paidShares = bill.shares.filter((s) => s.status === "paid");
  const pendingShares = bill.shares.filter((s) => s.status === "pending");
  const isOpen = bill.status === "open";
  const nothingLeft = isOpen && Number(bill.available) <= 0;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    const cleanPhone = phone.replace(/\D/g, "");
    if (method === "pn" && cleanPhone.length !== 10) return setFormError("Escribe tu celular a 10 dígitos.");
    let value: string | undefined;
    if (mode === "custom") {
      const n = Number(amount.replace(/[$,\s]/g, ""));
      if (!(n > 0)) return setFormError("Escribe una cantidad mayor a $0.");
      if (n > Number(bill!.available)) return setFormError(`Solo faltan ${fmt(bill!.available)} por pagar.`);
      value = n.toFixed(2);
    }
    setSending(true);
    try {
      localStorage.setItem(STORE, JSON.stringify({ name, phone: cleanPhone }));
      const r = await api.createShare(publicToken!, {
        payer_name: name,
        phone: method === "pn" ? cleanPhone : cleanPhone || undefined,
        method,
        mode: mode!,
        amount: value,
      });
      navigate(`/m/${publicToken}/p/${r.share_token}`);
    } catch (err) {
      setFormError((err as Error).message);
      load();
    } finally {
      setSending(false);
    }
  }

  const equalLabel = bill.equal_is_rest ? "Pagar lo que falta" : "Pagar mi parte";

  return (
    <>
      <DemoBanner show={bill.demo} />
      <main className="container narrow stack-lg">
        <header>
          <p className="eyebrow">{bill.restaurant}</p>
          <h1>{bill.table_label}</h1>
        </header>

        <section className="card stack">
          <Amounts total={bill.total} paid={bill.paid} remaining={bill.remaining} />
          <ProgressBar paid={bill.paid} reserved={bill.reserved} total={bill.total} />
          {(paidShares.length > 0 || pendingShares.length > 0) && (
            <ul className="list compact">
              {[...paidShares, ...pendingShares].map((s) => (
                <li key={s.id} className="row between">
                  <span>{s.payer_name}</span>
                  <span className="row gap-sm">
                    {fmt(s.amount)} <StatusPill status={s.status} label={s.status_label} />
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        {bill.status === "paid" && (
          <section className="card closed">
            <div className="check">✓</div>
            <h2>¡Cuenta pagada!</h2>
            <p className="muted">Gracias por su visita.</p>
          </section>
        )}
        {bill.status === "cancelled" && <p className="card">Esta cuenta fue cancelada por el restaurante.</p>}
        {nothingLeft && (
          <p className="card muted">Todo lo que falta ya está apartado. Si alguien no paga a tiempo, se libera en unos minutos.</p>
        )}

        {isOpen && !nothingLeft && mode === null && (
          <section className="stack">
            {bill.equal_amount && (
              <button className="big" onClick={() => setMode("equal")}>
                {equalLabel} ({fmt(bill.equal_amount)})
              </button>
            )}
            <button className="big secondary" onClick={() => setMode("custom")}>
              Pagar otra cantidad
            </button>
            {bill.demo && bill.equal_amount && (
              <p className="muted small center">Tu parte: {fmt(bill.equal_amount)} · se cobra {fmt(bill.demo_charge)} (demo)</p>
            )}
          </section>
        )}

        {isOpen && !nothingLeft && mode !== null && (
          <form className="card stack" onSubmit={submit}>
            <div className="row between">
              <h2>{mode === "equal" ? `${equalLabel}: ${fmt(bill.equal_amount)}` : "Pagar otra cantidad"}</h2>
              <button type="button" className="link small" onClick={() => setMode(null)}>
                Cambiar
              </button>
            </div>
            {mode === "custom" && (
              <label>
                ¿Cuánto vas a pagar? <span className="muted small">(máximo {fmt(bill.available)})</span>
                <input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="$0.00" required autoFocus />
              </label>
            )}
            <label>
              Tu nombre
              <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={60} placeholder="Para que la mesa sepa que ya pagaste" />
            </label>

            <fieldset className="segmented">
              <legend>¿Cómo quieres pagar?</legend>
              <label className={method === "pn" ? "active" : ""}>
                <input type="radio" name="method" checked={method === "pn"} onChange={() => setMethod("pn")} />
                Cobro a mi celular
              </label>
              <label className={method === "qr" ? "active" : ""}>
                <input type="radio" name="method" checked={method === "qr"} onChange={() => setMethod("qr")} />
                Código QR
              </label>
            </fieldset>

            {method === "pn" && (
              <label>
                Tu celular (el de tu app bancaria)
                <input type="tel" inputMode="numeric" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="10 dígitos" required />
              </label>
            )}
            <p className="muted small">
              {method === "pn"
                ? "Te llegará una solicitud de cobro CoDi a la app de tu banco. Solo tienes que aceptarla."
                : "Te mostraremos un QR CoDi para pagar desde la app de tu banco."}
            </p>
            {formError && <p className="error">{formError}</p>}
            <button type="submit" disabled={sending} className="big">
              {sending ? "Generando cobro…" : "Continuar"}
            </button>
          </form>
        )}
      </main>
    </>
  );
}
