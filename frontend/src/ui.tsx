import { useEffect, useRef, useState } from "react";
import type { Money, ShareStatus } from "./api";

const mxn = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" });

export function fmt(value: Money | number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return mxn.format(typeof value === "string" ? Number(value) : value);
}

/** Se suscribe a un stream SSE y llama `onEvent` en cada evento (y al reconectar). */
export function useLive(url: string | null, onEvent: () => void) {
  const handler = useRef(onEvent);
  handler.current = onEvent;
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    if (!url) return;
    const es = new EventSource(url, { withCredentials: true });
    const fire = () => handler.current();
    const events = ["ready", "share_updated", "bill_updated", "bill_created", "review_added"];
    events.forEach((e) => es.addEventListener(e, fire));
    es.onopen = () => setConnected(true);
    es.onerror = () => setConnected(false); // EventSource reintenta solo
    return () => es.close();
  }, [url]);

  return connected;
}

/** Recarga periódica de respaldo (por si el stream se corta, p. ej. en Render free). */
export function useInterval(fn: () => void, ms: number) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    const id = setInterval(() => ref.current(), ms);
    return () => clearInterval(id);
  }, [ms]);
}

export function ProgressBar({ paid, reserved, total }: { paid: Money; reserved?: Money; total: Money }) {
  const t = Number(total) || 1;
  const p = Math.min(100, (Number(paid) / t) * 100);
  const r = Math.min(100 - p, (Number(reserved ?? 0) / t) * 100);
  return (
    <div className="progress" role="progressbar" aria-valuenow={Math.round(p)} aria-valuemin={0} aria-valuemax={100}>
      <div className="progress-paid" style={{ width: `${p}%` }} />
      <div className="progress-reserved" style={{ width: `${r}%` }} />
    </div>
  );
}

/** Lo que falta en grande; pagado y total como renglón secundario. */
export function Amounts({ total, paid, remaining }: { total: Money; paid: Money; remaining: Money }) {
  const done = Number(remaining) <= 0;
  return (
    <div className="amounts">
      <span className="label">{done ? "Cuenta pagada" : "Falta por pagar"}</span>
      <strong className={done ? "figure done" : "figure"}>{fmt(done ? total : remaining)}</strong>
      {!done && (
        <p className="amounts-sub">
          <strong>{fmt(paid)}</strong> pagado de {fmt(total)}
        </p>
      )}
    </div>
  );
}

export function Legend({ paid, reserved }: { paid: Money; reserved: Money }) {
  if (Number(paid) <= 0 && Number(reserved) <= 0) return null;
  return (
    <div className="legend">
      {Number(paid) > 0 && <span className="l-paid">Pagado</span>}
      {Number(reserved) > 0 && <span className="l-held">{fmt(reserved)} apartado, esperando pago</span>}
    </div>
  );
}

export function CheckMark() {
  return (
    <div className="check" aria-hidden>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        <path d="M5 12.5l4.5 4.5L19 7.5" />
      </svg>
    </div>
  );
}

export function PhoneIcon() {
  return (
    <svg className="phone-icon" viewBox="0 0 48 48" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden>
      <rect x="13" y="4" width="22" height="40" rx="4" />
      <path d="M21 38h6" strokeLinecap="round" />
      <path d="M19 20l4 4 7-8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function StatusPill({ status, label }: { status: ShareStatus; label: string }) {
  return <span className={`pill pill-${status}`}>{label}</span>;
}

export function DemoBanner({ show }: { show: boolean }) {
  if (!show) return null;
  return <div className="demo-banner">Modo demo: cada parte se cobra $0.01 por CoDi</div>;
}

export function Countdown({ until, onDone }: { until: string; onDone?: () => void }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const left = Math.max(0, Math.floor((new Date(until).getTime() - now) / 1000));
  const done = useRef(false);
  useEffect(() => {
    if (left === 0 && !done.current) {
      done.current = true;
      onDone?.();
    }
  }, [left, onDone]);
  const mm = String(Math.floor(left / 60)).padStart(2, "0");
  const ss = String(left % 60).padStart(2, "0");
  return (
    <span className={left < 60 ? "countdown warn" : "countdown"}>
      {mm}:{ss}
    </span>
  );
}
