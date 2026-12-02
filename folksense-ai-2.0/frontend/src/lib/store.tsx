import { createContext, useContext } from "react";

export interface AppStore {
  meta: any;
  account: any;
  farmer: any;
  farmers: any[];
  setFarmer: (farmer: any) => void;
  reloadFarmers: () => Promise<any[]>;
  reloadMeta: () => Promise<void>;
  signOut: () => void;
  season: string;
}

export const StoreContext = createContext<AppStore>({
  meta: null,
  account: null,
  farmer: null,
  farmers: [],
  setFarmer: () => undefined,
  reloadFarmers: async () => [],
  reloadMeta: async () => undefined,
  signOut: () => undefined,
  season: "rabi",
});

export const useStore = () => useContext(StoreContext);

export const SEASON_LABEL: Record<string, string> = {
  kharif: "Kharif (Jun–Oct)",
  rabi: "Rabi (Nov–Mar)",
  summer: "Summer (Apr–May)",
};

export function seasonLabel(season: string): string {
  return SEASON_LABEL[season] ?? season;
}
