import { useEffect, useMemo, useRef, useState } from "react";
import axios from "axios";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchMailboxConversations,
  fetchMailboxMessages,
  fetchMailboxUsers,
  sendMailboxMessage,
  transferMailboxTokens,
} from "@/lib/api";
import type { ConversationSummary } from "@/types/api";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { formatLocalDateTime } from "@/lib/datetime";

export function MailboxPage() {
  const queryClient = useQueryClient();
  const messageEndRef = useRef<HTMLDivElement | null>(null);
  const [selectedPartnerId, setSelectedPartnerId] = useState<number | null>(null);
  const [content, setContent] = useState("");
  const [transferAmount, setTransferAmount] = useState("1");
  const [transferNote, setTransferNote] = useState("");
  const [showTransferForm, setShowTransferForm] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const markConversationReadLocally = (partnerId: number) => {
    queryClient.setQueriesData(
      { queryKey: ["mailbox", "conversations"] },
      (old: ConversationSummary[] | undefined) =>
        old?.map((item) => (item.partner_id === partnerId ? { ...item, unread_count: 0 } : item)) ?? old,
    );
  };

  const usersQuery = useQuery({
    queryKey: ["mailbox", "users"],
    queryFn: fetchMailboxUsers,
  });

  const conversationsQuery = useQuery({
    queryKey: ["mailbox", "conversations"],
    queryFn: fetchMailboxConversations,
    refetchInterval: 10000,
  });

  const messagesQuery = useQuery({
    queryKey: ["mailbox", "messages", selectedPartnerId],
    queryFn: () => fetchMailboxMessages(selectedPartnerId as number),
    enabled: selectedPartnerId !== null,
    refetchInterval: 10000,
  });

  useEffect(() => {
    if (selectedPartnerId !== null) return;
    const fromConversation = conversationsQuery.data?.[0]?.partner_id;
    if (fromConversation !== undefined) {
      setSelectedPartnerId(fromConversation);
      return;
    }
    const fromUsers = usersQuery.data?.[0]?.id;
    if (fromUsers !== undefined) setSelectedPartnerId(fromUsers);
  }, [conversationsQuery.data, selectedPartnerId, usersQuery.data]);

  useEffect(() => {
    messageEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messagesQuery.data, selectedPartnerId]);

  useEffect(() => {
    if (selectedPartnerId === null || !messagesQuery.data) return;
    markConversationReadLocally(selectedPartnerId);
    void queryClient.invalidateQueries({ queryKey: ["mailbox", "conversations"] });
  }, [messagesQuery.data, queryClient, selectedPartnerId]);

  useEffect(() => {
    setShowTransferForm(false);
  }, [selectedPartnerId]);

  const sendMutation = useMutation({
    mutationFn: async () => {
      if (!selectedPartnerId) throw new Error("未选择收件人");
      if (selectedPartnerIsRobot) throw new Error("机器人账号不支持主动消息");
      const trimmed = content.trim();
      if (!trimmed) throw new Error("消息内容不能为空");
      return sendMailboxMessage(selectedPartnerId, trimmed);
    },
    onSuccess: async () => {
      setContent("");
      setFeedback({ type: "success", text: "消息发送成功" });
      await queryClient.invalidateQueries({ queryKey: ["mailbox", "messages"] });
      await queryClient.invalidateQueries({ queryKey: ["mailbox", "conversations"] });
    },
    onError: (error: unknown) => {
      const fallback = "发送失败";
      const detail = axios.isAxiosError(error) ? error.response?.data?.detail : undefined;
      setFeedback({ type: "error", text: detail ?? (error instanceof Error ? error.message : fallback) });
    },
  });

  const transferMutation = useMutation({
    mutationFn: async () => {
      if (!selectedPartnerId) throw new Error("未选择收件人");
      if (selectedPartnerIsRobot) throw new Error("机器人账号不支持主动转账");
      const amount = parsePositiveAmount(transferAmount);
      if (amount === null) throw new Error("转账 coin 必须大于 0");
      return transferMailboxTokens(selectedPartnerId, amount, transferNote.trim() || undefined);
    },
    onSuccess: async (data) => {
      setTransferNote("");
      setShowTransferForm(false);
      setFeedback({ type: "success", text: `转账成功，当前余额 ${formatcoin(data.sender_balance)}` });
      await queryClient.invalidateQueries({ queryKey: ["mailbox", "messages"] });
      await queryClient.invalidateQueries({ queryKey: ["mailbox", "conversations"] });
      await queryClient.invalidateQueries({ queryKey: ["mailbox", "wallet"] });
      await queryClient.invalidateQueries({ queryKey: ["mailbox", "ledger"] });
    },
    onError: (error: unknown) => {
      const fallback = "转账失败";
      const detail = axios.isAxiosError(error) ? error.response?.data?.detail : undefined;
      setFeedback({ type: "error", text: detail ?? (error instanceof Error ? error.message : fallback) });
    },
  });

  const contacts = useMemo(() => {
    const map = new Map<
      number,
      {
        username: string;
        unreadCount: number;
        lastMessageAt?: string;
        lastMessage?: string;
        isAdmin: boolean;
        isFinanceOnly: boolean;
      }
    >();
    for (const user of usersQuery.data ?? []) {
      map.set(user.id, {
        username: user.username,
        unreadCount: 0,
        isAdmin: user.is_admin,
        isFinanceOnly: user.is_finance_only,
      });
    }
    for (const item of conversationsQuery.data ?? []) {
      const existing = map.get(item.partner_id);
      map.set(item.partner_id, {
        username: item.partner_username,
        unreadCount: item.unread_count,
        lastMessageAt: item.last_message_at,
        lastMessage: item.last_message,
        isAdmin: existing?.isAdmin ?? item.partner_is_admin,
        isFinanceOnly: existing?.isFinanceOnly ?? item.partner_is_finance_only,
      });
    }
    return Array.from(map.entries())
      .map(([id, value]) => ({ id, ...value }))
      .sort((a, b) => {
        if (!a.lastMessageAt && !b.lastMessageAt) return a.id - b.id;
        if (!a.lastMessageAt) return 1;
        if (!b.lastMessageAt) return -1;
        return a.lastMessageAt < b.lastMessageAt ? 1 : -1;
      });
  }, [conversationsQuery.data, usersQuery.data]);

  const selectedPartner = contacts.find((item) => item.id === selectedPartnerId) ?? null;
  const selectedPartnerIsRobot = Boolean(selectedPartner?.isFinanceOnly);
  const parsedTransferAmount = parsePositiveAmount(transferAmount);

  return (
    <div className="space-y-5">
      <Card>
        <CardTitle>收发件箱</CardTitle>
        <CardDescription>普通消息使用聊天气泡；coin 转账消息单独高亮。</CardDescription>
      </Card>

      <div className="grid grid-cols-[320px_1fr] gap-5">
        <Card className="h-[720px] overflow-auto">
          <CardTitle>联系人</CardTitle>
          <CardDescription>点击联系人查看对话</CardDescription>
          <div className="mt-4 space-y-2">
            {contacts.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`w-full rounded-xl border px-3 py-2 text-left ${
                  selectedPartnerId === item.id ? "border-primary bg-primary/10" : "border-border bg-card"
                }`}
                onClick={() => {
                  setSelectedPartnerId(item.id);
                  setFeedback(null);
                  markConversationReadLocally(item.id);
                }}
              >
                <div className="flex items-center gap-2">
                  <p className="text-sm font-semibold">{item.username}</p>
                  {item.isFinanceOnly ? (
                    <span className="rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">机器人</span>
                  ) : null}
                  {item.isAdmin ? (
                    <span className="rounded-full border border-sky-300 bg-sky-50 px-2 py-0.5 text-[11px] font-semibold text-sky-700">管理员</span>
                  ) : null}
                </div>
                <p className="line-clamp-1 text-xs text-mutedForeground">{item.lastMessage ?? "暂无消息"}</p>
                {!item.isFinanceOnly && item.unreadCount > 0 ? <p className="mt-1 text-xs font-semibold text-rose-600">未读 {item.unreadCount}</p> : null}
              </button>
            ))}
          </div>
        </Card>

        <Card className="flex h-[720px] flex-col">
          <div>
            <CardTitle>
              {selectedPartner ? `与 ${selectedPartner.username} 的对话` : "请选择联系人"}
              {selectedPartner?.isFinanceOnly ? (
                <span className="ml-2 rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-700">机器人</span>
              ) : null}
              {selectedPartner?.isAdmin ? (
                <span className="ml-2 rounded-full border border-sky-300 bg-sky-50 px-2 py-0.5 text-xs font-semibold text-sky-700">管理员</span>
              ) : null}
            </CardTitle>
            <CardDescription>发送消息或发起 coin 转账</CardDescription>
          </div>

          <div className="mt-4 flex-1 overflow-y-auto rounded-xl border border-border/70 bg-muted/15 p-3">
            {(messagesQuery.data ?? []).map((item) => {
              const mine = selectedPartnerId !== null && item.receiver_id === selectedPartnerId;
              const isTransfer = item.related_token_delta !== null;
              return (
                <div key={item.id} className={`mb-3 flex ${mine ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`max-w-[76%] rounded-2xl px-3 py-2 text-sm ${
                      isTransfer
                        ? mine
                          ? "rounded-br-sm border border-amber-300 bg-amber-100 text-amber-900"
                          : "rounded-bl-sm border border-emerald-300 bg-emerald-100 text-emerald-900"
                        : mine
                          ? "rounded-br-sm border border-primary/45 bg-primary text-primary-foreground"
                          : "rounded-bl-sm border border-border bg-card text-foreground"
                    }`}
                  >
                    {isTransfer ? <p className="mb-1 text-xs font-semibold">coin 转账消息</p> : null}
                    <p>{item.content}</p>
                    <p className="mt-1 text-xs opacity-75">
                      {formatLocalDateTime(item.created_at)}
                      {item.related_token_delta !== null ? ` · 转账 ${formatcoin(item.related_token_delta)}` : ""}
                    </p>
                  </div>
                </div>
              );
            })}
            <div ref={messageEndRef} />
          </div>

          <div className="mt-3 border-t border-border pt-3">
            <Textarea
              rows={3}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder={
                !selectedPartner
                  ? "请先选择联系人"
                  : selectedPartnerIsRobot
                    ? "机器人账号仅接收系统消息，不支持主动发送"
                    : "输入消息内容..."
              }
              disabled={!selectedPartner || selectedPartnerIsRobot}
            />

            {!showTransferForm ? (
              <div className="mt-3 flex items-center justify-between">
                <Button
                  variant="outline"
                  onClick={() => setShowTransferForm(true)}
                  disabled={!selectedPartner || selectedPartnerIsRobot || sendMutation.isPending}
                >
                  转账 coin
                </Button>
                <Button
                  onClick={() => sendMutation.mutate()}
                  disabled={!selectedPartner || selectedPartnerIsRobot || sendMutation.isPending || transferMutation.isPending}
                >
                  {sendMutation.isPending ? "发送中..." : "发送消息"}
                </Button>
              </div>
            ) : (
              <div className="mt-3 space-y-2 rounded-xl border border-amber-300 bg-amber-50 p-3">
                <p className="text-sm font-semibold text-amber-900">coin 转账</p>
                <div className="grid grid-cols-[140px_1fr] gap-2">
                  <Input
                    type="number"
                    min={0.01}
                    step={0.01}
                    value={transferAmount}
                    onChange={(e) => setTransferAmount(e.target.value)}
                    disabled={!selectedPartner || selectedPartnerIsRobot}
                  />
                  <Input
                    value={transferNote}
                    onChange={(e) => setTransferNote(e.target.value)}
                    placeholder="备注（可选）"
                    disabled={!selectedPartner || selectedPartnerIsRobot}
                  />
                </div>
                <div className="flex items-center justify-between">
                  <Button variant="outline" onClick={() => setShowTransferForm(false)} disabled={transferMutation.isPending}>
                    取消
                  </Button>
                  <div className="flex gap-2">
                    <Button onClick={() => sendMutation.mutate()} disabled={!selectedPartner || sendMutation.isPending || transferMutation.isPending}>
                      {sendMutation.isPending ? "发送中..." : "发送消息"}
                    </Button>
                    <Button
                      onClick={() => transferMutation.mutate()}
                      disabled={
                        !selectedPartner ||
                        selectedPartnerIsRobot ||
                        transferMutation.isPending ||
                        sendMutation.isPending ||
                        parsedTransferAmount === null
                      }
                    >
                      {transferMutation.isPending ? "转账中..." : "确认转账"}
                    </Button>
                  </div>
                </div>
              </div>
            )}
            {selectedPartnerIsRobot ? <p className="mt-2 text-xs text-amber-700">机器人账号仅用于系统流转，不支持主动发消息或转账。</p> : null}

            {feedback ? (
              <p className={`mt-2 text-sm ${feedback.type === "success" ? "text-emerald-600" : "text-rose-600"}`}>
                {feedback.text}
              </p>
            ) : null}
          </div>
        </Card>
      </div>
    </div>
  );
}

function parsePositiveAmount(value: string): number | null {
  if (!value.trim()) return null;
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return null;
  const rounded = Math.round(parsed * 100) / 100;
  return rounded > 0 ? rounded : null;
}

function formatcoin(value: number): string {
  return Number(value).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}
