"use client";

import { useCallback, useEffect, useState } from "react";
import { KeyRound, Send, Trash2, UserPlus } from "lucide-react";
import { useAuth } from "@/components/AuthContext";
import { api } from "@/lib/api";
import type { NotificationSettings, Role, User } from "@/lib/types";

export default function SettingsPage() {
  const { isAdmin, user: currentUser } = useAuth();
  const [notif, setNotif] = useState<NotificationSettings | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  // Notification form state
  const [tgEnabled, setTgEnabled] = useState(false);
  const [tgToken, setTgToken] = useState("");
  const [tgChatId, setTgChatId] = useState("");
  const [emailEnabled, setEmailEnabled] = useState(false);
  const [gmailUser, setGmailUser] = useState("");
  const [gmailAppPw, setGmailAppPw] = useState("");
  const [emailTo, setEmailTo] = useState("");

  // New user form
  const [newUsername, setNewUsername] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState<Role>("operator");

  const load = useCallback(async () => {
    const [cfg, usrList] = await Promise.all([api.getNotificationConfig(), api.listUsers()]);
    setNotif(cfg);
    setTgEnabled(cfg.telegram_enabled);
    setTgChatId(cfg.telegram_chat_id || "");
    setEmailEnabled(cfg.email_enabled);
    setGmailUser(cfg.gmail_user || "");
    setEmailTo(cfg.email_to || "");
    setUsers(usrList);
  }, []);

  useEffect(() => {
    if (isAdmin) {
      load();
    }
  }, [isAdmin, load]);

  if (!isAdmin) {
    return (
      <div className="rounded border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
        Solo los usuarios con rol Administrador pueden acceder a esta sección.
      </div>
    );
  }

  async function handleSaveNotifications(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    try {
      await api.updateNotificationConfig({
        telegram_enabled: tgEnabled,
        telegram_bot_token: tgToken || null,
        telegram_chat_id: tgChatId || null,
        email_enabled: emailEnabled,
        gmail_user: gmailUser || null,
        gmail_app_password: gmailAppPw || null,
        email_to: emailTo || null,
      });
      setTgToken("");
      setGmailAppPw("");
      setMsg("Configuración de notificaciones guardada.");
      await load();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Error guardando configuración");
    }
  }

  async function handleTestAlert() {
    setMsg(null);
    setErr(null);
    const logs = await api.testNotifications();
    if (logs.length === 0) {
      setErr("Activá al menos Telegram o Email antes de probar.");
      return;
    }
    const summary = logs.map((l) => `${l.channel}: ${l.success ? "OK" : l.detail}`).join(" | ");
    setMsg(`Resultado de prueba: ${summary}`);
  }

  async function handleCreateUser(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    try {
      await api.createUser({
        username: newUsername.trim(),
        email: newEmail.trim(),
        password: newPassword,
        role: newRole,
      });
      setNewUsername("");
      setNewEmail("");
      setNewPassword("");
      setMsg("Usuario creado.");
      await load();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Error creando usuario");
    }
  }

  async function handleRoleChange(u: User, role: Role) {
    setErr(null);
    try {
      await api.updateUser(u.id, { role });
      await load();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "No se pudo cambiar el rol");
    }
  }

  async function handleResetUserPassword(u: User) {
    const nextPw = prompt(`Nueva contraseña para "${u.username}" (mínimo 6 caracteres):`);
    if (!nextPw) return;
    if (nextPw.length < 6) {
      setErr("La contraseña debe tener al menos 6 caracteres.");
      return;
    }
    setErr(null);
    setMsg(null);
    try {
      await api.updateUser(u.id, { password: nextPw });
      setMsg(`Contraseña actualizada para ${u.username}.`);
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "No se pudo actualizar la contraseña");
    }
  }

  async function handleDeleteUser(u: User) {
    if (!confirm(`¿Eliminar usuario "${u.username}"?`)) return;
    setErr(null);
    try {
      await api.deleteUser(u.id);
      await load();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "No se pudo eliminar el usuario");
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Configuración, alertas y roles</h1>
        <p className="text-sm text-slate-500">
          Canales de aviso (Telegram + Gmail SMTP) y control de acceso por rol.
        </p>
      </div>

      {msg && <div className="rounded border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-900">{msg}</div>}
      {err && <div className="rounded border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">{err}</div>}

      <form onSubmit={handleSaveNotifications} className="rounded-md border border-slate-300 bg-white p-5 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-slate-900">Canales de notificación</h2>
          <button
            type="button"
            onClick={handleTestAlert}
            className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Send className="h-3.5 w-3.5" />
            Enviar alerta de prueba
          </button>
        </div>

        <div className="grid gap-6 md:grid-cols-2">
          <div className="space-y-3 rounded border border-slate-200 p-4">
            <label className="inline-flex items-center gap-2 text-sm font-semibold text-slate-900">
              <input type="checkbox" checked={tgEnabled} onChange={(e) => setTgEnabled(e.target.checked)} />
              Telegram Bot
            </label>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Bot Token (@BotFather) {notif?.has_telegram_token ? "· (token guardado)" : ""}
              </label>
              <input
                type="password"
                value={tgToken}
                onChange={(e) => setTgToken(e.target.value)}
                placeholder={notif?.has_telegram_token ? "Dejar vacío para mantener el actual" : "123456:ABC..."}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Chat ID / Grupo ID</label>
              <input
                value={tgChatId}
                onChange={(e) => setTgChatId(e.target.value)}
                placeholder="ej. -100123456789"
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="space-y-3 rounded border border-slate-200 p-4">
            <label className="inline-flex items-center gap-2 text-sm font-semibold text-slate-900">
              <input type="checkbox" checked={emailEnabled} onChange={(e) => setEmailEnabled(e.target.checked)} />
              Email vía Gmail (SMTP STARTTLS 587)
            </label>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Cuenta Gmail remitente</label>
              <input
                type="email"
                value={gmailUser}
                onChange={(e) => setGmailUser(e.target.value)}
                placeholder="alertas.it@gmail.com"
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Contraseña de aplicación de Google {notif?.has_gmail_app_password ? "· (guardada)" : ""}
              </label>
              <input
                type="password"
                value={gmailAppPw}
                onChange={(e) => setGmailAppPw(e.target.value)}
                placeholder={notif?.has_gmail_app_password ? "Dejar vacío para mantener la actual" : "xxxx xxxx xxxx xxxx"}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Destinatarios (separados por coma)</label>
              <input
                value={emailTo}
                onChange={(e) => setEmailTo(e.target.value)}
                placeholder="sistemas@empresa.com, guardia@empresa.com"
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            className="rounded bg-cobalt-600 px-4 py-2 text-sm font-medium text-white hover:bg-cobalt-700"
          >
            Guardar canales
          </button>
        </div>
      </form>

      <section className="rounded-md border border-slate-300 bg-white p-5 space-y-5">
        <h2 className="text-base font-semibold text-slate-900">Usuarios y roles</h2>
        <p className="text-xs text-slate-500">
          <strong>Admin:</strong> configura nodos, credenciales, usuarios y alertas.{" "}
          <strong>Operador:</strong> ejecuta chequeos manuales, pausa y acusa incidentes.{" "}
          <strong>Lectura:</strong> solo visualiza el semáforo e historial.
        </p>

        <form onSubmit={handleCreateUser} className="grid gap-3 rounded border border-slate-200 bg-slate-50 p-4 md:grid-cols-5">
          <input
            required
            value={newUsername}
            onChange={(e) => setNewUsername(e.target.value)}
            placeholder="Usuario"
            className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm"
          />
          <input
            required
            type="email"
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            placeholder="Email"
            className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm"
          />
          <input
            required
            type="password"
            minLength={6}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="Contraseña (min 6)"
            className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm"
          />
          <select
            value={newRole}
            onChange={(e) => setNewRole(e.target.value as Role)}
            className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="admin">Administrador</option>
            <option value="operator">Operador</option>
            <option value="viewer">Lectura</option>
          </select>
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1.5 rounded bg-cobalt-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-cobalt-700"
          >
            <UserPlus className="h-4 w-4" />
            Crear usuario
          </button>
        </form>

        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600">
            <tr>
              <th className="px-4 py-2.5">Usuario</th>
              <th className="px-4 py-2.5">Email</th>
              <th className="px-4 py-2.5">Rol</th>
              <th className="px-4 py-2.5 text-right">Acciones</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {users.map((u) => (
              <tr key={u.id}>
                <td className="px-4 py-2.5 font-medium text-slate-900">{u.username}</td>
                <td className="px-4 py-2.5 text-slate-600">{u.email}</td>
                <td className="px-4 py-2.5">
                  <select
                    value={u.role}
                    disabled={u.id === currentUser.id}
                    onChange={(e) => handleRoleChange(u, e.target.value as Role)}
                    className="rounded border border-slate-300 px-2 py-1 text-xs disabled:opacity-60"
                  >
                    <option value="admin">Administrador</option>
                    <option value="operator">Operador</option>
                    <option value="viewer">Lectura</option>
                  </select>
                </td>
                <td className="px-4 py-2.5 text-right space-x-1.5">
                  <button
                    onClick={() => handleResetUserPassword(u)}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700 hover:bg-slate-100"
                    title="Cambiar contraseña"
                  >
                    <KeyRound className="h-3 w-3" />
                    Clave
                  </button>
                  {u.id !== currentUser.id && (
                    <button
                      onClick={() => handleDeleteUser(u)}
                      className="inline-flex items-center rounded border border-red-200 p-1 text-red-600 hover:bg-red-50"
                      title="Eliminar usuario"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
