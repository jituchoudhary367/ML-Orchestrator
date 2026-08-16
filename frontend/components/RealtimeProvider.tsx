"use client";

import React, { useEffect, useRef } from "react";
import { useEventStore } from "../lib/stores/useEventStore";

interface RealtimeProviderProps {
  children: React.ReactNode;
  projectId?: string; // If provided, scope SSE to project; otherwise, global
}

export function RealtimeProvider({ children, projectId }: RealtimeProviderProps) {
  const { setConnectionStatus, dispatch, lastEventId } = useEventStore();
  const eventSourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    // Determine SSE endpoint based on scope
    const baseUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    const endpoint = projectId 
      ? `${baseUrl}/api/v1/events/stream/${projectId}`
      : `${baseUrl}/api/v1/events/stream`;

    // Append cursor if we have a lastEventId, otherwise default to $ for global or 0 for project
    let url = endpoint;
    if (lastEventId) {
      url += `?cursor=${lastEventId}`;
    } else {
      url += `?cursor=${projectId ? '0' : '$'}`; // Project stream defaults to replay history
    }

    const token = localStorage.getItem("ml_token");
    
    // We use standard EventSource. Since it doesn't natively support custom headers,
    // we could use a polyfill or pass token in URL. For simplicity in this demo,
    // we assume the backend might allow token in query param or we use a polyfill.
    // Assuming backend accepts `?token=` if we want auth on SSE.
    if (token) {
      url += `&token=${token}`;
    }

    console.log(`[RealtimeProvider] Connecting to ${url}`);
    setConnectionStatus("connecting");

    const es = new EventSource(url);
    eventSourceRef.current = es;

    es.onopen = () => {
      console.log("[RealtimeProvider] Connected.");
      setConnectionStatus("connected");
    };

    es.onerror = (err) => {
      console.error("[RealtimeProvider] SSE Error:", err);
      setConnectionStatus("error");
      // EventSource auto-reconnects, but we track status
    };

    // We rely on the backend yielding "event: message" 
    es.onmessage = (e) => {
      if (!e.data || e.data === ": heartbeat") return;
      try {
        const payload = JSON.parse(e.data);
        dispatch(payload);
      } catch (err) {
        console.error("Failed to parse SSE data", err);
      }
    };

    // Listen for custom system errors from the backend
    es.addEventListener("system.error", (e: any) => {
      console.error("[RealtimeProvider] System Error Event:", e.data);
    });

    return () => {
      console.log("[RealtimeProvider] Disconnecting...");
      es.close();
      setConnectionStatus("disconnected");
    };
  }, [projectId, setConnectionStatus, dispatch, lastEventId]);

  return <>{children}</>;
}
