import { create } from "zustand";
import { persist } from "zustand/middleware";
interface UserState {
  id: string | null;
  role: "admin" | "user" | null;
  _hasHydrated: boolean;
  setUser: (id: string, role: "admin" | "user") => void;
  clearUser: () => void;
  setHasHydrated: (state: boolean) => void;
}
export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      id: null,
      role: null,
      _hasHydrated: false,
      setUser: (id, role) => set({ id, role }),
      clearUser: () => set({ id: null, role: null }),
      setHasHydrated: (state) => set({ _hasHydrated: state }),
    }),
    {
      name: "user-storage", // key in localStorage
      onRehydrateStorage: () => (state) => {
        state?.setHasHydrated(true);
      },
    }
  )
);