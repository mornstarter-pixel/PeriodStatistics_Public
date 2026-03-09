import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { clearToken, getToken, login, me, register, resetPassword, setToken } from "@/lib/api";

function normalizedAppBasePath(): string {
  const raw = (import.meta.env.VITE_APP_BASE_PATH ?? "").trim();
  const effective = raw || "/period-management";
  if (effective === "/") return "/";
  return `/${effective.replace(/^\/+|\/+$/g, "")}/`;
}

export function useAuth() {
  const queryClient = useQueryClient();
  const [isReady, setIsReady] = useState(false);
  const [token, setAuthToken] = useState<string | null>(() => getToken());

  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: me,
    enabled: Boolean(token),
    retry: false,
  });

  useEffect(() => {
    setIsReady(true);
  }, []);

  const loginMutation = useMutation({
    mutationFn: async (payload: { username: string; password: string }) => {
      const result = await login(payload.username, payload.password);
      setToken(result.access_token);
      setAuthToken(result.access_token);
      return me();
    },
    onSuccess: (user) => {
      queryClient.setQueryData(["me"], user);
    },
  });

  const registerMutation = useMutation({
    mutationFn: async (payload: { username: string; password: string; inviteCode: string }) => {
      await register(payload.username, payload.password, payload.inviteCode);
      const result = await login(payload.username, payload.password);
      setToken(result.access_token);
      setAuthToken(result.access_token);
      return me();
    },
    onSuccess: (user) => {
      queryClient.setQueryData(["me"], user);
    },
  });

  const resetPasswordMutation = useMutation({
    mutationFn: async (payload: { username: string; resetCode: string; newPassword: string }) => {
      return resetPassword(payload.username, payload.resetCode, payload.newPassword);
    },
  });

  const logout = () => {
    try {
      window.history.replaceState({}, "", normalizedAppBasePath());
    } catch {
      // ignore history failures, continue logout flow
    }
    clearToken();
    setAuthToken(null);
    queryClient.clear();
  };

  return {
    isReady,
    user: meQuery.data ?? null,
    isLoadingUser: meQuery.isLoading,
    loginMutation,
    registerMutation,
    resetPasswordMutation,
    logout,
  };
}
