import { create } from 'zustand';
import { Project, api } from '../api';
import { DomainEvent, useEventStore } from './useEventStore';

interface ProjectStoreState {
  project: Project | null;
  isLoading: boolean;
  error: string | null;

  // Actions
  fetchProject: (projectId: string) => Promise<void>;
  
  // Event handlers
  onProjectUpdated: (event: DomainEvent) => void;
  onProjectDeleted: (event: DomainEvent) => void;
}

export const useProjectStore = create<ProjectStoreState>()((set, get) => ({
  project: null,
  isLoading: false,
  error: null,

  fetchProject: async (projectId: string) => {
    set({ isLoading: true, error: null });
    try {
      const data = await api.getProject(projectId);
      set({ project: data, isLoading: false });
    } catch (err: any) {
      set({ error: err.message, isLoading: false });
    }
  },

  onProjectUpdated: (event) => {
    set(state => {
      if (!state.project || state.project.id !== event.project_id) return state;
      return {
        project: {
          ...state.project,
          ...event.payload
        }
      };
    });
  },

  onProjectDeleted: (event) => {
    set(state => {
      if (!state.project || state.project.id !== event.project_id) return state;
      return {
        project: null,
        error: 'Project was deleted.'
      };
    });
  }
}));

useEventStore.getState().subscribe('project.updated', (e) => useProjectStore.getState().onProjectUpdated(e));
useEventStore.getState().subscribe('project.deleted', (e) => useProjectStore.getState().onProjectDeleted(e));
