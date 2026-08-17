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

interface EventStoreState {
  connectionStatus: 'disconnected' | 'connecting' | 'connected' | 'error';
  lastEventId: string | null;
  listeners: Record<string, EventListener[]>;
  setConnectionStatus: (status: 'disconnected' | 'connecting' | 'connected' | 'error') => void;
  setLastEventId: (id: string) => void;
  subscribe: (eventType: string, listener: EventListener) => () => void;
  dispatch: (event: DomainEvent) => void;
  clearListeners: () => void;
}

export const useEventStore = create<EventStoreState>()((set, get) => ({
  connectionStatus: 'disconnected',
  lastEventId: null,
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

    // Return unsubscribe function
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

  dispatch: (event) => {
    // 1. Update last seen ID for reconnection
    get().setLastEventId(event.event_id); // we might want to use msg_id from SSE

    // 2. Notify exact event matches (e.g. 'workflow.started')
    const exactListeners = get().listeners[event.event_type] || [];
    exactListeners.forEach((listener) => {
      try {
        listener(event);
      } catch (err) {
        console.error(`Error in listener for ${event.event_type}:`, err);
      }
    });

    // 3. Notify wildcard matches (e.g. 'workflow.*' or '*')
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
        console.error(`Error in global listener:`, err);
      }
    });
  },

  clearListeners: () => set({ listeners: {} }),
}));
