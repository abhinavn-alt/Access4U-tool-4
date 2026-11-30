import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, errMsg } from "@/lib/api";
import { setSession } from "@/lib/auth";

const MIN_SIGN_IN_MS = 1000;

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export default function AuthCallbackPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    const run = async () => {
      const token = (params.get("token") || "").trim();
      if (!token) {
        setError("Missing launch token. Open Ramp Assembler from the employee portal.");
        return;
      }
      try {
        // Keep the signing screen visible briefly so the handoff doesn't flash.
        const [data] = await Promise.all([
          api.authLaunch(token),
          wait(MIN_SIGN_IN_MS),
        ]);
        if (cancelled) return;
        setSession({
          accessToken: data.access_token,
          user: {
            email: data.email,
            role: data.role,
            appId: data.app_id,
          },
        });
        navigate("/", { replace: true });
      } catch (e) {
        if (!cancelled) setError(errMsg(e));
      }
    };

    run();
    return () => {
      cancelled = true;
    };
  }, [params, navigate]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-zinc-950 text-zinc-100 p-6">
      <div className="max-w-md w-full rounded-xl border border-zinc-800 bg-zinc-900/80 p-6 text-center">
        {error ? (
          <>
            <h1 className="text-lg font-semibold mb-2">Could not sign in</h1>
            <p className="text-sm text-zinc-400 mb-4">{error}</p>
            <p className="text-xs text-zinc-500">
              Use Utilities → Ramp Assembler in the Access4U employee portal.
            </p>
          </>
        ) : (
          <>
            <h1 className="text-lg font-semibold mb-2">Signing you in…</h1>
            <p className="text-sm text-zinc-400">Verifying portal launch token.</p>
          </>
        )}
      </div>
    </div>
  );
}
