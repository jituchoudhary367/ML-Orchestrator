import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/contexts/AuthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { RealtimeProvider } from "@/components/RealtimeProvider";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });

export const metadata: Metadata = {
  title: "ML Orchestrator AI — Autonomous ML Pipeline",
  description:
    "Upload a dataset, describe your objective, and watch the full ML lifecycle run autonomously: analysis → cleaning → training → deployment → monitoring.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} h-full`} data-theme="dark" suppressHydrationWarning>
      <body className="min-h-full antialiased font-sans" style={{ background: "var(--bg-primary)" }} suppressHydrationWarning>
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

