"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams, useParams } from "next/navigation";
import { useAuth } from "@/contexts/AuthContext";
import { Loader2 } from "lucide-react";

function AuthCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const params = useParams();
  const provider = params?.provider as string;
  const { login } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [slowWarning, setSlowWarning] = useState(false);
  const called = useRef(false);

  useEffect(() => {
    if (called.current || !provider) return;

    const oauthError = searchParams.get("error");
    if (oauthError) {
      called.current = true;
      setError(`Authentication cancelled or denied by ${provider}: ${oauthError}`);
      return;
    }

    const code = searchParams.get("code");
    if (!code) {
      called.current = true;
      setError("No authorization code provided.");
      return;
    }

    called.current = true;
    const controller = new AbortController();
    const slowTimer = setTimeout(() => setSlowWarning(true), 4000);
    const timeoutId = setTimeout(() => controller.abort(), 15000);

    const exchangeCode = async () => {
      try {
        const baseUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
        const redirect_uri = window.location.origin + `/auth/${provider}/callback`;
        const response = await fetch(`${baseUrl}/api/v1/auth/oauth/${provider}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, redirect_uri }),
          signal: controller.signal,
        });

        if (!response.ok) {
          const errData = await response.json().catch(() => ({}));
          throw new Error(errData.detail || `Authentication failed (HTTP ${response.status}).`);
        }

        const data = await response.json();
        login(data.access_token, data.user, true);
        router.replace("/dashboard");
      } catch (err: unknown) {
        if (err instanceof Error && err.name === "AbortError") {
          setError(
            "Authentication timed out after 15s (backend unreachable or cold-starting). Try again or sign in with email."
          );
        } else {
          setError(err instanceof Error ? err.message : "An error occurred during authentication.");
        }
      } finally {
        clearTimeout(slowTimer);
        clearTimeout(timeoutId);
      }
    };

    exchangeCode();
  }, [provider, searchParams, login, router]);

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center h-screen bg-[#0b0c0d] gap-4 text-center p-6">
        <div className="text-red-500 font-medium max-w-md">{error}</div>
        <button
          onClick={() => router.replace("/login")}
          className="px-6 py-2.5 bg-[#f97316] hover:bg-[#ea580c] text-[#0b0c0d] font-semibold rounded-md text-sm transition-colors shadow-lg"
        >
          Back to Login
        </button>
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center justify-center h-screen bg-[#0b0c0d] gap-4 px-6 text-center">
      <Loader2 className="w-8 h-8 animate-spin text-[#f97316]" />
      <p className="text-gray-400 text-sm font-mono tracking-widest uppercase">
        Authenticating with {provider}...
      </p>
      {slowWarning && (
        <div className="flex flex-col items-center gap-3 mt-2">
          <p className="text-xs text-gray-500 max-w-sm">
            Waiting for backend response... If the server is offline or cold-starting, you can return to login and use email/password.
          </p>
          <button
            onClick={() => router.replace("/login")}
            className="px-4 py-1.5 border border-[#333] hover:border-[#f97316] text-gray-300 rounded text-xs transition-colors"
          >
            Back to Login
          </button>
        </div>
      )}
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense
      fallback={
        <div className="flex flex-col items-center justify-center h-screen bg-[#0b0c0d] gap-4">
          <Loader2 className="w-8 h-8 animate-spin text-[#f97316]" />
          <p className="text-gray-400 text-sm font-mono tracking-widest uppercase">Loading...</p>
        </div>
      }
    >
      <AuthCallbackContent />
    </Suspense>
  );
}
