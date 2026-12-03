import { create } from 'zustand';

/** The access token lives in memory only; the refresh token is an HttpOnly cookie (PRD 16). */
export interface Membership {
  tenant_id: string;
  name: string;
  status: string;
  role_key: string;
}

export interface Me {
  user: { id: string; display_name: string; phone: string | null; email: string | null };
  tenant: { id: string; name: string; business_type: string; business_type_name: string };
  /** Every shop this person belongs to (the header's switcher). */
  tenants: { id: string; name: string; business_type: string; business_type_name: string }[];
  /** What fits this business type (templates/profiles.json). */
  profile: { kind: 'product' | 'service'; screens: string[]; ask: string[]; tables?: boolean; recipes?: boolean };
  role: { key: string; name: string };
  permissions: string[];
}

interface SessionState {
  accessToken: string | null;
  me: Me | null;
  setAccessToken: (token: string | null) => void;
  setMe: (me: Me | null) => void;
  clear: () => void;
}

export const useSession = create<SessionState>((set) => ({
  accessToken: null,
  me: null,
  setAccessToken: (accessToken) => set({ accessToken }),
  setMe: (me) => set({ me }),
  clear: () => set({ accessToken: null, me: null }),
}));
