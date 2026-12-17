"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  CheckSquare,
  KeyRound,
  LogOut,
  Server,
  Settings,
  ShieldCheck,
  X,
} from "lucide-react";
import { AuthContext } from "@/components/AuthContext";
import { api, clearToken, getToken } from "@/lib/api";
import type { User } from "@/lib/types";

const NAV_ITEMS = [
  { href: "/", label: "Estado general", icon: Activity, adminOnly: false },
  { href: "/hosts", label: "Servidores y Nodos", icon: Server, adminOnly: false },
  { href: "/checks", label: "Chequeos", icon: CheckSquare, adminOnly: false },
  { href: "/incidents", label: "Incidentes y Alertas", icon: AlertTriangle, adminOnly: false },
  { href: "/settings", label: "Configuración y Roles", icon: Settings, adminOnly: true },
];

const ROLE_LABELS: Record<string, string> = {
  admin: "Administrador",
  operator: "Operador",
  viewer: "Lectura",
};

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [showPwModal, setShowPwModal] = useState(false);
  const [currentPw, setCurrentPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [pwMsg, setPwMsg] = useState<string | null>(null);
  const [pwErr, setPwErr] = useState<string | null>(null);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    api
      .me()
      .then(setUser)
      .catch(() => {
        clearToken();
        router.replace("/login");
      });
  }, [router]);

  function handleLogout() {
    clearToken();
    router.replace("/login");
  }

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setPwMsg(null);
    setPwErr(null);
    try {
      await api.changePassword(currentPw, newPw);
      setCurrentPw("");
      setNewPw("");
      setPwMsg("Contraseña actualizada correctamente.");
    } catch (err) {
      setPwErr(err instanceof Error ? err.message : "No se pudo cambiar la contraseña");
    }
  }

  if (!user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slatex-100 text-sm text-slate-600">
        Cargando consola de control...
      </div>
    );
  }

  const isAdmin = user.role === "admin";
  const canOperate = user.role === "admin" || user.role === "operator";

  return (
    <AuthContext.Provider value={{ user, isAdmin, canOperate }}>
      <div className="flex min-h-screen flex-col md:flex-row">
        <aside className="flex w-full flex-col justify-between bg-slatex-900 text-slate-200 md:w-64 md:shrink-0">
          <div>
            <div className="flex items-center gap-2.5 border-b border-slate-800 px-5 py-4">
              <ShieldCheck className="h-6 w-6 text-sky-400" />
              <div>
                <div className="text-base font-semibold text-white">AppControl</div>
                <div className="text-xs text-slate-400">Monitor IT Interno</div>
              </div>
            </div>

            <nav className="space-y-1 p-3">
              {NAV_ITEMS.filter((item) => !item.adminOnly || isAdmin).map((item) => {
                const Icon = item.icon;
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      active
                        ? "bg-cobalt-600 text-white"
                        : "text-slate-300 hover:bg-slatex-800 hover:text-white"
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="border-t border-slate-800 p-4">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-sm font-medium text-white">{user.username}</div>
                <div className="text-xs text-slate-400">{ROLE_LABELS[user.role] || user.role}</div>
              </div>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => {
                    setPwMsg(null);
                    setPwErr(null);
                    setShowPwModal(true);
                  }}
                  title="Cambiar mi contraseña"
                  className="rounded p-1.5 text-slate-400 hover:bg-slatex-800 hover:text-white"
                >
                  <KeyRound className="h-4 w-4" />
                </button>
                <button
                  onClick={handleLogout}
                  title="Cerrar sesión"
                  className="rounded p-1.5 text-slate-400 hover:bg-slatex-800 hover:text-white"
                >
                  <LogOut className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        </aside>

        <main className="flex-1 overflow-x-hidden p-5 md:p-8">{children}</main>
      </div>

      {showPwModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <div className="w-full max-w-sm rounded-lg border border-slate-300 bg-white p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">Cambiar mi contraseña</h2>
              <button
                onClick={() => setShowPwModal(false)}
                className="rounded p-1 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {pwMsg && (
              <div className="mb-3 rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                {pwMsg}
              </div>
            )}
            {pwErr && (
              <div className="mb-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {pwErr}
              </div>
            )}
            <form onSubmit={handleChangePassword} className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Contraseña actual</label>
                <input
                  type="password"
                  required
                  value={currentPw}
                  onChange={(e) => setCurrentPw(e.target.value)}
                  className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Nueva contraseña (mín. 6)</label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                  className="w-full rounded border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowPwModal(false)}
                  className="rounded border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
                >
                  Cerrar
                </button>
                <button
                  type="submit"
                  className="rounded bg-cobalt-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-cobalt-700"
                >
                  Guardar
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AuthContext.Provider>
  );
}
