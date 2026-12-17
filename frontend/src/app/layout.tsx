import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AppControl — Monitor de Servicios IT",
  description: "Panel de monitoreo interno para servidores Windows, Linux, Docker y redes",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body className="min-h-screen bg-slatex-100 text-slate-900">{children}</body>
    </html>
  );
}
