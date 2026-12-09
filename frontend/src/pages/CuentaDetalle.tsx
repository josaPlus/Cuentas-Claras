import { QRCodeSVG } from "qrcode.react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError, BillDetail } from "../api";
import { Amounts, CheckMark, DemoBanner, fmt, Legend, ProgressBar, StatusPill, useInterval, useLive } from "../ui";

export default function CuentaDetalle() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [data, setData] = useState<BillDetail | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.getBill(id!));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) navigate("/login");
      else setError((err as Error).message);
    }
  }, [id, navigate]);

  useEffect(() => {
    load();
  }, [load]);
  useLive(`/api/bills/${id}/events`, load);
  useInterval(load, 20000);

  if (error) return <main className="container"><p className="error">{error}</p></main>;
  if (!data) return <main className="container muted">Cargando…</main>;

  const { bill, shares, demo } = data;
  const visible = shares.filter((s) => s.status !== "failed");
  const canCancel = bill.status === "open" && Number(bill.paid) === 0;

  async function copy() {
    await navigator.clipboard?.writeText(bill.public_url);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  async function cancel() {
    if (!confirm(`¿Cancelar la cuenta de ${bill.table_label}?`)) return;
    try {
      setData(await api.cancelBill(bill.id));
    } catch (err) {
      alert((err as Error).message);
    }
  }

  return (
    <>
      <DemoBanner show={demo} />
      <main className="container stack-lg">
        <Link to="/caja" className="back">
          Volver a la caja
        </Link>
        <header className="caja-head">
          <h1>{bill.table_label}</h1>
          {bill.status === "open" && (
            <span className="muted">
              {bill.parts} personas, {fmt(bill.per_part)} cada una
            </span>
          )}
        </header>

        <div className="detail-layout">
          <section className="ticket qr-card">
            {bill.status === "paid" ? (
              <div className="closed">
                <CheckMark />
                <h2>Cuenta cerrada</h2>
                <p className="muted">
                  Se pagó completa
                  {bill.closed_at &&
                    ` a las ${new Date(bill.closed_at).toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit" })}`}
                  .
                </p>
              </div>
            ) : bill.status === "cancelled" ? (
              <div className="closed">
                <h2>Cuenta cancelada</h2>
              </div>
            ) : (
              <>
                <h2>Muestra este código a la mesa</h2>
                <p className="muted small">Cada quien lo escanea con su cámara y paga su parte.</p>
                <QRCodeSVG value={bill.public_url} size={260} marginSize={2} className="qr" fgColor="#172042" />
                <button className="link small" onClick={copy}>
                  {copied ? "Link copiado" : "Copiar link de la mesa"}
                </button>
              </>
            )}
          </section>

          <section className="stack">
            <div className="ticket plain stack">
              <Amounts total={bill.total} paid={bill.paid} remaining={bill.remaining} />
              <ProgressBar paid={bill.paid} reserved={bill.reserved} total={bill.total} />
              <Legend paid={bill.paid} reserved={bill.reserved} />
            </div>

            <div className="ticket plain stack">
              <h2>Quién ya eligió su parte</h2>
              {visible.length === 0 ? (
                <p className="empty">Nadie ha elegido su parte todavía.</p>
              ) : (
                <ul className="list">
                  {visible.map((s) => (
                    <li key={s.id} className={`row between share-${s.status}`}>
                      <div>
                        <strong>{s.payer_name}</strong>
                        <div className="muted small">
                          {s.method === "pn" ? "Cobro a celular" : "Código QR"}
                          {demo && `, se cobra ${fmt(s.charge_amount)} en demo`}
                        </div>
                      </div>
                      <div className="right">
                        <span className="amount">{fmt(s.amount)}</span>
                        <StatusPill status={s.status} label={s.status_label} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {canCancel && (
              <button className="danger-link" onClick={cancel}>
                Cancelar cuenta
              </button>
            )}
          </section>
        </div>
      </main>
    </>
  );
}
