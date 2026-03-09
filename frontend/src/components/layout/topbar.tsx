import { useEffect, useRef, useState } from "react";
import { LogOut, Moon, Sun } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { fetchMyTokenLedger, fetchWallet } from "@/lib/api";
import { useTheme } from "@/lib/theme";
import type { MailTokenLedgerEntry } from "@/types/api";

interface TopbarProps {
  userEmail: string;
  isAdmin: boolean;
  fallbackTokenBalance?: number;
  onLogout: () => void;
}

export function Topbar({ userEmail, isAdmin, fallbackTokenBalance = 0, onLogout }: TopbarProps) {
  const { theme, toggleTheme } = useTheme();
  const [activeToast, setActiveToast] = useState<MailTokenLedgerEntry | null>(null);
  const initializedRef = useRef(false);
  const lastSeenLedgerIdRef = useRef<number>(0);

  const walletQuery = useQuery({
    queryKey: ["mailbox", "wallet", "topbar"],
    queryFn: fetchWallet,
    refetchInterval: 15000,
  });

  const ledgerQuery = useQuery({
    queryKey: ["mailbox", "token-ledger", "topbar"],
    queryFn: () => fetchMyTokenLedger(),
    refetchInterval: 5000,
  });

  useEffect(() => {
    const rows = ledgerQuery.data ?? [];
    if (rows.length === 0) return;
    const newestId = Math.max(...rows.map((row) => row.id));
    if (!initializedRef.current) {
      initializedRef.current = true;
      lastSeenLedgerIdRef.current = newestId;
      return;
    }

    const unseen = rows
      .filter((row) => row.id > lastSeenLedgerIdRef.current)
      .sort((a, b) => a.id - b.id);
    if (unseen.length > 0) {
      // 新提示直接覆盖当前横幅，不排队等待旧提示消失。
      setActiveToast(unseen[unseen.length - 1]);
      lastSeenLedgerIdRef.current = newestId;
    }
  }, [ledgerQuery.data]);

  useEffect(() => {
    if (!activeToast) return;
    const timer = window.setTimeout(() => setActiveToast(null), 8000);
    return () => window.clearTimeout(timer);
  }, [activeToast]);

  const tokenBalance = walletQuery.data?.token_balance ?? fallbackTokenBalance;
  const tokenBalanceText = Number(tokenBalance).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  return (
    <>
      <header className="sticky top-0 z-20 mb-5 flex items-center justify-between rounded-2xl border border-border bg-card/80 px-5 py-4 shadow-soft backdrop-blur">
        <div>
          <p className="font-display text-xl font-semibold text-foreground">经期管理面板</p>
          <p className="text-sm text-mutedForeground">
            {userEmail}
            {isAdmin ? " · 管理员" : ""}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-stretch gap-2 rounded-xl border border-primary/35 bg-primary/5 p-1">
            <div className="rounded-lg border border-primary/40 bg-background px-3 py-1 text-xs font-semibold tracking-wide text-primary">
              coin
            </div>
            <div className="rounded-lg border border-primary/40 bg-background px-3 py-1 text-sm font-bold text-foreground">
              {tokenBalanceText}
            </div>
          </div>

          <Button variant="outline" size="sm" onClick={toggleTheme}>
            {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
          </Button>
          <Button variant="outline" size="sm" onClick={onLogout}>
            <LogOut size={16} />
          </Button>
        </div>
      </header>

      {activeToast ? (
        <div className="pointer-events-none sticky top-24 z-[60] mb-5 mt-[-10px]">
          <div
            className={`w-full min-w-0 overflow-hidden rounded-full border-2 px-6 py-3 shadow-soft ${
              activeToast.delta >= 0 ? "border-emerald-700 bg-emerald-100 text-emerald-950" : "border-rose-700 bg-rose-100 text-rose-950"
            }`}
          >
            <div className="flex w-full min-w-0 items-center justify-between gap-4">
              <p className="text-base font-black tracking-wide">
                {activeToast.delta >= 0 ? "coin 入账" : "coin 扣除"} ·{" "}
                {Number(Math.abs(activeToast.delta)).toLocaleString("zh-CN", {
                  minimumFractionDigits: 2,
                  maximumFractionDigits: 2,
                })}{" "}
                coin
              </p>
              <p className="min-w-0 truncate text-sm font-semibold">{activeToast.reason}</p>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
