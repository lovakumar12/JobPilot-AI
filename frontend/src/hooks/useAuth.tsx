import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  authApi,
  getStoredToken,
  setStoredToken,
  type UserProfile,
} from "../api/client";

interface AuthContextValue {
  user: UserProfile | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [hasToken, setHasToken] = useState<boolean>(() => Boolean(getStoredToken()));

  const logout = useCallback(() => {
    setStoredToken(null);
    setHasToken(false);
    queryClient.removeQueries({ queryKey: ["auth", "me"] });
  }, [queryClient]);

  const { data: user = null, isLoading } = useQuery<UserProfile | null>({
    queryKey: ["auth", "me"],
    queryFn: () => authApi.getMe(logout),
    enabled: hasToken,
    retry: false,
  });

  useEffect(() => {
    if (!hasToken) {
      queryClient.removeQueries({ queryKey: ["auth", "me"] });
    }
  }, [hasToken, queryClient]);

  const login = useCallback(
    async (email: string, password: string) => {
      const tokenData = await authApi.login(email, password);
      setStoredToken(tokenData.access_token);
      setHasToken(true);
      await queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
    },
    [queryClient],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading: hasToken && isLoading,
      isAuthenticated: Boolean(user),
      login,
      logout,
    }),
    [user, hasToken, isLoading, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
