"use client";

import { useCallback, useEffect, useState } from "react";
import { Pencil, Plus, Search, Trash2, Wifi } from "lucide-react";
import { useAuth } from "@/components/AuthContext";
import { StatusBadge } from "@/components/StatusBadge";
import { api } from "@/lib/api";
import type { DiscoveredItem, Host, HostType } from "@/lib/types";

const HOST_TYPE_LABELS: Record<HostType, string> = {
  windows: "Windows Server (WinRM)",
  linux: "Servidor Linux (SSH)",
  docker_local: "Docker Local (Dokploy)",
  network: "Red / Router / Switch",
  web: "Sitio Web / API",
};

export default function HostsPage() {
  const { isAdmin, canOperate } = useAuth();
  const [hosts, setHosts] = useState<Host[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [editingHostId, setEditingHostId] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Form state
  const [name, setName] = useState("");
  const [hostType, setHostType] = useState<HostType>("linux");
  const [address, setAddress] = useState("");
  const [port, setPort] = useState<string>("");
  const [username, setUsername] = useState("");
  const [authType, setAuthType] = useState<"password" | "ssh_key" | "none">("password");
  const [secret, setSecret] = useState("");
  const [winrmSsl, setWinrmSsl] = useState(false);
  const [verifySsl, setVerifySsl] = useState(false);
  const [description, setDescription] = useState("");

  // Discovery modal state
  const [discoverHost, setDiscoverHost] = useState<Host | null>(null);
  const [discovered, setDiscovered] = useState<DiscoveredItem[]>([]);
  const [discoverFilter, setDiscoverFilter] = useState("");
  const [discoverLoading, setDiscoverLoading] = useState(false);

  const load = useCallback(async () => {
    const list = await api.listHosts();
    setHosts(list);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function resetForm() {
    setEditingHostId(null);
    setName("");
    setHostType("linux");
    setAddress("");
    setPort("22");
    setUsername("");
    setAuthType("password");
    setSecret("");
    setWinrmSsl(false);
    setVerifySsl(false);
    setDescription("");
  }

  function startEdit(h: Host) {
    setError(null);
    setFeedback(null);
    setEditingHostId(h.id);
    setName(h.name);
    setHostType(h.host_type);
    setAddress(h.address);
    setPort(h.port ? String(h.port) : "");
    setUsername(h.username || "");
    setAuthType(h.auth_type);
    setSecret("");
    setWinrmSsl(h.winrm_use_ssl);
    setVerifySsl(h.verify_ssl);
    setDescription(h.description || "");
    setShowForm(true);
  }

  function handleTypeChange(nextType: HostType) {
    setHostType(nextType);
    if (nextType === "windows") {
      setPort("5985");
      setAuthType("password");
    } else if (nextType === "linux") {
      setPort("22");
      setAuthType("password");
    } else if (nextType === "docker_local") {
      setAddress("http://docker-socket-proxy:2375");
      setPort("");
      setAuthType("none");
    } else {
      setPort("");
      setAuthType("none");
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setFeedback(null);
    const payload = {
      name: name.trim(),
      host_type: hostType,
      address: address.trim(),
      port: port ? Number(port) : null,
      username: username.trim() || null,
      auth_type: authType,
      secret: secret || null,
      winrm_use_ssl: winrmSsl,
      winrm_transport: "ntlm",
      verify_ssl: verifySsl,
      description: description.trim() || null,
    };
    try {
      if (editingHostId !== null) {
        await api.updateHost(editingHostId, payload);
        setFeedback("Nodo actualizado correctamente.");
      } else {
        await api.createHost(payload);
        setFeedback("Nodo guardado correctamente.");
      }
      setShowForm(false);
      resetForm();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error guardando nodo");
    }
  }

  async function handleTest(host: Host) {
    setError(null);
    setFeedback(`Probando conexión a ${host.name}...`);
    try {
      const res = await api.testHost(host.id);
      setFeedback(`${host.name}: ${res.message}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al probar conexión");
    }
  }

  async function handleDiscover(host: Host, kind?: string) {
    setError(null);
    setDiscoverHost(host);
    setDiscovered([]);
    setDiscoverFilter("");
    setDiscoverLoading(true);
    try {
      const items = await api.discoverHost(host.id, kind);
      setDiscovered(items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al descubrir recursos");
      setDiscoverHost(null);
    } finally {
      setDiscoverLoading(false);
    }
  }

  async function handleQuickAddCheck(item: DiscoveredItem) {
    if (!discoverHost) return;
    const config =
      item.suggested_check_type === "docker_container"
        ? { container_name: item.name }
        : { service_name: item.name };
    try {
      await api.createCheck({
        name: `${discoverHost.name}: ${item.name}`,
        check_type: item.suggested_check_type,
        host_id: discoverHost.id,
        config,
        interval_seconds: 60,
        failure_threshold: 2,
      });
      setFeedback(`Chequeo agregado para ${item.name} en ${discoverHost.name}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo agregar el chequeo");
    }
  }

  async function handleDelete(host: Host) {
    if (!confirm(`¿Eliminar el nodo "${host.name}" y todos sus chequeos asociados?`)) return;
    await api.deleteHost(host.id);
    await load();
  }

  const filteredDiscovered = discovered.filter(
    (d) =>
      d.name.toLowerCase().includes(discoverFilter.toLowerCase()) ||
      d.display_name.toLowerCase().includes(discoverFilter.toLowerCase()),
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Servidores y Nodos</h1>
          <p className="text-sm text-slate-500">
            Configurá una vez cómo se conecta cada servidor Windows, Linux, Docker o equipo de red.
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
            {showForm ? "Cerrar formulario" : "Nuevo nodo"}
          </button>
        )}
      </div>

      {feedback && (
        <div className="rounded border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {feedback}
        </div>
      )}
      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">{error}</div>
      )}

      {showForm && isAdmin && (
        <form onSubmit={handleSubmit} className="rounded-md border border-slate-300 bg-white p-5 space-y-4">
          <h2 className="text-base font-semibold text-slate-900">
            {editingHostId !== null ? "Editar servidor o nodo" : "Registrar servidor o nodo"}
          </h2>
          <div className="grid gap-4 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Nombre identificador</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="ej. SRV-AD01 o Web-Facturacion"
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Tipo de nodo</label>
              <select
                value={hostType}
                onChange={(e) => handleTypeChange(e.target.value as HostType)}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              >
                {Object.entries(HOST_TYPE_LABELS).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                {hostType === "web" ? "URL base" : hostType === "docker_local" ? "URL Proxy Docker" : "IP o Hostname"}
              </label>
              <input
                required
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder={hostType === "web" ? "https://intranet.empresa.local" : "192.168.1.10"}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          {(hostType === "windows" || hostType === "linux") && (
            <div className="grid gap-4 border-t border-slate-200 pt-4 md:grid-cols-4">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Puerto</label>
                <input
                  type="number"
                  value={port}
                  onChange={(e) => setPort(e.target.value)}
                  placeholder={hostType === "windows" ? "5985" : "22"}
                  className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Usuario</label>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder={hostType === "windows" ? "DOMINIO\\svc_monitor" : "monitor"}
                  className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Autenticación</label>
                <select
                  value={authType}
                  onChange={(e) => setAuthType(e.target.value as "password" | "ssh_key" | "none")}
                  className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="password">Contraseña</option>
                  {hostType === "linux" && <option value="ssh_key">Llave privada SSH</option>}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  {authType === "ssh_key" ? "Llave privada PEM" : "Contraseña"}
                </label>
                {authType === "ssh_key" ? (
                  <textarea
                    rows={2}
                    value={secret}
                    onChange={(e) => setSecret(e.target.value)}
                    className="w-full rounded border border-slate-300 px-3 py-1.5 text-xs"
                  />
                ) : (
                  <input
                    type="password"
                    value={secret}
                    onChange={(e) => setSecret(e.target.value)}
                    placeholder={editingHostId !== null ? "Dejar vacío para mantener la actual" : ""}
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                  />
                )}
              </div>
            </div>
          )}

          {hostType === "windows" && (
            <div className="flex flex-wrap gap-6 text-sm text-slate-700">
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={winrmSsl}
                  onChange={(e) => {
                    setWinrmSsl(e.target.checked);
                    setPort(e.target.checked ? "5986" : "5985");
                  }}
                />
                Usar WinRM sobre HTTPS (5986)
              </label>
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={verifySsl}
                  onChange={(e) => setVerifySsl(e.target.checked)}
                />
                Validar certificado SSL estrictamente
              </label>
            </div>
          )}

          <div className="flex items-center justify-between gap-4">
            <input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Nota opcional (ej. Controlador de dominio principal)"
              className="w-full max-w-md rounded border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="flex items-center gap-2">
              {editingHostId !== null && (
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
                {editingHostId !== null ? "Actualizar nodo" : "Guardar nodo"}
              </button>
            </div>
          </div>
        </form>
      )}

      <div className="overflow-hidden rounded-md border border-slate-300 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600">
            <tr>
              <th className="px-4 py-2.5">Estado</th>
              <th className="px-4 py-2.5">Nombre</th>
              <th className="px-4 py-2.5">Tipo</th>
              <th className="px-4 py-2.5">Dirección</th>
              <th className="px-4 py-2.5">Usuario</th>
              <th className="px-4 py-2.5 text-right">Acciones</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {hosts.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                  No hay nodos cargados todavía.
                </td>
              </tr>
            ) : (
              hosts.map((h) => (
                <tr key={h.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5">
                    <StatusBadge status={h.status} />
                  </td>
                  <td className="px-4 py-2.5 font-medium text-slate-900">
                    {h.name}
                    {h.description && <div className="text-xs font-normal text-slate-500">{h.description}</div>}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">{HOST_TYPE_LABELS[h.host_type]}</td>
                  <td className="px-4 py-2.5 text-xs text-slate-700 tabular-nums">
                    {h.address}
                    {h.port ? `:${h.port}` : ""}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">{h.username || "—"}</td>
                  <td className="px-4 py-2.5 text-right space-x-2">
                    {canOperate && (
                      <button
                        onClick={() => handleTest(h)}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <Wifi className="h-3 w-3" />
                        Probar
                      </button>
                    )}
                    {isAdmin && (h.host_type === "windows" || h.host_type === "linux" || h.host_type === "docker_local") && (
                      <button
                        onClick={() => handleDiscover(h)}
                        className="inline-flex items-center gap-1 rounded border border-sky-300 bg-sky-50 px-2.5 py-1 text-xs font-medium text-sky-800 hover:bg-sky-100"
                      >
                        <Search className="h-3 w-3" />
                        Descubrir
                      </button>
                    )}
                    {isAdmin && h.host_type === "linux" && (
                      <button
                        onClick={() => handleDiscover(h, "docker")}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        Docker
                      </button>
                    )}
                    {isAdmin && (
                      <button
                        onClick={() => startEdit(h)}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        title="Editar"
                      >
                        <Pencil className="h-3 w-3" />
                        Editar
                      </button>
                    )}
                    {isAdmin && (
                      <button
                        onClick={() => handleDelete(h)}
                        className="inline-flex items-center rounded border border-red-200 p-1 text-red-600 hover:bg-red-50"
                        title="Eliminar"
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

      {discoverHost && (
        <div className="rounded-md border border-slate-300 bg-white p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Recursos descubiertos en {discoverHost.name}
              </h2>
              <p className="text-xs text-slate-500">Hacé clic en Agregar para empezar a monitorear un recurso.</p>
            </div>
            <div className="flex items-center gap-2">
              <input
                value={discoverFilter}
                onChange={(e) => setDiscoverFilter(e.target.value)}
                placeholder="Filtrar (ej. DNS, nginx, postgres)..."
                className="rounded border border-slate-300 px-3 py-1.5 text-sm"
              />
              <button
                onClick={() => setDiscoverHost(null)}
                className="rounded border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
              >
                Cerrar
              </button>
            </div>
          </div>

          {discoverLoading ? (
            <div className="text-sm text-slate-500">Consultando servicios en {discoverHost.name}...</div>
          ) : (
            <div className="max-h-80 overflow-y-auto divide-y divide-slate-200 border border-slate-200 rounded">
              {filteredDiscovered.map((item) => (
                <div key={item.name} className="flex items-center justify-between px-3 py-2 text-sm">
                  <div>
                    <div className="font-medium text-slate-900">{item.display_name}</div>
                    <div className="text-xs text-slate-500">Estado actual: {item.state}</div>
                  </div>
                  <button
                    onClick={() => handleQuickAddCheck(item)}
                    className="rounded bg-cobalt-600 px-3 py-1 text-xs font-medium text-white hover:bg-cobalt-700"
                  >
                    Agregar chequeo
                  </button>
                </div>
              ))}
              {filteredDiscovered.length === 0 && (
                <div className="p-4 text-center text-sm text-slate-500">Sin coincidencias.</div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
