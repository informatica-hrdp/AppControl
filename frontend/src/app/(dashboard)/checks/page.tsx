"use client";

import { useCallback, useEffect, useState } from "react";
import { History, Pause, Pencil, Play, Plus, Trash2 } from "lucide-react";
import { useAuth } from "@/components/AuthContext";
import { CheckHistoryModal } from "@/components/CheckHistoryModal";
import { StatusBadge } from "@/components/StatusBadge";
import { api } from "@/lib/api";
import { formatExactTime, formatRelativeTime } from "@/lib/time";
import type { CheckType, Host, ServiceCheck } from "@/lib/types";

const PRESETS: { value: CheckType; label: string }[] = [
  { value: "http", label: "Web / API (HTTP/HTTPS)" },
  { value: "ping", label: "Red — Ping ICMP" },
  { value: "tcp", label: "Red — Puerto TCP" },
  { value: "dns", label: "Red — Resolución DNS" },
  { value: "docker_container", label: "Contenedor Docker" },
  { value: "windows_service", label: "Windows — Servicio" },
  { value: "windows_system", label: "Windows — CPU / RAM / Disco" },
  { value: "linux_service", label: "Linux — Servicio systemd" },
  { value: "linux_system", label: "Linux — CPU / RAM / Disco" },
];

export default function ChecksPage() {
  const { isAdmin, canOperate } = useAuth();
  const [checks, setChecks] = useState<ServiceCheck[]>([]);
  const [hosts, setHosts] = useState<Host[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [editingCheckId, setEditingCheckId] = useState<number | null>(null);
  const [historyCheck, setHistoryCheck] = useState<ServiceCheck | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const [name, setName] = useState("");
  const [checkType, setCheckType] = useState<CheckType>("http");
  const [hostId, setHostId] = useState<string>("");
  const [parentCheckId, setParentCheckId] = useState<string>("");
  const [isHostPrimary, setIsHostPrimary] = useState(false);
  const [intervalSec, setIntervalSec] = useState(60);
  const [failureThreshold, setFailureThreshold] = useState(2);

  // Preset dynamic fields
  const [url, setUrl] = useState("");
  const [expectedStatus, setExpectedStatus] = useState(200);
  const [keyword, setKeyword] = useState("");
  const [verifySsl, setVerifySsl] = useState(false);
  const [target, setTarget] = useState("");
  const [port, setPort] = useState("80");
  const [domain, setDomain] = useState("");
  const [serviceName, setServiceName] = useState("");
  const [containerName, setContainerName] = useState("");
  const [maxCpu, setMaxCpu] = useState(90);
  const [maxRam, setMaxRam] = useState(90);
  const [maxDisk, setMaxDisk] = useState(90);

  const load = useCallback(async () => {
    const [chkList, hostList] = await Promise.all([api.listChecks(), api.listHosts()]);
    setChecks(chkList);
    setHosts(hostList);
    setNowMs(Date.now());
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 15000);
    const clock = setInterval(() => setNowMs(Date.now()), 5000);
    return () => {
      clearInterval(timer);
      clearInterval(clock);
    };
  }, [load]);

  function resetForm() {
    setEditingCheckId(null);
    setName("");
    setCheckType("http");
    setHostId("");
    setParentCheckId("");
    setIsHostPrimary(false);
    setIntervalSec(60);
    setFailureThreshold(2);
    setUrl("");
    setExpectedStatus(200);
    setKeyword("");
    setVerifySsl(false);
    setTarget("");
    setPort("80");
    setDomain("");
    setServiceName("");
    setContainerName("");
    setMaxCpu(90);
    setMaxRam(90);
    setMaxDisk(90);
  }

  function startEdit(c: ServiceCheck) {
    setError(null);
    setEditingCheckId(c.id);
    setName(c.name);
    setCheckType(c.check_type);
    setHostId(c.host_id ? String(c.host_id) : "");
    setParentCheckId(c.parent_check_id ? String(c.parent_check_id) : "");
    setIsHostPrimary(c.is_host_primary);
    setIntervalSec(c.interval_seconds);
    setFailureThreshold(c.failure_threshold);

    const cfg = c.config || {};
    setUrl(String(cfg.url ?? ""));
    setExpectedStatus(Number(cfg.expected_status ?? 200));
    setKeyword(String(cfg.keyword ?? ""));
    setVerifySsl(Boolean(cfg.verify_ssl ?? false));
    setTarget(String(cfg.target ?? cfg.nameserver ?? ""));
    setPort(String(cfg.port ?? "80"));
    setDomain(String(cfg.domain ?? ""));
    setServiceName(String(cfg.service_name ?? ""));
    setContainerName(String(cfg.container_name ?? ""));
    setMaxCpu(Number(cfg.max_cpu_pct ?? 90));
    setMaxRam(Number(cfg.max_ram_pct ?? 90));
    setMaxDisk(Number(cfg.max_disk_pct ?? 90));
    setShowForm(true);
  }

  function buildConfig(): Record<string, unknown> {
    switch (checkType) {
      case "http":
        return { url, expected_status: expectedStatus, keyword, verify_ssl: verifySsl };
      case "ping":
        return target ? { target } : {};
      case "tcp":
        return { target, port: Number(port) };
      case "dns":
        return { domain, nameserver: target };
      case "docker_container":
        return { container_name: containerName };
      case "linux_service":
      case "windows_service":
        return { service_name: serviceName };
      case "linux_system":
      case "windows_system":
        return { max_cpu_pct: maxCpu, max_ram_pct: maxRam, max_disk_pct: maxDisk };
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const basePayload = {
      name: name.trim(),
      host_id: hostId ? Number(hostId) : null,
      parent_check_id: parentCheckId ? Number(parentCheckId) : null,
      is_host_primary: isHostPrimary,
      config: buildConfig(),
      interval_seconds: intervalSec,
      failure_threshold: failureThreshold,
    };
    try {
      if (editingCheckId !== null) {
        await api.updateCheck(editingCheckId, basePayload);
      } else {
        await api.createCheck({ ...basePayload, check_type: checkType });
      }
      setShowForm(false);
      resetForm();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error guardando chequeo");
    }
  }

  async function handleRun(id: number) {
    await api.runCheck(id);
    await load();
  }

  async function handleToggle(id: number) {
    await api.toggleCheck(id);
    await load();
  }

  async function handleDelete(chk: ServiceCheck) {
    if (!confirm(`¿Eliminar el chequeo "${chk.name}"?`)) return;
    await api.deleteCheck(chk.id);
    await load();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Chequeos de servicios</h1>
          <p className="text-sm text-slate-500">
            Alta simple por tipo de servicio, con reintentos anti-ruido y dependencias padre-hijo.
          </p>
        </div>
        {isAdmin && (
          <button
            onClick={() => {
              if (showForm) {
                setShowForm(false);
                resetForm();
              } else {
                resetForm();
                setShowForm(true);
              }
            }}
            className="inline-flex items-center gap-2 rounded bg-cobalt-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-cobalt-700"
          >
            <Plus className="h-4 w-4" />
            {showForm ? "Cerrar formulario" : "Nuevo chequeo"}
          </button>
        )}
      </div>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">{error}</div>
      )}

      {showForm && isAdmin && (
        <form onSubmit={handleSubmit} className="rounded-md border border-slate-300 bg-white p-5 space-y-4">
          <h2 className="text-base font-semibold text-slate-900">
            {editingCheckId !== null ? "Editar chequeo" : "Nuevo chequeo"}
          </h2>
          <div className="grid gap-4 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Nombre del chequeo</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="ej. Web Facturación o Servicio DNS"
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Tipo de chequeo</label>
              <select
                value={checkType}
                disabled={editingCheckId !== null}
                onChange={(e) => setCheckType(e.target.value as CheckType)}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
              >
                {PRESETS.map((p) => (
                  <option key={p.value} value={p.value}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Nodo asociado (opcional)</label>
              <select
                value={hostId}
                onChange={(e) => setHostId(e.target.value)}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="">— Sin nodo —</option>
                {hosts.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.name} ({h.host_type})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-4 border-t border-slate-200 pt-4 md:grid-cols-3">
            {checkType === "http" && (
              <>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">URL completa</label>
                  <input
                    required
                    value={url}
                    onChange={(e) => setUrl(e.target.value)}
                    placeholder="http://dummy-web:8080/health"
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Código HTTP esperado</label>
                  <input
                    type="number"
                    value={expectedStatus}
                    onChange={(e) => setExpectedStatus(Number(e.target.value))}
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Texto esperado (opcional)</label>
                  <input
                    value={keyword}
                    onChange={(e) => setKeyword(e.target.value)}
                    placeholder="ej. ok"
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <label className="inline-flex items-center gap-2 text-sm text-slate-700">
                  <input type="checkbox" checked={verifySsl} onChange={(e) => setVerifySsl(e.target.checked)} />
                  Validar certificado SSL
                </label>
              </>
            )}

            {checkType === "ping" && (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  IP / Hostname (vacío usa el del nodo)
                </label>
                <input
                  value={target}
                  onChange={(e) => setTarget(e.target.value)}
                  placeholder="192.168.1.1"
                  className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            )}

            {checkType === "tcp" && (
              <>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">IP / Hostname</label>
                  <input
                    value={target}
                    onChange={(e) => setTarget(e.target.value)}
                    placeholder="192.168.1.10"
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Puerto TCP</label>
                  <input
                    required
                    type="number"
                    value={port}
                    onChange={(e) => setPort(e.target.value)}
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </>
            )}

            {checkType === "dns" && (
              <>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Dominio a resolver</label>
                  <input
                    required
                    value={domain}
                    onChange={(e) => setDomain(e.target.value)}
                    placeholder="dc01.empresa.local"
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Servidor DNS (opcional)</label>
                  <input
                    value={target}
                    onChange={(e) => setTarget(e.target.value)}
                    placeholder="192.168.1.10"
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </>
            )}

            {checkType === "docker_container" && (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Nombre del contenedor</label>
                <input
                  required
                  value={containerName}
                  onChange={(e) => setContainerName(e.target.value)}
                  placeholder="ej. mi-api-prod"
                  className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            )}

            {(checkType === "linux_service" || checkType === "windows_service") && (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Nombre exacto del servicio</label>
                <input
                  required
                  value={serviceName}
                  onChange={(e) => setServiceName(e.target.value)}
                  placeholder={checkType === "windows_service" ? "ej. DNS o Spooler" : "ej. nginx o postgresql"}
                  className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            )}

            {(checkType === "linux_system" || checkType === "windows_system") && (
              <>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Alerta CPU &gt; (%)</label>
                  <input
                    type="number"
                    value={maxCpu}
                    onChange={(e) => setMaxCpu(Number(e.target.value))}
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Alerta RAM &gt; (%)</label>
                  <input
                    type="number"
                    value={maxRam}
                    onChange={(e) => setMaxRam(Number(e.target.value))}
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Alerta Disco &gt; (%)</label>
                  <input
                    type="number"
                    value={maxDisk}
                    onChange={(e) => setMaxDisk(Number(e.target.value))}
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </>
            )}
          </div>

          <div className="grid gap-4 border-t border-slate-200 pt-4 md:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Intervalo (segundos)</label>
              <input
                type="number"
                min={10}
                value={intervalSec}
                onChange={(e) => setIntervalSec(Number(e.target.value))}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Fallos seguidos antes de alertar</label>
              <input
                type="number"
                min={1}
                max={10}
                value={failureThreshold}
                onChange={(e) => setFailureThreshold(Number(e.target.value))}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Depende de chequeo padre</label>
              <select
                value={parentCheckId}
                onChange={(e) => setParentCheckId(e.target.value)}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="">— Ninguno —</option>
                {checks.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end pb-2">
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={isHostPrimary}
                  onChange={(e) => setIsHostPrimary(e.target.checked)}
                />
                Chequeo principal del nodo (silencia hijos si cae)
              </label>
            </div>
          </div>

          <div className="flex justify-end gap-2">
            {editingCheckId !== null && (
              <button
                type="button"
                onClick={() => {
                  setShowForm(false);
                  resetForm();
                }}
                className="rounded border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:bg-slate-50"
              >
                Cancelar
              </button>
            )}
            <button
              type="submit"
              className="rounded bg-cobalt-600 px-4 py-2 text-sm font-medium text-white hover:bg-cobalt-700"
            >
              {editingCheckId !== null ? "Actualizar chequeo" : "Crear chequeo"}
            </button>
          </div>
        </form>
      )}

      <div className="overflow-hidden rounded-md border border-slate-300 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600">
            <tr>
              <th className="px-4 py-2.5">Estado</th>
              <th className="px-4 py-2.5">Nombre</th>
              <th className="px-4 py-2.5">Nodo</th>
              <th className="px-4 py-2.5">Cada</th>
              <th className="px-4 py-2.5">Último chequeo</th>
              <th className="px-4 py-2.5">Última respuesta</th>
              <th className="px-4 py-2.5 text-right">Acciones</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {checks.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-slate-500">
                  Sin chequeos configurados.
                </td>
              </tr>
            ) : (
              checks.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5">
                    <StatusBadge status={c.status} />
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="font-medium text-slate-900">{c.name}</div>
                    <div className="text-xs text-slate-500">{c.check_type}</div>
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">{c.host_name || "—"}</td>
                  <td className="px-4 py-2.5 text-xs tabular-nums text-slate-600">{c.interval_seconds}s</td>
                  <td
                    className="px-4 py-2.5 text-xs tabular-nums text-slate-600"
                    title={formatExactTime(c.last_checked_at)}
                  >
                    {formatRelativeTime(c.last_checked_at, nowMs)}
                  </td>
                  <td className="max-w-md truncate px-4 py-2.5 text-xs text-slate-600">
                    {c.last_message || "Esperando ciclo..."}
                  </td>
                  <td className="px-4 py-2.5 text-right space-x-1.5 whitespace-nowrap">
                    <button
                      onClick={() => setHistoryCheck(c)}
                      title="Ver historial reciente"
                      className="inline-flex items-center rounded border border-slate-300 bg-white p-1.5 text-slate-700 hover:bg-slate-100"
                    >
                      <History className="h-3.5 w-3.5" />
                    </button>
                    {canOperate && (
                      <>
                        <button
                          onClick={() => handleRun(c.id)}
                          title="Ejecutar ahora"
                          className="inline-flex items-center rounded border border-slate-300 bg-white p-1.5 text-slate-700 hover:bg-slate-100"
                        >
                          <Play className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => handleToggle(c.id)}
                          title={c.enabled ? "Pausar" : "Reanudar"}
                          className="inline-flex items-center rounded border border-slate-300 bg-white p-1.5 text-slate-700 hover:bg-slate-100"
                        >
                          <Pause className="h-3.5 w-3.5" />
                        </button>
                      </>
                    )}
                    {isAdmin && (
                      <button
                        onClick={() => startEdit(c)}
                        title="Editar"
                        className="inline-flex items-center rounded border border-slate-300 bg-white p-1.5 text-slate-700 hover:bg-slate-100"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                    )}
                    {isAdmin && (
                      <button
                        onClick={() => handleDelete(c)}
                        title="Eliminar"
                        className="inline-flex items-center rounded border border-red-200 p-1.5 text-red-600 hover:bg-red-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {historyCheck && (
        <CheckHistoryModal check={historyCheck} onClose={() => setHistoryCheck(null)} />
      )}
    </div>
  );
}
