
import { useState } from "react";
import api from "../api";
import {
  ShieldCheck,
  Lock,
  Mail,
  Fingerprint,
  ArrowRight,
  FileCheck2,
} from "lucide-react";

function Login({ onLogin, onRegister }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleLogin(e) {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      const response = await api.post("/login", {
        email,
        password,
      });

      localStorage.setItem(
        "access_token",
        response.data.access_token
      );

      const profileResponse = await api.get("/profile");

      onLogin(profileResponse.data.user);
    } catch (err) {
      localStorage.removeItem("access_token");

      setError(
        err.response?.data?.detail ||
          "Unable to connect to the server."
      );
    } finally {
      setLoading(false);
    }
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
              Welcome back
            </h2>

            <p className="text-[#8493A1] text-sm mt-2">
              Sign in to access your SecureDocs workspace.
            </p>
          </div>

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

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-[#789EAE] hover:bg-[#668D9E] disabled:opacity-50 text-white rounded-xl py-3.5 font-semibold flex items-center justify-center gap-2 transition shadow-sm"
            >
              {loading ? "Signing in..." : "Sign In"}
              {!loading && <ArrowRight size={18} />}
            </button>
          </form>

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
