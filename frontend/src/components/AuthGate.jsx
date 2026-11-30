import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { clearSession, getSessionToken } from "@/lib/auth";

export default function AuthGate({ children }) {
  const [state, setState] = useState({ loading: true, allowed: false, message: "" });

  useEffect(() => {
    let cancelled = false;

    const check = async () => {
      try {
        const status = await api.authStatus();
        if (cancelled) return;
        if (!status?.auth_required) {
          setState({ loading: false, allowed: true, message: "" });
          return;
        }
        const token = getSessionToken();
        if (!token) {
          setState({
            loading: false,
            allowed: false,
            message: "Open Ramp Assembler from the Access4U employee portal (Utilities → Ramp Assembler).",
          });
          return;
        }
        await api.authMe();
        if (cancelled) return;
        setState({ loading: false, allowed: true, message: "" });
      } catch (e) {
        clearSession();
        if (cancelled) return;
        setState({
          loading: false,
          allowed: false,
          message:
            e?.response?.data?.detail ||
            "Session expired or invalid. Open Ramp Assembler from the employee portal again.",
        });
      }
    };

    check();
    return () => {
      cancelled = true;
    };
  }, []);

  if (state.loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-zinc-950 text-zinc-300">
        Checking access…
      </div>
    );
  }

  if (!state.allowed) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-zinc-950 text-zinc-100 p-6">
        <div className="max-w-md w-full rounded-xl border border-zinc-800 bg-zinc-900/80 p-6 text-center">
          <h1 className="text-lg font-semibold mb-2">Access restricted</h1>
          <p className="text-sm text-zinc-400">{state.message}</p>
        </div>
      </div>
    );
  }

  return children;
}
