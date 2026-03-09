import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { motion } from "framer-motion";
import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/hooks/useAuth";
import { AnalyticsPage } from "@/pages/analytics-page";
import { AuthPage } from "@/pages/auth-page";
import { CyclesPage } from "@/pages/cycles-page";
import { DailyLogPage } from "@/pages/daily-log-page";
import { DashboardPage } from "@/pages/dashboard-page";
import { AdminPage } from "@/pages/admin-page";
import { MailboxPage } from "@/pages/mailbox-page";
import { ExplorePage } from "@/pages/explore-page";

function normalizeBasePath(raw: string | undefined): string | undefined {
  const value = (raw ?? "").trim();
  const effective = value || "/period-management";
  if (effective === "/") return undefined;
  return `/${effective.replace(/^\/+|\/+$/g, "")}`;
}

function AppLayout({
  username,
  isAdmin,
  isFinanceOnly,
  tokenBalance,
  onLogout,
}: {
  username: string;
  isAdmin: boolean;
  isFinanceOnly: boolean;
  tokenBalance: number;
  onLogout: () => void;
}) {
  const basename = normalizeBasePath(import.meta.env.VITE_APP_BASE_PATH);
  const defaultPath = isFinanceOnly ? "/mailbox" : "/daily-log";

  return (
    <BrowserRouter basename={basename}>
      <Sidebar isAdmin={isAdmin} isFinanceOnly={isFinanceOnly} />
      <main className="ml-64 min-h-screen w-[calc(100%-16rem)] min-w-0 overflow-x-hidden p-5">
        <Topbar userEmail={username} isAdmin={isAdmin} fallbackTokenBalance={tokenBalance} onLogout={onLogout} />
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          <Routes>
            <Route path="/" element={<Navigate to={defaultPath} replace />} />
            {!isFinanceOnly ? (
              <>
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/daily-log" element={<DailyLogPage />} />
                <Route path="/cycles" element={<CyclesPage />} />
                <Route path="/analytics" element={<AnalyticsPage />} />
                <Route path="/explore" element={<ExplorePage />} />
              </>
            ) : null}
            <Route path="/mailbox" element={<MailboxPage />} />
            {isAdmin ? <Route path="/admin" element={<AdminPage />} /> : null}
            <Route path="*" element={<Navigate to={defaultPath} replace />} />
          </Routes>
        </motion.div>
      </main>
    </BrowserRouter>
  );
}

function DesktopOnlyHint() {
  return (
    <div className="flex min-h-screen items-center justify-center p-8">
      <Card className="max-w-lg">
        <CardTitle>仅支持桌面端访问</CardTitle>
        <CardDescription className="mt-2">当前应用为桌面分析场景设计，请使用更大屏幕打开。</CardDescription>
      </Card>
    </div>
  );
}

export default function App() {
  const { isReady, user, isLoadingUser, loginMutation, registerMutation, resetPasswordMutation, logout } = useAuth();
  const [showDesktopOnly, setShowDesktopOnly] = useState(false);

  useEffect(() => {
    const checkDesktopOnly = () => {
      const ua = navigator.userAgent || "";
      const mobileUA = /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini|Mobile/i.test(ua);
      const coarsePointer = window.matchMedia("(pointer: coarse)").matches;
      const touchPoints = navigator.maxTouchPoints > 0;
      const isLikelyMobile = mobileUA || (coarsePointer && touchPoints);
      const isTooNarrow = window.innerWidth < 820;
      setShowDesktopOnly(isLikelyMobile && isTooNarrow);
    };

    checkDesktopOnly();
    window.addEventListener("resize", checkDesktopOnly);
    return () => window.removeEventListener("resize", checkDesktopOnly);
  }, []);

  if (!isReady || isLoadingUser) {
    return null;
  }

  if (showDesktopOnly) {
    return <DesktopOnlyHint />;
  }

  if (!user) {
    const isLoading = loginMutation.isPending || registerMutation.isPending || resetPasswordMutation.isPending;
    return (
      <AuthPage
        isLoading={isLoading}
        onLogin={async (username, password) => {
          await loginMutation.mutateAsync({ username, password });
        }}
        onRegister={async (username, password, inviteCode) => {
          await registerMutation.mutateAsync({ username, password, inviteCode });
        }}
        onResetPassword={async (username, resetCode, newPassword) => {
          await resetPasswordMutation.mutateAsync({ username, resetCode, newPassword });
        }}
      />
    );
  }

  return (
    <AppLayout
      username={user.username}
      isAdmin={user.is_admin}
      isFinanceOnly={user.is_finance_only}
      tokenBalance={user.token_balance}
      onLogout={logout}
    />
  );
}

