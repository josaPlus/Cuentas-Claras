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

export function Amounts({ total, paid, remaining }: { total: Money; paid: Money; remaining: Money }) {
  return (
    <div className="amounts">
      <div>
        <span className="label">Total</span>
        <strong>{fmt(total)}</strong>
      </div>
      <div>
        <span className="label">Pagado</span>
        <strong className="ok">{fmt(paid)}</strong>
      </div>
      <div>
        <span className="label">Falta</span>
        <strong>{fmt(remaining)}</strong>
      </div>
    </div>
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
