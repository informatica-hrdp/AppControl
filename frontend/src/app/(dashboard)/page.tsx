"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { History, Play, RefreshCw } from "lucide-react";
import { useAuth } from "@/components/AuthContext";
import { CheckHistoryModal } from "@/components/CheckHistoryModal";
import { StatusBadge } from "@/components/StatusBadge";
import { api } from "@/lib/api";
import { formatExactTime, formatRelativeTime } from "@/lib/time";
import type { DashboardSummary, Incident, ServiceCheck } from "@/lib/types";

export default function OverviewPage() {
  const { canOperate } = useAuth();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [checks, setChecks] = useState<ServiceCheck[]>([]);
  const [openIncidents, setOpenIncidents] = useState<Incident[]>([]);
  const [loading, setLoading] = useState(true);
  const [runningId, setRunningId] = useState<number | null>(null);
  const [historyCheck, setHistoryCheck] = useState<ServiceCheck | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const loadData = useCallback(async () => {
    try {
      const [sum, chk, inc] = await Promise.all([
        api.summary(),
        api.listChecks(),
        api.listIncidents("open"),
      ]);
      setSummary(sum);
      setChecks(chk);
      setOpenIncidents(inc);
      setNowMs(Date.now());
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 15000);
    const clock = setInterval(() => setNowMs(Date.now()), 5000);
    return () => {
      clearInterval(timer);
      clearInterval(clock);
    };
  }, [loadData]);

  async function handleRunNow(checkId: number) {
    setRunningId(checkId);
    try {
      await api.runCheck(checkId);
      await loadData();
    } finally {
      setRunningId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Estado general de servicios</h1>
          <p className="text-sm text-slate-500">Actualización automática cada 15 segundos</p>
        </div>
        <button
          onClick={loadData}
          className="inline-flex items-center gap-2 rounded border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-4 w-4" />
          Actualizar
        </button>
      </div>

      {summary && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          <div className="rounded-md border border-slate-300 bg-white p-4">
            <div className="text-xs font-medium text-slate-500">Operativos</div>
            <div className="mt-1 text-2xl font-semibold text-emerald-700 tabular-nums">
              {summary.checks_up}
              <span className="ml-1 text-sm font-normal text-slate-400">/ {summary.total_checks}</span>
            </div>
          </div>

          <div className="rounded-md border border-slate-300 bg-white p-4">
            <div className="text-xs font-medium text-slate-500">Caídos</div>
            <div className="mt-1 text-2xl font-semibold text-red-700 tabular-nums">{summary.checks_down}</div>
          </div>

          <div className="rounded-md border border-slate-300 bg-white p-4">
            <div className="text-xs font-medium text-slate-500">Advertencias</div>
            <div className="mt-1 text-2xl font-semibold text-amber-600 tabular-nums">
              {summary.checks_degraded}
            </div>
          </div>

          <div className="rounded-md border border-slate-300 bg-white p-4">
            <div className="text-xs font-medium text-slate-500">Incidentes abiertos</div>
            <div className="mt-1 text-2xl font-semibold text-slate-900 tabular-nums">
              {summary.open_incidents}
            </div>
          </div>

          <div className="rounded-md border border-slate-300 bg-white p-4">
            <div className="text-xs font-medium text-slate-500">Latencia media</div>
            <div className="mt-1 text-2xl font-semibold text-slate-900 tabular-nums">
              {summary.avg_latency_ms !== null ? `${summary.avg_latency_ms} ms` : "—"}
            </div>
          </div>
        </div>
      )}

      {openIncidents.length > 0 && (
        <section className="rounded-md border border-red-300 bg-red-50 p-4">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-red-900">
              Incidentes activos ({openIncidents.length})
            </h2>
            <Link href="/incidents" className="text-xs font-medium text-red-800 underline">
              Gestionar incidentes
            </Link>
          </div>
          <div className="space-y-2">
            {openIncidents.slice(0, 5).map((inc) => (
              <div
                key={inc.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-red-200 bg-white px-3 py-2 text-sm"
              >
                <div>
                  <span className="font-medium text-slate-900">{inc.check_name}</span>
                  {inc.host_name && <span className="ml-2 text-xs text-slate-500">({inc.host_name})</span>}
                  <div className="text-xs text-red-700">{inc.summary}</div>
                </div>
                <span className="text-xs text-slate-500 tabular-nums">
                  Desde {new Date(inc.started_at).toLocaleString("es-AR")}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="overflow-hidden rounded-md border border-slate-300 bg-white">
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Semáforo de servicios</h2>
          <Link href="/checks" className="text-xs font-medium text-cobalt-600 hover:underline">
            Administrar chequeos
          </Link>
        </div>

        {loading ? (
          <div className="p-6 text-sm text-slate-500">Cargando servicios...</div>
        ) : checks.length === 0 ? (
          <div className="p-6 text-sm text-slate-500">
            Todavía no hay chequeos configurados. Agregá primero un{" "}
            <Link href="/hosts" className="font-medium text-cobalt-600 underline">
              servidor o nodo
            </Link>{" "}
            y luego creá tus chequeos.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600">
                <tr>
                  <th className="px-4 py-2.5">Estado</th>
                  <th className="px-4 py-2.5">Servicio</th>
                  <th className="px-4 py-2.5">Nodo</th>
                  <th className="px-4 py-2.5">Tipo</th>
                  <th className="px-4 py-2.5">Latencia</th>
                  <th className="px-4 py-2.5">Último chequeo</th>
                  <th className="px-4 py-2.5">Último detalle</th>
                  <th className="px-4 py-2.5 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {checks.map((chk) => (
                  <tr key={chk.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <StatusBadge status={chk.status} />
                    </td>
                    <td className="px-4 py-2.5 font-medium text-slate-900">{chk.name}</td>
                    <td className="px-4 py-2.5 text-slate-600">{chk.host_name || "—"}</td>
                    <td className="px-4 py-2.5 text-xs text-slate-600">{chk.check_type}</td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-700">
                      {chk.last_latency_ms !== null ? `${chk.last_latency_ms} ms` : "—"}
                    </td>
                    <td
                      className="px-4 py-2.5 text-xs tabular-nums text-slate-600"
                      title={formatExactTime(chk.last_checked_at)}
                    >
                      {formatRelativeTime(chk.last_checked_at, nowMs)}
                    </td>
                    <td className="max-w-md truncate px-4 py-2.5 text-xs text-slate-600">
                      {chk.last_message || "Pendiente de ejecución"}
                    </td>
                    <td className="px-4 py-2.5 text-right space-x-1.5 whitespace-nowrap">
                      <button
                        onClick={() => setHistoryCheck(chk)}
                        title="Ver historial reciente"
                        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <History className="h-3 w-3" />
                        Historial
                      </button>
                      {canOperate && (
                        <button
                          onClick={() => handleRunNow(chk.id)}
                          disabled={runningId === chk.id}
                          className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                        >
                          <Play className="h-3 w-3" />
                          {runningId === chk.id ? "Probando..." : "Probar"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {historyCheck && (
        <CheckHistoryModal check={historyCheck} onClose={() => setHistoryCheck(null)} />
      )}
    </div>
  );
}
