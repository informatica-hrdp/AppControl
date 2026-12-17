"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { StatusBadge } from "@/components/StatusBadge";
import { api } from "@/lib/api";
import { formatExactTime, formatRelativeTime } from "@/lib/time";
import type { CheckResultItem, ServiceCheck } from "@/lib/types";

export function CheckHistoryModal({
  check,
  onClose,
}: {
  check: ServiceCheck;
  onClose: () => void;
}) {
  const [results, setResults] = useState<CheckResultItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    api
      .getCheckResults(check.id, 30)
      .then(setResults)
      .catch((err) => setError(err instanceof Error ? err.message : "Error cargando historial"))
      .finally(() => setLoading(false));
  }, [check.id]);

  const okCount = results.filter((r) => r.status === "up").length;
  const uptimePct = results.length > 0 ? Math.round((okCount * 1000) / results.length) / 10 : null;
  const latencies = results.map((r) => r.latency_ms).filter((v): v is number => v !== null);
  const avgLatency =
    latencies.length > 0 ? Math.round((latencies.reduce((a, b) => a + b, 0) / latencies.length) * 10) / 10 : null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
      <div className="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-lg border border-slate-300 bg-white">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2.5">
              <h2 className="text-base font-semibold text-slate-900">{check.name}</h2>
              <StatusBadge status={check.status} />
            </div>
            <p className="text-xs text-slate-500">
              {check.host_name ? `${check.host_name} · ` : ""}
              Últimas {results.length} ejecuciones registradas
              {uptimePct !== null && ` · Disponibilidad en muestra: ${uptimePct}%`}
              {avgLatency !== null && ` · Latencia media: ${avgLatency} ms`}
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            title="Cerrar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="overflow-y-auto p-4">
          {loading ? (
            <div className="py-6 text-center text-sm text-slate-500">Cargando historial...</div>
          ) : error ? (
            <div className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>
          ) : results.length === 0 ? (
            <div className="py-6 text-center text-sm text-slate-500">
              Todavía no hay ejecuciones registradas para este chequeo.
            </div>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600">
                <tr>
                  <th className="px-3 py-2">Estado</th>
                  <th className="px-3 py-2">Latencia</th>
                  <th className="px-3 py-2">Detalle</th>
                  <th className="px-3 py-2">Cuándo</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {results.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-3 py-2">
                      <StatusBadge status={r.status} />
                    </td>
                    <td className="px-3 py-2 text-xs tabular-nums text-slate-700">
                      {r.latency_ms !== null ? `${r.latency_ms} ms` : "—"}
                    </td>
                    <td className="max-w-sm px-3 py-2 text-xs text-slate-700">{r.message || "—"}</td>
                    <td
                      className="px-3 py-2 text-xs tabular-nums text-slate-500"
                      title={formatExactTime(r.checked_at)}
                    >
                      {formatRelativeTime(r.checked_at)} ({formatExactTime(r.checked_at)})
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
