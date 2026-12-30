import apiClient from "@/lib/api";
import { AuthUser, clearAuthSession, setAuthSession } from "@/lib/auth";

interface AuthPayload {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

export const AuthService = {
  login: async (email: string, password: string): Promise<AuthUser> => {
    const res = await apiClient.post<{ success: boolean; data: AuthPayload }>("/auth/login", {
      email,
      password,
    });
    const payload = res.data.data;
    setAuthSession(payload.access_token, payload.user);
    return payload.user;
  },

  register: async (name: string, email: string, password: string): Promise<AuthUser> => {
    const res = await apiClient.post<{ success: boolean; data: AuthPayload }>("/auth/register", {
      name,
      email,
      password,
    });
    const payload = res.data.data;
    setAuthSession(payload.access_token, payload.user);
    return payload.user;
  },

  me: async (): Promise<AuthUser> => {
    const res = await apiClient.get<{ success: boolean; data: AuthUser }>("/auth/me");
    return res.data.data;
  },

  logout: (): void => {
    clearAuthSession();
  },
};
