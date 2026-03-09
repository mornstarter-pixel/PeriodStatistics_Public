import { BarChart3, CalendarDays, ClipboardList, Compass, Gauge, Inbox, ShieldCheck } from "lucide-react";
import { NavLink } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { fetchDailyByDate, fetchMailboxConversations, fetchMindGuessTodayStatus } from "@/lib/api";
import { toISODate } from "@/lib/date";
import { cn } from "@/lib/utils";

interface SidebarProps {
  isAdmin: boolean;
  isFinanceOnly?: boolean;
}

export function Sidebar({ isAdmin, isFinanceOnly = false }: SidebarProps) {
  const todayIso = toISODate(new Date());

  const conversationsQuery = useQuery({
    queryKey: ["mailbox", "conversations", "sidebar"],
    queryFn: fetchMailboxConversations,
    refetchInterval: 10000,
  });
  const todayDailyQuery = useQuery({
    queryKey: ["daily", "today", "sidebar", todayIso],
    queryFn: () => fetchDailyByDate(todayIso),
    enabled: !isFinanceOnly,
    refetchInterval: 10000,
  });
  const mindGuessStatusQuery = useQuery({
    queryKey: ["explore", "mind-guess", "sidebar"],
    queryFn: fetchMindGuessTodayStatus,
    enabled: !isFinanceOnly,
    refetchInterval: 10000,
  });

  const mailboxUnread = (conversationsQuery.data ?? []).reduce((sum, item) => sum + (item.unread_count || 0), 0);
  const dailyUnread = !isFinanceOnly && !todayDailyQuery.isLoading && !todayDailyQuery.isError && !todayDailyQuery.data ? 1 : 0;
  const todaySection = mindGuessStatusQuery.data?.today_section;
  const hasMindGuessUnread =
    !isFinanceOnly &&
    !mindGuessStatusQuery.isLoading &&
    !mindGuessStatusQuery.isError &&
    Boolean(todaySection) &&
    (todaySection?.slots_filled ?? 0) > 0 &&
    (todaySection?.seats_remaining ?? 0) > 0 &&
    !Boolean(todaySection?.current_user_joined);
  const exploreUnread = hasMindGuessUnread ? 1 : 0;

  const items = isFinanceOnly
    ? [{ to: "/mailbox", label: "收发件箱", icon: Inbox }]
    : [
        { to: "/daily-log", label: "每日记录", icon: ClipboardList },
        { to: "/dashboard", label: "总览看板", icon: Gauge },
        { to: "/cycles", label: "周期管理", icon: CalendarDays },
        { to: "/analytics", label: "分析中心", icon: BarChart3 },
        { to: "/explore", label: "探索广场", icon: Compass },
        { to: "/mailbox", label: "收发件箱", icon: Inbox },
      ];

  if (isAdmin) {
    items.push({ to: "/admin", label: "管理员后台", icon: ShieldCheck });
  }

  return (
    <aside className="fixed left-0 top-0 h-screen w-64 border-r border-border bg-card/85 p-5 backdrop-blur">
      <h1 className="font-display text-2xl font-bold tracking-tight text-foreground">经期管理</h1>
      <p className="mt-1 text-sm text-mutedForeground">健康记录平台</p>
      <nav className="mt-8 space-y-2">
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition",
                  isActive
                    ? "bg-primary text-primaryForeground"
                    : "text-foreground hover:bg-muted hover:text-foreground",
                )
              }
            >
              <Icon size={16} />
              <span>{item.label}</span>
              {item.to === "/mailbox" && mailboxUnread > 0 ? (
                <span className="ml-auto rounded-full bg-rose-500 px-2 py-0.5 text-[11px] font-semibold text-white">
                  {mailboxUnread > 99 ? "99+" : mailboxUnread}
                </span>
              ) : null}
              {item.to === "/daily-log" && dailyUnread > 0 ? (
                <span className="ml-auto rounded-full bg-rose-500 px-2 py-0.5 text-[11px] font-semibold text-white">1</span>
              ) : null}
              {item.to === "/explore" && exploreUnread > 0 ? (
                <span className="ml-auto rounded-full bg-rose-500 px-2 py-0.5 text-[11px] font-semibold text-white">1</span>
              ) : null}
            </NavLink>
          );
        })}
      </nav>
    </aside>
  );
}
