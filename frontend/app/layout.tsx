import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
});

export const metadata: Metadata = {
  title: "ML Orchestrator AI — Autonomous ML Pipeline",
  description:
    "Upload a dataset, describe your objective, and watch the full ML lifecycle run autonomously: analysis → cleaning → training → deployment → monitoring.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} h-full`}>
      <body className="min-h-full bg-[#080c14] text-white antialiased font-sans">
        {children}
      </body>
    </html>
  );
}
