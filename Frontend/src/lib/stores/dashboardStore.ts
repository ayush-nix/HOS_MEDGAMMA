import { create } from "zustand";
import { persist } from "zustand/middleware";

interface DashboardState {
  currentPage: number;
  searchQuery: string;
  viewMode: "grid" | "list";
  setCurrentPage: (page: number) => void;
  setSearchQuery: (query: string) => void;
  setViewMode: (mode: "grid" | "list") => void;
  resetToFirstPage: () => void;
}

export const useDashboardStore = create<DashboardState>()(
  persist(
    (set) => ({
      currentPage: 0,
      searchQuery: "",
      viewMode: "grid",
      setCurrentPage: (page) => set({ currentPage: page }),
      setSearchQuery: (query) => set({ searchQuery: query, currentPage: 0 }), // Reset to first page when searching
      setViewMode: (mode) => set({ viewMode: mode }),
      resetToFirstPage: () => set({ currentPage: 0 }),
    }),
    {
      name: "dashboard-storage", // key in localStorage
    }
  )
);
