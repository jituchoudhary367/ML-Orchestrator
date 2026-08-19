"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Mail, Lock, User, Loader2, Eye, EyeOff, ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import { motion, AnimatePresence } from "framer-motion";

export default function LoginPage() {
  const { login, user } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [mode, setMode] = useState<"login" | "register" | "forgot">("login");
  const [name, setName] = useState("");
  const [rememberMe, setRememberMe] = useState(false);
  const [successMsg, setSuccessMsg] = useState("");

  // Visual state for the pipeline demo on the left
  const [activeStep, setActiveStep] = useState(2); // In reference it's on "Feature"
  const steps = [
    { name: "ANALYZE", desc: "Data profiling" },
    { name: "CLEAN", desc: "Missing values" },
    { name: "FEATURE", desc: "Engineering" },
    { name: "TRAIN", desc: "Model training" },
    { name: "EVALUATE", desc: "Validation" },
    { name: "DEPLOY", desc: "Deployment" }
  ];

  useEffect(() => {
    // If user is already logged in, push to dashboard immediately
    if (user) {
      router.push("/dashboard");
    }
  }, [user, router]);

  useEffect(() => {
    const timer = setInterval(() => {
      setActiveStep((prev) => (prev + 1) % steps.length);
    }, 3000);
    return () => clearInterval(timer);
  }, [steps.length]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccessMsg("");
    setLoading(true);
    try {
      if (mode === "forgot") {
        const res = await api.forgotPassword(email);
        setSuccessMsg(res.message);
      } else {
        const res = mode === "login"
          ? await api.login(email, password)
          : await api.register(email, name, password);
        login(res.access_token, res.user as unknown as Parameters<typeof login>[1], rememberMe);
        router.push("/dashboard");
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  const inputStyle = {
    background: "#0b0c0d",
    border: "1px solid #222",
    color: "#fff",
    borderRadius: "6px",
  };

  return (
    <main className="grid grid-cols-1 lg:grid-cols-2 h-[100dvh] w-full overflow-hidden bg-[#0b0c0d] text-white selection:bg-orange-500/30">
      
      {/* LEFT COLUMN: VISUAL HERO */}
      <section className="hidden lg:flex flex-col h-full border-r border-[#222] bg-[#0b0c0d] p-10 xl:p-14 overflow-y-auto">
        
        {/* TOP SECTION: Logo & Badge */}
        <div className="flex-none">
          <div className="flex items-center gap-3 mb-10">
            <img src="/logo.png" alt="ML Orchestrator" className="w-7 h-7 object-contain" />
            <span className="text-sm font-semibold tracking-wider uppercase text-white">
              ML Orchestrator
            </span>
          </div>
        </div>

        {/* MIDDLE SECTION: Large Isometric Image */}
        <div className="relative flex-1 w-full min-h-[300px] flex items-start justify-center mt-0 mb-8">
          <img 
            src="/images/auth.png" 
            alt="Autonomous ML Environment" 
            className="w-[125%] max-w-none h-[125%] object-contain object-top -ml-[12.5%] relative z-0"
          />
        </div>

        {/* BOTTOM SECTION: Live Execution Context */}
        <div className="flex-none w-full">
          <div className="border border-[#222] rounded-xl p-4 bg-[#0b0c0d]/80 backdrop-blur-sm">
            <h3 className="text-[0.65rem] font-mono tracking-widest uppercase text-[#f97316] mb-4">Live Execution Context</h3>
            
            <div className="relative flex justify-between items-start">
              <div className="absolute top-1.5 left-2 right-2 h-[1px] bg-[#222] -z-10" />
              <div 
                className="absolute top-1.5 left-2 h-[1px] bg-[#f97316] -z-10 transition-all duration-700 ease-out" 
                style={{ width: `calc(${(activeStep / (steps.length - 1)) * 100}% - 16px)` }} 
              />
              
              {steps.map((step, idx) => {
                const isActive = activeStep === idx;
                const isPast = activeStep > idx;
                
                return (
                  <div key={step.name} className="flex flex-col items-center gap-2">
                    <div className="relative flex items-center justify-center">
                      <div className={`w-3 h-3 rounded-full transition-colors duration-300 ${isActive ? 'bg-[#f97316] shadow-[0_0_12px_rgba(249,115,22,0.8)]' : isPast ? 'bg-[#22c55e]' : 'bg-[#222]'}`} />
                    </div>
                    <div className="flex flex-col items-center text-center">
                      <span className={`text-[0.65rem] font-bold uppercase tracking-wider transition-colors ${isActive ? 'text-white' : isPast ? 'text-gray-300' : 'text-gray-600'}`}>
                        {step.name}
                      </span>
                      <span className="text-[0.55rem] text-gray-500 mt-1 whitespace-nowrap hidden xl:block">
                        {step.desc}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      {/* RIGHT COLUMN: AUTHENTICATION FORM */}
      <section className="flex flex-col justify-center items-center h-full overflow-y-auto bg-[#0b0c0d] p-6 sm:p-12">
        <motion.div 
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.6 }}
          className="w-full max-w-[420px]"
        >
          {/* Header */}
          <div className="mb-8">
            <span className="text-[0.65rem] font-mono text-[#f97316] uppercase tracking-widest block mb-2">
              {mode === "forgot" ? "Reset Password" : "Welcome back"}
            </span>
            <h2 className="text-3xl font-medium mb-2 text-white">
              {mode === "forgot" ? "Forgot your password?" : "Sign in to Workspace"}
            </h2>
            <p className="text-sm font-light text-gray-400">
              {mode === "forgot" ? "Enter your email and we'll send a reset link." : "Enter your credentials to access the platform."}
            </p>
          </div>

          {/* Tabs */}
          {mode !== "forgot" && (
            <div className="flex rounded border border-[#222] p-1 bg-[#111] relative mb-8">
              <div 
                className="absolute top-1 bottom-1 w-[calc(50%-4px)] bg-[#1a1a1a] rounded shadow-sm border border-[#333] transition-transform duration-300 ease-in-out"
                style={{ transform: mode === "login" ? "translateX(0)" : "translateX(100%)" }}
              />
              {(["login", "register"] as const).map(m => (
                <button
                  key={m}
                  type="button"
                  onClick={() => { setMode(m); setError(""); setSuccessMsg(""); }}
                  className="flex-1 py-2.5 text-xs font-semibold capitalize z-10 transition-colors flex items-center justify-center gap-2"
                  style={{ color: mode === m ? "#f97316" : "#666" }}
                >
                  <User className="w-3.5 h-3.5" />
                  {m === "login" ? "Sign In" : "Register"}
                </button>
              ))}
            </div>
          )}

          {/* Form */}
          <form onSubmit={handleSubmit} className="space-y-4">
            <AnimatePresence mode="popLayout">
              {mode === "register" && (
                <motion.div 
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  exit={{ opacity: 0, height: 0 }}
                  transition={{ duration: 0.2 }}
                  className="relative overflow-hidden"
                >
                  <User className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
                  <input
                    type="text" placeholder="Full Name" value={name}
                    onChange={e => setName(e.target.value)} required
                    className="w-full pl-10 pr-4 py-3.5 text-sm outline-none transition-all focus:border-[#f97316] focus:shadow-[0_0_15px_rgba(249,115,22,0.1)] placeholder:text-gray-600"
                    style={inputStyle}
                  />
                </motion.div>
              )}
            </AnimatePresence>

            <div className="relative">
              <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
              <input
                type="email" placeholder="Email Address" value={email}
                onChange={e => setEmail(e.target.value)} required
                className="w-full pl-10 pr-4 py-3.5 text-sm outline-none transition-all focus:border-[#f97316] focus:shadow-[0_0_15px_rgba(249,115,22,0.1)] placeholder:text-gray-600"
                style={inputStyle}
              />
            </div>

            {mode !== "forgot" && (
              <div className="relative">
                <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
                <input
                  type={showPassword ? "text" : "password"} placeholder="Password" value={password}
                  onChange={e => setPassword(e.target.value)} required
                  className="w-full pl-10 pr-10 py-3.5 text-sm outline-none transition-all focus:border-[#f97316] focus:shadow-[0_0_15px_rgba(249,115,22,0.1)] placeholder:text-gray-600"
                  style={inputStyle}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(v => !v)}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 transition-colors hover:text-white text-gray-500"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            )}

            {mode === "login" && (
              <div className="flex justify-between items-center text-xs text-gray-400 px-1 pt-1 pb-2">
                <label className="flex items-center gap-2 cursor-pointer hover:text-gray-300 transition-colors">
                  <input type="checkbox" checked={rememberMe} onChange={e => setRememberMe(e.target.checked)} className="rounded bg-[#111] border-[#333] accent-[#f97316]" />
                  Remember me
                </label>
                <button type="button" onClick={() => { setMode("forgot"); setError(""); setSuccessMsg(""); }} className="text-[#f97316] hover:text-[#ea580c] transition-colors">
                  Forgot password?
                </button>
              </div>
            )}

            {mode === "forgot" && (
              <div className="flex justify-end text-xs pb-2">
                <button type="button" onClick={() => { setMode("login"); setError(""); setSuccessMsg(""); }} className="text-gray-400 hover:text-white transition-colors">
                  Back to login
                </button>
              </div>
            )}

            <AnimatePresence>
              {error && (
                <motion.div
                  initial={{ opacity: 0, y: -10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  className="text-xs py-3 px-4 rounded border flex items-center gap-2 bg-red-500/10 border-red-500/20 text-red-400"
                >
                  {error}
                </motion.div>
              )}
              {successMsg && (
                <motion.div
                  initial={{ opacity: 0, y: -10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  className="text-xs py-3 px-4 rounded border flex items-center gap-2 bg-green-500/10 border-green-500/20 text-green-400"
                >
                  {successMsg}
                </motion.div>
              )}
            </AnimatePresence>

            <button
              type="submit" disabled={loading}
              className="group w-full py-3.5 mt-2 rounded-md text-sm font-semibold flex items-center justify-center gap-2 transition-all duration-200 hover:scale-[1.02] disabled:opacity-50 bg-[#f97316] text-[#0b0c0d] hover:bg-[#ea580c]"
            >
              {loading && <Loader2 className="w-4 h-4 animate-spin" />}
              {mode === "login" ? "Continue to Workspace" : mode === "register" ? "Create Workspace" : "Send Reset Link"} 
              <ArrowRight className="w-4 h-4 ml-1 group-hover:translate-x-1 transition-transform" />
            </button>
          </form>

          {/* OAUTH BLOCK */}
          <div className="relative mt-10 mb-8">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-[#222]" />
            </div>
            <div className="relative text-center">
              <span className="px-4 text-[0.6rem] uppercase tracking-widest font-mono bg-[#0b0c0d] text-gray-500">
                Or Continue With
              </span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <a
              href={`https://accounts.google.com/o/oauth2/v2/auth?client_id=${process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID}&redirect_uri=${encodeURIComponent((process.env.NEXT_PUBLIC_FRONTEND_URL ?? "") + "/auth/google/callback")}&response_type=code&scope=openid email profile`}
              className="flex items-center justify-center gap-2 py-3.5 rounded-md text-xs font-medium transition-colors duration-150 bg-[#0b0c0d] border border-[#222] hover:border-[#444] text-gray-300 hover:text-white hover:bg-[#111] group"
            >
              <svg className="w-4 h-4 opacity-70 group-hover:opacity-100 transition-opacity" viewBox="0 0 24 24">
                <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
                <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
              </svg>
              Google
            </a>
            <a
              href={`https://github.com/login/oauth/authorize?client_id=${process.env.NEXT_PUBLIC_GITHUB_CLIENT_ID}&scope=user:email`}
              className="flex items-center justify-center gap-2 py-3.5 rounded-md text-xs font-medium transition-colors duration-150 bg-[#0b0c0d] border border-[#222] hover:border-[#444] text-gray-300 hover:text-white hover:bg-[#111] group"
            >
              <svg className="w-4 h-4 opacity-70 group-hover:opacity-100 transition-opacity" viewBox="0 0 24 24" fill="currentColor" stroke="none">
                <path d="M12 2C6.477 2 2 6.477 2 12c0 4.418 2.865 8.166 6.839 9.489.5.092.682-.217.682-.482 0-.237-.008-.866-.013-1.7-2.782.603-3.369-1.34-3.369-1.34-.454-1.156-1.11-1.464-1.11-1.464-.908-.62.069-.608.069-.608 1.003.07 1.531 1.03 1.531 1.03.892 1.529 2.341 1.087 2.91.831.092-.646.35-1.086.636-1.336-2.22-.253-4.555-1.11-4.555-4.943 0-1.091.39-1.984 1.029-2.683-.103-.253-.446-1.27.098-2.647 0 0 .84-.269 2.75 1.025A9.578 9.578 0 0112 6.836c.85.004 1.705.114 2.504.336 1.909-1.294 2.747-1.025 2.747-1.025.546 1.379.203 2.394.1 2.647.64.699 1.028 1.592 1.028 2.683 0 3.842-2.339 4.687-4.566 4.935.359.309.678.919.678 1.852 0 1.336-.012 2.415-.012 2.743 0 .267.18.578.688.48C19.138 20.161 22 16.416 22 12c0-5.523-4.477-10-10-10z"/>
              </svg>
              GitHub
            </a>
          </div>

          <div className="mt-8 pt-8 border-t border-[#222] flex gap-4">
            <div className="flex-shrink-0 w-8 h-8 rounded border border-[#333] flex items-center justify-center bg-[#111]">
              <Lock className="w-4 h-4 text-[#f97316]" />
            </div>
            <p className="text-[0.65rem] font-light text-gray-500 leading-relaxed pt-1">
              <span className="text-gray-300 font-medium block mb-0.5">Secure, private, and enterprise ready.</span>
              Your data is protected with industry-standard encryption.
            </p>
          </div>

        </motion.div>
      </section>
    </main>
  );
}
