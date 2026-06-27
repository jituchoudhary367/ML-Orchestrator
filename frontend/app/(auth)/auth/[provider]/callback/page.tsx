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
        const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/v1/auth/oauth/${provider}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code }),
        });

        if (!response.ok) {
          const errData = await response.json().catch(() => ({}));
          throw new Error(errData.detail || "Failed to authenticate.");
        }

        const data = await response.json();
        login(data.access_token, data.user);
        router.push("/");
      } catch (err: any) {
        setError(err.message || "An error occurred during authentication.");
      }
    };

    exchangeCode();
  }, [provider, searchParams, login, router]);

  if (error) {
    return (
      <div className="flex flex-col items-center gap-4 text-center">
        <div className="text-red-500 font-medium">{error}</div>
        <button onClick={() => router.push("/login")} className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-md text-sm transition-colors">
          Back to Login
        </button>
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center gap-4">
      <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
      <p className="text-[var(--text-secondary)] text-sm capitalize">Authenticating with {provider}...</p>
    </div>
  );
}
