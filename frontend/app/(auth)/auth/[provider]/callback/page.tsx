"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams, useParams } from "next/navigation";
import { useAuth } from "@/contexts/AuthContext";
import { Loader2 } from "lucide-react";

export default function AuthCallbackPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const params = useParams();
  const provider = params?.provider as string;
  const { login } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const called = useRef(false);

  useEffect(() => {
    if (called.current || !provider) return;
    called.current = true;

    const code = searchParams.get("code");
    if (!code) {
      setError("No authorization code provided.");
      return;
    }

    const exchangeCode = async () => {
      try {
        const baseUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
        const redirect_uri = window.location.origin + `/auth/${provider}/callback`;
        const response = await fetch(`${baseUrl}/api/v1/auth/oauth/${provider}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, redirect_uri }),
        });

        if (!response.ok) {
          const errData = await response.json().catch(() => ({}));
          throw new Error(errData.detail || "Failed to authenticate.");
        }

        const data = await response.json();
        login(data.access_token, data.user, true);
        router.push("/dashboard");
      } catch (err: any) {
        setError(err.message || "An error occurred during authentication.");
      }
    };

    exchangeCode();
  }, [provider, searchParams, login, router]);

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center h-screen bg-[#0b0c0d] gap-4 text-center p-6">
        <div className="text-red-500 font-medium">{error}</div>
        <button onClick={() => router.push("/login")} className="px-6 py-2.5 bg-[#f97316] hover:bg-[#ea580c] text-[#0b0c0d] font-semibold rounded-md text-sm transition-colors shadow-lg">
          Back to Login
        </button>
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center justify-center h-screen bg-[#0b0c0d] gap-4">
      <Loader2 className="w-8 h-8 animate-spin text-[#f97316]" />
      <p className="text-gray-400 text-sm font-mono tracking-widest uppercase">Authenticating with {provider}...</p>
    </div>
  );
}
