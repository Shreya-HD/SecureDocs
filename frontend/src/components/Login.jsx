
import { useEffect, useState } from "react";
import api from "../api";
import {
  ShieldCheck,
  Lock,
  Mail,
  Fingerprint,
  ArrowRight,
  FileCheck2,
} from "lucide-react";

function Login({ onLogin, onRegister, sessionMessage = "" }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [forgotMode, setForgotMode] = useState(false);
  const [resetCodeSent, setResetCodeSent] = useState(false);
  const [resetCode, setResetCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [success, setSuccess] = useState("");
  const [loginOtpStep, setLoginOtpStep] = useState(false);
  const [loginChallengeToken, setLoginChallengeToken] = useState("");
  const [loginOtp, setLoginOtp] = useState("");
  const [loginResendSeconds, setLoginResendSeconds] = useState(60);
  const [resendingLoginOtp, setResendingLoginOtp] = useState(false);

  useEffect(() => {
    if (!loginOtpStep || loginResendSeconds <= 0) return undefined;

    const timer = setTimeout(() => {
      setLoginResendSeconds((previous) => Math.max(0, previous - 1));
    }, 1000);

    return () => clearTimeout(timer);
  }, [loginOtpStep, loginResendSeconds]);

  async function handleLogin(e) {
    e.preventDefault();
    setError("");
    setSuccess("");
    setLoading(true);
    localStorage.removeItem("access_token");

    try {
      const response = await api.post("/auth/login", {
        email,
        password,
      });

      setLoginChallengeToken(response.data.challenge_token);
      setLoginOtp("");
      setLoginResendSeconds(response.data.resend_after_seconds || 60);
      setLoginOtpStep(true);
      setPassword("");
      setSuccess(response.data.message || "Enter the sign-in code sent to your email.");
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to connect to the server."
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleVerifyLoginOtp(event) {
    event.preventDefault();
    setError("");
    setSuccess("");
    setLoading(true);

    try {
      const response = await api.post("/auth/login/verify-otp", {
        challenge_token: loginChallengeToken,
        code: loginOtp,
      });

      localStorage.setItem("access_token", response.data.access_token);
      const profileResponse = await api.get("/profile");
      onLogin(profileResponse.data.user);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to verify the sign-in code. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleResendLoginOtp() {
    setError("");
    setSuccess("");
    setResendingLoginOtp(true);
    try {
      const response = await api.post("/auth/login/resend-otp", {
        challenge_token: loginChallengeToken,
      });
      setLoginChallengeToken(response.data.challenge_token);
      setLoginOtp("");
      setLoginResendSeconds(response.data.resend_after_seconds || 60);
      setSuccess(response.data.message || "A new sign-in code has been sent.");
    } catch (err) {
      const retryAfter = Number(err.response?.headers?.["retry-after"]);
      if (err.response?.status === 429 && Number.isFinite(retryAfter)) {
        setLoginResendSeconds(retryAfter);
      }
      setError(
        err.response?.data?.detail ||
          "Unable to resend the sign-in code. Please try again."
      );
    } finally {
      setResendingLoginOtp(false);
    }
  }

  function returnToPasswordEntry() {
    setLoginOtpStep(false);
    setLoginChallengeToken("");
    setLoginOtp("");
    setLoginResendSeconds(60);
    setError("");
    setSuccess("");
  }

  async function handleForgotPassword(event) {
    event.preventDefault();
    setError("");
    setSuccess("");
    setLoading(true);
    try {
      await api.post("/auth/forgot-password", { email });
      setResetCodeSent(true);
      setSuccess(
        "If an active account exists for that email, a reset code has been sent. Check your inbox."
      );
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to request a reset code. Please try again later."
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleResetPassword(event) {
    event.preventDefault();
    setError("");
    setSuccess("");
    if (newPassword !== confirmPassword) {
      setError("New password and confirmation do not match.");
      return;
    }
    setLoading(true);
    try {
      const response = await api.post("/auth/reset-password", {
        email,
        code: resetCode,
        new_password: newPassword,
      });
      setSuccess(response.data.message || "Password reset successfully.");
      setForgotMode(false);
      setResetCodeSent(false);
      setResetCode("");
      setNewPassword("");
      setConfirmPassword("");
      setPassword("");
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to reset your password.");
    } finally {
      setLoading(false);
    }
  }

  function exitForgotPassword() {
    setForgotMode(false);
    setResetCodeSent(false);
    setResetCode("");
    setNewPassword("");
    setConfirmPassword("");
    setError("");
    setSuccess("");
  }

  return (
    <div className="min-h-screen bg-[#F1F5FB] flex items-center justify-center p-4 sm:p-8">
      <div className="w-full max-w-5xl bg-white rounded-3xl shadow-xl overflow-hidden grid md:grid-cols-2">

        <div className="bg-gradient-to-br from-[#E2EFFB] via-[#E8F3F1] to-[#F1EAF7] p-8 sm:p-12 flex flex-col justify-between min-h-[300px] md:min-h-[620px]">
          <div>
            <div className="flex items-center gap-3">
              <div className="bg-white p-3 rounded-2xl shadow-sm">
                <ShieldCheck size={30} className="text-[#527DA8]" />
              </div>
              <span className="text-xl font-bold text-[#344B65]">
                SecureDocs
              </span>
            </div>

            <div className="mt-12 md:mt-20">
              <p className="text-sm font-semibold tracking-widest text-[#638A91] uppercase">
                Digital Evidence Protection
              </p>

              <h1 className="text-3xl sm:text-4xl font-bold text-[#344B65] leading-tight mt-4">
                Secure.
                <br />
                Manage.
                <br />
                Preserve.
              </h1>

              <p className="text-[#667B8D] mt-5 leading-relaxed max-w-sm">
                A centralized platform for managing,
                protecting and tracking digital evidence
                throughout its lifecycle.
              </p>
            </div>
          </div>

          <div className="hidden md:grid grid-cols-2 gap-4 mt-10">
            <div className="bg-white/70 backdrop-blur-sm p-4 rounded-2xl">
              <Fingerprint className="text-[#658C9C] mb-3" size={25} />
              <p className="text-sm font-semibold text-[#40596E]">
                Secure Access
              </p>
              <p className="text-xs text-[#81919D] mt-1">
                Authorized personnel
              </p>
            </div>

            <div className="bg-white/70 backdrop-blur-sm p-4 rounded-2xl">
              <FileCheck2 className="text-[#7A8DAB] mb-3" size={25} />
              <p className="text-sm font-semibold text-[#40596E]">
                Evidence Integrity
              </p>
              <p className="text-xs text-[#81919D] mt-1">
                Traceable records
              </p>
            </div>
          </div>

          <p className="hidden md:block text-xs text-[#8495A2] mt-8">
            Secure Digital Evidence Management System
          </p>
        </div>

        <div className="p-8 sm:p-12 flex flex-col justify-center">
          <div className="mb-8">
            <div className="inline-flex items-center gap-2 bg-[#EAF4F0] text-[#548675] px-3 py-2 rounded-full text-xs font-semibold">
              <ShieldCheck size={15} />
              AUTHORIZED ACCESS
            </div>

            <h2 className="text-3xl font-bold text-[#354B61] mt-6">
              {forgotMode
                ? "Reset your password"
                : loginOtpStep
                  ? "Verify your email"
                  : "Welcome back"}
            </h2>

            <p className="text-[#8493A1] text-sm mt-2">
              {forgotMode
                ? "Request a one-time code, then choose a new password."
                : loginOtpStep
                  ? `Enter the six-digit sign-in code sent to ${email}.`
                  : "Sign in to access your SecureDocs workspace."}
            </p>
          </div>

          {sessionMessage && (
            <p role="status" className="mb-5 rounded-xl border border-[#bfe0d8] bg-[#e1f2ef] p-3 text-sm text-[#065f63]">
              {sessionMessage}
            </p>
          )}

          {forgotMode ? (
            <form
              onSubmit={resetCodeSent ? handleResetPassword : handleForgotPassword}
              className="space-y-5"
            >
            <div>
              <label className="text-sm font-medium text-[#536779] block mb-2">
                Email Address
              </label>

              <div className="relative">
                <Mail
                  size={18}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-[#91A5B5]"
                />

                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  readOnly={resetCodeSent}
                  placeholder="Enter your email"
                  className="w-full bg-[#F7F9FC] border border-[#DFE7EF] rounded-xl py-3.5 pl-11 pr-4 text-[#40566A] placeholder:text-[#A6B3BF] outline-none focus:border-[#8CB6C6] focus:ring-2 focus:ring-[#DDEEF1] transition"
                />
              </div>
            </div>

            {resetCodeSent && (
              <>
                <div>
                  <label className="text-sm font-medium text-[#536779] block mb-2">
                    Six-digit reset code
                  </label>
                  <input
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    pattern="[0-9]{6}"
                    maxLength={6}
                    required
                    value={resetCode}
                    onChange={(e) => setResetCode(e.target.value)}
                    className="w-full bg-[#F7F9FC] border border-[#DFE7EF] rounded-xl py-3.5 px-4 text-[#40566A] outline-none focus:border-[#8CB6C6]"
                  />
                </div>
                <div>
                  <label className="text-sm font-medium text-[#536779] block mb-2">
                    New password
                  </label>
                  <input
                    type="password"
                    autoComplete="new-password"
                    minLength={12}
                    maxLength={128}
                    required
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="At least 12 characters"
                    className="w-full bg-[#F7F9FC] border border-[#DFE7EF] rounded-xl py-3.5 px-4 text-[#40566A] outline-none focus:border-[#8CB6C6]"
                  />
                </div>
                <div>
                  <label className="text-sm font-medium text-[#536779] block mb-2">
                    Confirm new password
                  </label>
                  <input
                    type="password"
                    autoComplete="new-password"
                    minLength={12}
                    maxLength={128}
                    required
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="w-full bg-[#F7F9FC] border border-[#DFE7EF] rounded-xl py-3.5 px-4 text-[#40566A] outline-none focus:border-[#8CB6C6]"
                  />
                </div>
                <p className="text-xs text-[#8493A1]">
                  Use uppercase and lowercase letters, a number, and a special character.
                </p>
              </>
            )}

            {error && (
              <div className="bg-[#FCECEC] border border-[#F3D0D0] text-[#B75D5D] text-sm rounded-xl p-3">
                {error}
              </div>
            )}
            {success && (
              <div className="bg-[#EAF4F0] border border-[#CBE5D8] text-[#548675] text-sm rounded-xl p-3">
                {success}
              </div>
            )}
            <button
              type="submit"
              disabled={loading}
              className="w-full bg-[#789EAE] hover:bg-[#668D9E] disabled:opacity-50 text-white rounded-xl py-3.5 font-semibold flex items-center justify-center gap-2 transition shadow-sm"
            >
              {loading
                ? "Please wait..."
                : resetCodeSent
                  ? "Reset Password"
                  : "Send Reset Code"}
            </button>
            {resetCodeSent && (
              <button
                type="button"
                onClick={handleForgotPassword}
                disabled={loading}
                className="w-full text-[#628E9F] font-semibold text-sm hover:text-[#456F81] disabled:opacity-50"
              >
                Resend code
              </button>
            )}
            <button
              type="button"
              onClick={exitForgotPassword}
              className="w-full text-[#628E9F] font-semibold text-sm hover:text-[#456F81]"
            >
              Back to sign in
            </button>
            </form>
          ) : loginOtpStep ? (
            <form onSubmit={handleVerifyLoginOtp} className="space-y-5">
              <div>
                <label className="text-sm font-medium text-[#536779] block mb-2">
                  Six-digit sign-in code
                </label>
                <input
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  required
                  value={loginOtp}
                  onChange={(event) =>
                    setLoginOtp(event.target.value.replace(/\D/g, "").slice(0, 6))
                  }
                  placeholder="000000"
                  className="w-full bg-[#F7F9FC] border border-[#DFE7EF] rounded-xl py-4 px-4 text-center text-2xl tracking-[0.5em] font-bold text-[#40566A] outline-none focus:border-[#8CB6C6]"
                />
              </div>

              {error && (
                <div className="bg-[#FCECEC] border border-[#F3D0D0] text-[#B75D5D] text-sm rounded-xl p-3">
                  {error}
                </div>
              )}
              {success && (
                <div className="bg-[#EAF4F0] border border-[#CBE5D8] text-[#548675] text-sm rounded-xl p-3">
                  {success}
                </div>
              )}

              <button
                type="submit"
                disabled={loading || loginOtp.length !== 6}
                className="w-full bg-[#789EAE] hover:bg-[#668D9E] disabled:opacity-50 text-white rounded-xl py-3.5 font-semibold flex items-center justify-center gap-2 transition shadow-sm"
              >
                {loading ? "Verifying..." : "Verify and Sign In"}
                {!loading && <ArrowRight size={18} />}
              </button>

              {loginResendSeconds > 0 ? (
                <p className="text-center text-sm text-[#8998A5]">
                  Resend available in {loginResendSeconds}s
                </p>
              ) : (
                <button
                  type="button"
                  onClick={handleResendLoginOtp}
                  disabled={resendingLoginOtp}
                  className="w-full text-[#628E9F] font-semibold text-sm hover:text-[#456F81] disabled:opacity-50"
                >
                  {resendingLoginOtp ? "Sending..." : "Resend sign-in code"}
                </button>
              )}
              <button
                type="button"
                onClick={returnToPasswordEntry}
                className="w-full text-[#628E9F] font-semibold text-sm hover:text-[#456F81]"
              >
                Back to sign in
              </button>
            </form>
          ) : (
          <form onSubmit={handleLogin} className="space-y-5">
            <div>
              <label className="text-sm font-medium text-[#536779] block mb-2">
                Email Address
              </label>

              <div className="relative">
                <Mail
                  size={18}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-[#91A5B5]"
                />

                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Enter your email"
                  className="w-full bg-[#F7F9FC] border border-[#DFE7EF] rounded-xl py-3.5 pl-11 pr-4 text-[#40566A] placeholder:text-[#A6B3BF] outline-none focus:border-[#8CB6C6] focus:ring-2 focus:ring-[#DDEEF1] transition"
                />
              </div>
            </div>

            <div>
              <label className="text-sm font-medium text-[#536779] block mb-2">
                Password
              </label>

              <div className="relative">
                <Lock
                  size={18}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-[#91A5B5]"
                />

                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full bg-[#F7F9FC] border border-[#DFE7EF] rounded-xl py-3.5 pl-11 pr-4 text-[#40566A] placeholder:text-[#A6B3BF] outline-none focus:border-[#8CB6C6] focus:ring-2 focus:ring-[#DDEEF1] transition"
                />
              </div>
            </div>

            {error && (
              <div className="bg-[#FCECEC] border border-[#F3D0D0] text-[#B75D5D] text-sm rounded-xl p-3">
                {error}
              </div>
            )}
            {success && (
              <div className="bg-[#EAF4F0] border border-[#CBE5D8] text-[#548675] text-sm rounded-xl p-3">
                {success}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-[#789EAE] hover:bg-[#668D9E] disabled:opacity-50 text-white rounded-xl py-3.5 font-semibold flex items-center justify-center gap-2 transition shadow-sm"
            >
              {loading ? "Signing in..." : "Sign In"}
              {!loading && <ArrowRight size={18} />}
            </button>

            <button
              type="button"
              onClick={() => {
                setForgotMode(true);
                setError("");
                setSuccess("");
              }}
              className="w-full text-[#628E9F] font-semibold text-sm hover:text-[#456F81]"
            >
              Forgot Password?
            </button>
          </form>
          )}

          <div className="mt-8 text-center">
            <p className="text-sm text-[#8998A5]">
              Don't have an account?
            </p>

            <button
              type="button"
              onClick={onRegister}
              className="text-[#628E9F] font-semibold text-sm mt-2 hover:text-[#456F81] transition"
            >
              Create an account
            </button>
          </div>

          <p className="text-xs text-center text-[#A0ADB8] mt-10">
            Secure access for authorized personnel only.
          </p>
        </div>
      </div>
    </div>
  );
}

export default Login;
