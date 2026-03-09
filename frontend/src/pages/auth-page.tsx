import { useMemo, useState } from "react";
import axios from "axios";
import { motion } from "framer-motion";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface AuthPageProps {
  onLogin: (username: string, password: string) => Promise<void>;
  onRegister: (username: string, password: string, inviteCode: string) => Promise<void>;
  onResetPassword: (username: string, resetCode: string, newPassword: string) => Promise<void>;
  isLoading: boolean;
}

export function AuthPage({ onLogin, onRegister, onResetPassword, isLoading }: AuthPageProps) {
  const [mode, setMode] = useState<"login" | "register" | "reset">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [resetCode, setResetCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const canSubmit = useMemo(() => {
    if (mode === "login") return Boolean(username && password);
    if (mode === "register") return Boolean(username && password && inviteCode);
    return Boolean(username && resetCode && newPassword);
  }, [inviteCode, mode, newPassword, password, resetCode, username]);

  const handleSubmit = async () => {
    setFeedback(null);
    try {
      if (mode === "login") {
        await onLogin(username, password);
        setFeedback({ type: "success", text: "登录成功，正在进入系统..." });
        return;
      }
      if (mode === "register") {
        await onRegister(username, password, inviteCode);
        setFeedback({ type: "success", text: "注册并登录成功，正在进入系统..." });
        return;
      }
      await onResetPassword(username, resetCode, newPassword);
      setFeedback({ type: "success", text: "密码重置成功，请使用新密码登录。" });
      setMode("login");
      setPassword("");
      setNewPassword("");
      setResetCode("");
    } catch (error: unknown) {
      const fallback = "操作失败，请检查输入后重试。";
      const message = axios.isAxiosError(error) ? error.response?.data?.detail ?? fallback : fallback;
      setFeedback({ type: "error", text: message });
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center p-8">
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
        <Card className="w-[500px] p-7">
          <CardTitle>
            {mode === "login" ? "账号登录" : mode === "register" ? "邀请码注册" : "重置密码"}
          </CardTitle>
          <CardDescription className="mt-1">
            注册仅支持邀请码；忘记密码请联系管理员获取重置验证码。
          </CardDescription>
          <div className="mt-5 space-y-4">
            <div>
              <Label>用户名</Label>
              <Input value={username} onChange={(e) => setUsername(e.target.value)} type="text" placeholder="例如：admin 或 test_user" />
            </div>

            {mode === "login" || mode === "register" ? (
              <div>
                <Label>密码</Label>
                <Input value={password} onChange={(e) => setPassword(e.target.value)} type="password" />
              </div>
            ) : null}

            {mode === "register" ? (
              <div>
                <Label>邀请码</Label>
                <Input value={inviteCode} onChange={(e) => setInviteCode(e.target.value)} type="text" placeholder="输入管理员发放的邀请码" />
              </div>
            ) : null}

            {mode === "reset" ? (
              <>
                <div>
                  <Label>重置验证码</Label>
                  <Input value={resetCode} onChange={(e) => setResetCode(e.target.value)} type="text" placeholder="输入管理员给你的验证码" />
                </div>
                <div>
                  <Label>新密码</Label>
                  <Input value={newPassword} onChange={(e) => setNewPassword(e.target.value)} type="password" />
                </div>
              </>
            ) : null}

            <Button className="w-full" disabled={isLoading || !canSubmit} onClick={handleSubmit}>
              {isLoading ? "处理中..." : mode === "login" ? "登录" : mode === "register" ? "注册并登录" : "确认重置"}
            </Button>
            {feedback ? (
              <p className={`text-sm ${feedback.type === "success" ? "text-emerald-600" : "text-rose-600"}`}>
                {feedback.text}
              </p>
            ) : null}
            <div className="grid grid-cols-3 gap-2">
              <Button variant={mode === "login" ? "default" : "ghost"} onClick={() => setMode("login")}>
                登录
              </Button>
              <Button variant={mode === "register" ? "default" : "ghost"} onClick={() => setMode("register")}>
                注册
              </Button>
              <Button variant={mode === "reset" ? "default" : "ghost"} onClick={() => setMode("reset")}>
                忘记密码
              </Button>
            </div>
          </div>
        </Card>
      </motion.div>
    </div>
  );
}
