import type { Metadata } from "next";
import { Albert_Sans } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/contexts/AuthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { RealtimeProvider } from "@/components/RealtimeProvider";

const albertSans = Albert_Sans({
  subsets: ["latin"],
  weight: ["300", "400", "500", "600"],
  variable: "--font-albert",
});

export const metadata: Metadata = {
  title: "ML Orchestrator AI — Autonomous ML Pipeline",
  description:
    "Upload a dataset, describe your objective, and watch the full ML lifecycle run autonomously: analysis → cleaning → training → deployment → monitoring.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${albertSans.variable} h-full`} suppressHydrationWarning>
      <body
        className="min-h-full antialiased"
        style={{ background: "var(--bg-base)", fontFamily: "var(--font-albert), 'Albert Sans', system-ui, sans-serif" }}
        suppressHydrationWarning
      >
        <ThemeProvider>
          <AuthProvider>
            <RealtimeProvider>
              {children}
            </RealtimeProvider>
          </AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
