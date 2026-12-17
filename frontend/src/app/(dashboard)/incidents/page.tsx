"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { useAuth } from "@/components/AuthContext";
import { StatusBadge } from "@/components/StatusBadge";
import { api } from "@/lib/api";
import type { AlertLog, Incident } from "@/lib/types";

export default function IncidentsPage() {
  const { canOperate } = useAuth();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [alertLogs, setAlertLogs] = useState<AlertLog[]>([]);

  const load = useCallback(async () => {
    const inc = await api.listIncidents();
    setIncidents(inc);
    if (canOperate) {
      const logs = await api.listAlertLogs();
      setAlertLogs(logs);
    }
  }, [canOperate]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleAck(id: number) {
    await api.ackIncident(id);
    await load();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Incidentes y registro de alertas</h1>
        <p className="text-sm text-slate-500">Historial de caídas detectadas y envíos a Telegram / Gmail.</p>
      </div>

      <section className="overflow-hidden rounded-md border border-slate-300 bg-white">
        <div className="border-b border-slate-200 px-4 py-3 text-sm font-semibold text-slate-900">
          Historial de incidentes
        </div>
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600">
            <tr>
              <th className="px-4 py-2.5">Estado</th>
              <th className="px-4 py-2.5">Servicio / Nodo</th>
              <th className="px-4 py-2.5">Detalle</th>
              <th className="px-4 py-2.5">Inicio</th>
              <th className="px-4 py-2.5">Resolución</th>
              {canOperate && <th className="px-4 py-2.5 text-right">Acuse</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {incidents.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                  No se registraron incidentes todavía.
                </td>
              </tr>
            ) : (
              incidents.map((inc) => (
                <tr key={inc.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5">
                    <StatusBadge status={inc.status} />
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="font-medium text-slate-900">{inc.check_name || `#${inc.check_id}`}</div>
                    <div className="text-xs text-slate-500">
                      {inc.host_name || "—"}
                      {inc.suppressed_by_parent && " · Silenciado por nodo padre"}
                    </div>
                  </td>
                  <td className="max-w-md px-4 py-2.5 text-xs text-slate-700">{inc.summary}</td>
                  <td className="px-4 py-2.5 text-xs tabular-nums text-slate-600">
                    {new Date(inc.started_at).toLocaleString("es-AR")}
                  </td>
                  <td className="px-4 py-2.5 text-xs tabular-nums text-slate-600">
                    {inc.resolved_at ? new Date(inc.resolved_at).toLocaleString("es-AR") : "En curso"}
                  </td>
                  {canOperate && (
                    <td className="px-4 py-2.5 text-right">
                      {inc.acknowledged ? (
                        <span className="text-xs text-emerald-700">Visto por {inc.acknowledged_by}</span>
                      ) : (
                        <button
                          onClick={() => handleAck(inc.id)}
                          className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Acusar recibo
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>

      {canOperate && (
        <section className="overflow-hidden rounded-md border border-slate-300 bg-white">
          <div className="border-b border-slate-200 px-4 py-3 text-sm font-semibold text-slate-900">
            Auditoría de notificaciones enviadas
          </div>
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600">
              <tr>
                <th className="px-4 py-2.5">Canal</th>
                <th className="px-4 py-2.5">Evento</th>
                <th className="px-4 py-2.5">Destino</th>
                <th className="px-4 py-2.5">Resultado</th>
                <th className="px-4 py-2.5">Fecha</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {alertLogs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                    Aún no se enviaron notificaciones.
                  </td>
                </tr>
              ) : (
                alertLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="px-4 py-2 text-xs font-medium uppercase text-slate-700">{log.channel}</td>
                    <td className="px-4 py-2 text-xs text-slate-600">{log.event_type}</td>
                    <td className="px-4 py-2 text-xs text-slate-600">{log.recipient}</td>
                    <td className="px-4 py-2 text-xs">
                      <span className={log.success ? "text-emerald-700" : "text-red-700"}>
                        {log.success ? "OK" : "Error"}: {log.detail}
                      </span>
                    </td>
                    <td className="px-4 py-2 text-xs tabular-nums text-slate-500">
                      {new Date(log.sent_at).toLocaleString("es-AR")}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
