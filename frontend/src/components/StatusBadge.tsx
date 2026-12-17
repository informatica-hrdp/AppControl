import React from "react";

const STATUS_MAP: Record<string, { label: string; dot: string; badge: string }> = {
  up: {
    label: "Operativo",
    dot: "bg-emerald-500",
    badge: "bg-emerald-50 text-emerald-800 border-emerald-200",
  },
  degraded: {
    label: "Advertencia",
    dot: "bg-amber-500",
    badge: "bg-amber-50 text-amber-800 border-amber-200",
  },
  down: {
    label: "Caído",
    dot: "bg-red-600",
    badge: "bg-red-50 text-red-800 border-red-200",
  },
  paused: {
    label: "Pausado",
    dot: "bg-slate-400",
    badge: "bg-slate-100 text-slate-600 border-slate-200",
  },
  unknown: {
    label: "Sin medir",
    dot: "bg-slate-400",
    badge: "bg-slate-100 text-slate-700 border-slate-200",
  },
  open: {
    label: "Abierto",
    dot: "bg-red-600",
    badge: "bg-red-50 text-red-800 border-red-200",
  },
  resolved: {
    label: "Resuelto",
    dot: "bg-emerald-500",
    badge: "bg-emerald-50 text-emerald-800 border-emerald-200",
  },
};

export function StatusBadge({ status }: { status: string }) {
  const cfg = STATUS_MAP[status] ?? STATUS_MAP.unknown;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-xs font-medium ${cfg.badge}`}
    >
      <span className={`h-2 w-2 rounded-full ${cfg.dot}`} />
      {cfg.label}
    </span>
  );
}
