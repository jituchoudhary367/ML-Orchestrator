import { create } from 'zustand';

// Matches backend DomainEvent schema
export interface DomainEvent {
  event_id: string;
  event_type: string;
  timestamp: string;
  tenant_id: string;
  user_id?: string;
  project_id?: string;
  workflow_id?: string;
  entity_id: string;
  sequence: number;
  correlation_id?: string;
  causation_id?: string;
  version: number;
  payload: Record<string, any>;
}

type EventListener = (event: DomainEvent) => void;

const MAX_DEDUP_IDS = 500;

interface EventStoreState {
  connectionStatus: 'disconnected' | 'connecting' | 'connected' | 'error';
  lastEventId: string | null;
  lastEventTimestamp: string | null;
  recentEventIds: string[];
  listeners: Record<string, EventListener[]>;
  setConnectionStatus: (status: 'disconnected' | 'connecting' | 'connected' | 'error') => void;
  setLastEventId: (id: string) => void;
  subscribe: (eventType: string, listener: EventListener) => () => void;
  dispatch: (event: DomainEvent, streamCursorId?: string) => void;
  clearListeners: () => void;
}

export const useEventStore = create<EventStoreState>()((set, get) => ({
  connectionStatus: 'disconnected',
  lastEventId: null,
  lastEventTimestamp: null,
  recentEventIds: [],
  listeners: {},

  setConnectionStatus: (status) => set({ connectionStatus: status }),
  setLastEventId: (id) => set({ lastEventId: id }),

  subscribe: (eventType, listener) => {
    set((state) => {
      const currentListeners = state.listeners[eventType] || [];
      return {
        listeners: {
          ...state.listeners,
          [eventType]: [...currentListeners, listener],
        },
      };
    });

    return () => {
      set((state) => {
        const currentListeners = state.listeners[eventType] || [];
        return {
          listeners: {
            ...state.listeners,
            [eventType]: currentListeners.filter((l) => l !== listener),
          },
        };
      });
    };
  },

  dispatch: (event, streamCursorId) => {
    // 1. Deduplicate events by event_id across SSE reconnect/replay
    const seen = get().recentEventIds;
    if (event.event_id && seen.includes(event.event_id)) {
      return;
    }

    const nextSeen = event.event_id
      ? [...seen.slice(-(MAX_DEDUP_IDS - 1)), event.event_id]
      : seen;

    set({
      recentEventIds: nextSeen,
      lastEventId: streamCursorId || event.event_id || get().lastEventId,
      lastEventTimestamp: event.timestamp || new Date().toISOString(),
    });

    // 2. Notify exact event matches
    const exactListeners = get().listeners[event.event_type] || [];
    exactListeners.forEach((listener) => {
      try {
        listener(event);
      } catch (err) {
        console.error(`Error in listener for ${event.event_type}:`, err);
      }
    });

    // 3. Notify wildcard prefix matches (e.g. 'harness.*', 'workflow.*', 'alert.*')
    const prefix = event.event_type.split('.')[0] + '.*';
    const wildcardListeners = get().listeners[prefix] || [];
    wildcardListeners.forEach((listener) => {
      try {
        listener(event);
      } catch (err) {
        console.error(`Error in wildcard listener for ${prefix}:`, err);
      }
    });

    const globalListeners = get().listeners['*'] || [];
    globalListeners.forEach((listener) => {
      try {
        listener(event);
      } catch (err) {
        console.error('Error in global listener:', err);
      }
    });
  },

  clearListeners: () => set({ listeners: {} }),
}));
