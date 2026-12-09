import { FormEvent, useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, PublicBill } from "../api";
import { Amounts, CheckMark, DemoBanner, fmt, Legend, ProgressBar, StatusPill, useInterval, useLive } from "../ui";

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
  if (!bill) return <main className="container narrow muted">Cargando…</main>;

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
        <header className="table-head">
          <p className="kicker">{bill.restaurant}</p>
          <h1>{bill.table_label}</h1>
        </header>

        <section className="ticket stack">
          <Amounts total={bill.total} paid={bill.paid} remaining={bill.remaining} />
          <ProgressBar paid={bill.paid} reserved={bill.reserved} total={bill.total} />
          <Legend paid={bill.paid} reserved={bill.reserved} />
          {(paidShares.length > 0 || pendingShares.length > 0) && (
            <>
              <hr className="tear" />
              <ul className="list compact">
                {[...paidShares, ...pendingShares].map((s) => (
                  <li key={s.id} className={`row between share-${s.status}`}>
                    <span>{s.payer_name}</span>
                    <span className="row gap-sm">
                      <span className="amount">{fmt(s.amount)}</span>
                      <StatusPill status={s.status} label={s.status_label} />
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        {bill.status === "paid" && (
          <section className="closed">
            <CheckMark />
            <h2>La cuenta quedó pagada</h2>
            <p className="muted">Gracias por su visita.</p>
          </section>
        )}
        {bill.status === "cancelled" && <p className="notice">El restaurante canceló esta cuenta. Pide ayuda a tu mesero.</p>}
        {nothingLeft && (
          <p className="notice">
            Todo lo que falta ya está apartado por otras personas. Si alguien no paga a tiempo, su parte se libera en unos
            minutos y podrás tomarla.
          </p>
        )}

        {isOpen && !nothingLeft && mode === null && (
          <section className="choices">
            {bill.equal_amount && (
              <button className="big" onClick={() => setMode("equal")}>
                {equalLabel}
                <span className="choice-amount">{fmt(bill.equal_amount)}</span>
              </button>
            )}
            <button className="big secondary" onClick={() => setMode("custom")}>
              Pagar otra cantidad
            </button>
            {bill.demo && bill.equal_amount && (
              <p className="muted small center">
                En modo demo se cobran {fmt(bill.demo_charge)} en lugar de {fmt(bill.equal_amount)}.
              </p>
            )}
          </section>
        )}

        {isOpen && !nothingLeft && mode !== null && (
          <form className="ticket stack" onSubmit={submit}>
            <div className="row between">
              <h2>{mode === "equal" ? `${equalLabel}: ${fmt(bill.equal_amount)}` : "Pagar otra cantidad"}</h2>
              <button type="button" className="link small" onClick={() => setMode(null)}>
                Cambiar
              </button>
            </div>
            {mode === "custom" && (
              <label>
                ¿Cuánto vas a pagar?
                <span className="hint">Puedes pagar hasta {fmt(bill.available)}.</span>
                <input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="$0.00" required autoFocus />
              </label>
            )}
            <label>
              Tu nombre
              <span className="hint">Así la mesa sabe que ya pagaste.</span>
              <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={60} autoComplete="given-name" />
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
                Tu celular
                <span className="hint">El que tienes registrado en la app de tu banco.</span>
                <input type="tel" inputMode="numeric" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="10 dígitos" required autoComplete="tel-national" />
              </label>
            )}
            <p className="muted small">
              {method === "pn"
                ? "Te llegará una solicitud de cobro CoDi a la app de tu banco. Solo tienes que aceptarla."
                : "Te mostraremos un QR CoDi para pagar desde la app de tu banco."}
            </p>
            {formError && <p className="error">{formError}</p>}
            <button type="submit" disabled={sending} className="big">
              {sending ? "Generando cobro…" : method === "pn" ? "Enviar cobro a mi celular" : "Generar mi QR"}
            </button>
          </form>
        )}
      </main>
    </>
  );
}
