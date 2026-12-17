"use client";

import { createContext, useContext } from "react";
import type { User } from "@/lib/types";

interface AuthCtx {
  user: User;
  isAdmin: boolean;
  canOperate: boolean;
}

export const AuthContext = createContext<AuthCtx | null>(null);

export function useAuth(): AuthCtx {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth debe usarse dentro de AuthContext");
  }
  return ctx;
}
