"use client";

import React, { useEffect, useRef } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { useEventStore } from "../lib/stores/useEventStore";

interface RealtimeProviderProps {
  children: React.ReactNode;
  projectId?: string;
}

export function RealtimeProvider({ children, projectId }: RealtimeProviderProps) {
  const { token: authToken } = useAuth();
  const setConnectionStatus = useEventStore((s) => s.setConnectionStatus);
  const dispatch = useEventStore((s) => s.dispatch);
  const eventSourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    const token =
      authToken ||
      localStorage.getItem("ml_token") ||
      sessionStorage.getItem("ml_token");
    if (!token) {
      setConnectionStatus("disconnected");
      return;
    }

    const baseUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    const endpoint = projectId
      ? `${baseUrl}/api/v1/events/stream/${projectId}`
      : `${baseUrl}/api/v1/events/stream`;

    const cursor = useEventStore.getState().lastEventId || (projectId ? "0" : "$");
    const url = `${endpoint}?cursor=${encodeURIComponent(cursor)}&token=${encodeURIComponent(token)}`;

    setConnectionStatus("connecting");
    const es = new EventSource(url);
    eventSourceRef.current = es;

    es.onopen = () => {
      setConnectionStatus("connected");
    };

    es.onerror = () => {
      setConnectionStatus("error");
    };

    es.onmessage = (e) => {
      if (!e.data || e.data === ": heartbeat") return;
      try {
        const raw = JSON.parse(e.data);
        const parsedPayload =
          typeof raw.payload === "string"
            ? JSON.parse(raw.payload)
            : raw.payload || {};
        dispatch(
          {
            ...raw,
            sequence: Number(raw.sequence || 0),
            version: Number(raw.version || 1),
            payload: parsedPayload,
          },
          e.lastEventId || undefined
        );
      } catch {
        // Ignore malformed non-JSON frame
      }
    };

    es.addEventListener("system.error", () => {
      setConnectionStatus("error");
    });

    return () => {
      es.close();
      setConnectionStatus("disconnected");
    };
  }, [authToken, projectId, setConnectionStatus, dispatch]);

  return <>{children}</>;
}
