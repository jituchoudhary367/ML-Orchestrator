import { create } from 'zustand';
import { PipelineStatus, StageStatus } from '../api';
import { DomainEvent, useEventStore } from './useEventStore';

interface WorkflowStoreState {
  status: PipelineStatus | null;
  isLoading: boolean;
  error: string | null;

  // Actions
  fetchInitialStatus: (projectId: string) => Promise<void>;
  
  // Event handlers
  onWorkflowStarted: (event: DomainEvent) => void;
  onWorkflowCompleted: (event: DomainEvent) => void;
  onWorkflowFailed: (event: DomainEvent) => void;
  onAgentStarted: (event: DomainEvent) => void;
  onAgentCompleted: (event: DomainEvent) => void;
  onAgentFailed: (event: DomainEvent) => void;
  onAgentRetrying: (event: DomainEvent) => void;
}

// Ensure stages exist in order
const STAGE_ORDER = [
  'planner', 'analyst', 'cleaner', 'feature_engineer', 
  'model_selector', 'trainer', 'evaluator', 'deployer', 'monitor'
];

export const useWorkflowStore = create<WorkflowStoreState>()((set, get) => ({
  status: null,
  isLoading: false,
  error: null,

  fetchInitialStatus: async (projectId: string) => {
    set({ isLoading: true, error: null });
    try {
      const { api } = await import('../api');
      const data = await api.getPipelineStatus(projectId);
      set({ status: data, isLoading: false });
    } catch (err: any) {
      // 404 is fine if it hasn't started
      if (!err.message?.includes('404')) {
        set({ error: err.message, isLoading: false });
      } else {
        set({ isLoading: false });
      }
    }
  },

  onWorkflowStarted: (event) => {
    set({
      status: {
        project_id: event.project_id!,
        overall_status: 'running',
        started_at: event.payload.timestamp,
        stages: STAGE_ORDER.map(name => ({
          agent_name: name,
          display_name: name.replace('_', ' ').replace(/\b\w/g, l => l.toUpperCase()),
          status: 'pending'
        }))
      }
    });
  },

  onWorkflowCompleted: (event) => {
    set(state => {
      if (!state.status) return state;
      return {
        status: {
          ...state.status,
          overall_status: 'completed',
          completed_at: event.payload.completed_at
        }
      };
    });
  },

  onWorkflowFailed: (event) => {
    set(state => {
      if (!state.status) return state;
      return {
        status: {
          ...state.status,
          overall_status: 'failed',
          // Optionally add error field if we update the type
        }
      };
    });
  },

  onAgentStarted: (event) => {
    set(state => {
      if (!state.status) return state;
      const agentName = event.payload.agent_name;
      
      const newStages = state.status.stages.map(stage => {
        if (stage.agent_name === agentName) {
          return {
            ...stage,
            status: 'running',
            started_at: event.payload.started_at
          } as StageStatus;
        }
        return stage;
      });

      return {
        status: {
          ...state.status,
          current_stage: agentName,
          stages: newStages
        }
      };
    });
  },

  onAgentCompleted: (event) => {
    set(state => {
      if (!state.status) return state;
      const agentName = event.payload.agent_name;
      
      const newStages = state.status.stages.map(stage => {
        if (stage.agent_name === agentName) {
          return {
            ...stage,
            status: 'done',
            output: event.payload.output,
            duration_seconds: event.payload.duration_seconds
          } as StageStatus;
        }
        return stage;
      });

      return {
        status: {
          ...state.status,
          stages: newStages
        }
      };
    });
  },

  onAgentFailed: (event) => {
    set(state => {
      if (!state.status) return state;
      const agentName = event.payload.agent_name;
      
      const newStages = state.status.stages.map(stage => {
        if (stage.agent_name === agentName) {
          return {
            ...stage,
            status: 'failed',
            error: event.payload.error
          } as StageStatus;
        }
        return stage;
      });

      return {
        status: {
          ...state.status,
          stages: newStages
        }
      };
    });
  },

  onAgentRetrying: (event) => {
    set(state => {
      if (!state.status) return state;
      const agentName = event.payload.agent_name;
      
      const newStages = state.status.stages.map(stage => {
        if (stage.agent_name === agentName) {
          return {
            ...stage,
            status: 'healing',
            error: event.payload.error
          } as StageStatus;
        }
        return stage;
      });

      return {
        status: {
          ...state.status,
          stages: newStages
        }
      };
    });
  }
}));

// Hook up event store subscriptions
useEventStore.getState().subscribe('workflow.started', (e) => useWorkflowStore.getState().onWorkflowStarted(e));
useEventStore.getState().subscribe('workflow.completed', (e) => useWorkflowStore.getState().onWorkflowCompleted(e));
useEventStore.getState().subscribe('workflow.failed', (e) => useWorkflowStore.getState().onWorkflowFailed(e));
useEventStore.getState().subscribe('agent.started', (e) => useWorkflowStore.getState().onAgentStarted(e));
useEventStore.getState().subscribe('agent.completed', (e) => useWorkflowStore.getState().onAgentCompleted(e));
useEventStore.getState().subscribe('agent.failed', (e) => useWorkflowStore.getState().onAgentFailed(e));
useEventStore.getState().subscribe('agent.retrying', (e) => useWorkflowStore.getState().onAgentRetrying(e));
