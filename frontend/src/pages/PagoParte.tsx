import { QRCodeSVG } from "qrcode.react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, PublicShare } from "../api";
import { Amounts, Countdown, DemoBanner, fmt, ProgressBar, useInterval, useLive } from "../ui";

export default function PagoParte() {
  const { publicToken, shareToken } = useParams();
  const [data, setData] = useState<PublicShare | null>(null);
  const [error, setError] = useState("");
  const [simulating, setSimulating] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.publicShare(shareToken!));
    } catch (err) {
      setError((err as Error).message);
    }
  }, [shareToken]);

  useEffect(() => {
    load();
  }, [load]);
  useLive(`/api/public/bills/${publicToken}/events`, load);
  useInterval(load, 10000);

  if (error) return <main className="container narrow"><p className="error">{error}</p></main>;
  if (!data) return <main className="container narrow">Cargando…</main>;

  const { share, bill } = data;
  const firstName = share.payer_name.split(" ")[0];

  async function simulate() {
    setSimulating(true);
    try {
      await api.simulatePayment(shareToken!);
      await load();
    } finally {
      setSimulating(false);
    }
  }

  return (
    <>
      <DemoBanner show={bill.demo} />
      <main className="container narrow stack-lg">
        <header>
          <p className="eyebrow">
            {bill.restaurant} · {bill.table_label}
          </p>
          <h1>
            {share.status === "paid" ? `¡Pagado! Gracias, ${firstName}` : `Tu parte: ${fmt(share.amount)}`}
          </h1>
          {bill.demo && share.status !== "paid" && (
            <p className="muted">Tu parte: {fmt(share.amount)} · se cobra {fmt(share.charge_amount)} (demo)</p>
          )}
        </header>

        {share.status === "pending" && (
          <section className="card stack center">
            {share.notice && <p className="notice">{share.notice}</p>}
            {share.method === "pn" ? (
              <>
                <div className="phone-icon" aria-hidden>📲</div>
                <h2>Revisa la app de tu banco</h2>
                <p className="muted">
                  Te mandamos una solicitud de cobro CoDi por {fmt(share.charge_amount)}. Acéptala para pagar.
                </p>
              </>
            ) : (
              <>
                <h2>Escanea con la app de tu banco</h2>
                {share.qr_image ? (
                  <img className="qr" src={`data:image/png;base64,${share.qr_image}`} alt="QR CoDi para pagar" />
                ) : share.qr_string ? (
                  <QRCodeSVG value={share.qr_string} size={240} marginSize={2} className="qr" />
                ) : (
                  <p className="muted">Generando QR…</p>
                )}
                {share.qr_image && (
                  <a className="link small" download={`codi-${bill.table_label}.png`} href={`data:image/png;base64,${share.qr_image}`}>
                    ¿Estás en el mismo celular? Descarga el QR y ábrelo desde tu app bancaria
                  </a>
                )}
              </>
            )}
            <p className="muted small">
              Tu parte está apartada por <Countdown until={share.pay_until} onDone={load} />
            </p>
            <p className="waiting">Esperando pago…</p>
            {bill.dev_simulate && (
              <button className="secondary small" onClick={simulate} disabled={simulating}>
                Simular pago (solo desarrollo)
              </button>
            )}
          </section>
        )}

        {share.status === "paid" && (
          <section className="card closed">
            <div className="check">✓</div>
            <p>
              Pagaste {fmt(share.amount)}
              {bill.demo && ` (se cobró ${fmt(share.charge_amount)} en demo)`}.
            </p>
          </section>
        )}

        {(share.status === "expired" || share.status === "failed") && (
          <section className="card stack center">
            <h2>{share.status === "expired" ? "Se acabó el tiempo para pagar" : "No pudimos generar tu cobro"}</h2>
            <p className="muted">Tu parte se liberó. Puedes intentarlo de nuevo.</p>
            <Link to={`/m/${publicToken}`} className="button big">
              Volver a la mesa
            </Link>
          </section>
        )}

        <section className="card stack">
          <h2>{bill.status === "paid" ? "La cuenta quedó pagada ✓" : "Así va la cuenta"}</h2>
          <Amounts total={bill.total} paid={bill.paid} remaining={bill.remaining} />
          <ProgressBar paid={bill.paid} reserved={bill.reserved} total={bill.total} />
          {share.status === "paid" && bill.status === "open" && (
            <Link to={`/m/${publicToken}`} className="link small">
              Ver la mesa
            </Link>
          )}
        </section>
      </main>
    </>
  );
}
