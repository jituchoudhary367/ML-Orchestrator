import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
export function formatDuration(seconds?: number | null): string {
  if (!seconds) return "—";
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}m ${secs}s`;
}

export function formatMetric(value?: number | null, decimals = 4): string {
  if (value === null || value === undefined) return "—";
  return (value * 100).toFixed(decimals === 4 ? 2 : decimals) + "%";
}

export function formatScore(value?: number | null): string {
  if (value === null || value === undefined) return "—";
  return value.toFixed(4);
}
