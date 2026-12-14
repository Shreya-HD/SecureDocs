
import { useEffect, useState } from "react";
import api from "../api";
import {
  ShieldCheck,
  User,
  Mail,
  Lock,
  Building2,
  Briefcase,
  ArrowRight,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Fingerprint,
  FileCheck2,
} from "lucide-react";

function MessageBox({ children, type = "error" }) {
  const isSuccess = type === "success";

  return (
    <div
      className={`${
        isSuccess
          ? "bg-[#EAF6EF] border-[#CDE8D7] text-[#548F70]"
          : "bg-[#FCECEC] border-[#F3D0D0] text-[#B75D5D]"
      } border text-sm rounded-xl p-3 flex items-start gap-2`}
    >
      {isSuccess ? (
        <CheckCircle2 size={17} className="shrink-0 mt-0.5" />
      ) : (
        <AlertCircle size={17} className="shrink-0 mt-0.5" />
      )}
      <span>{children}</span>
    </div>
  );
}

function Registration({ onBackToLogin }) {
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    employee_id: "",
    proof_reference: "",
    password: "",
    confirmPassword: "",
    requested_role_slug: "",
    requested_department_id: "",
  });

  const [roles, setRoles] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [stage, setStage] = useState("registration");
  const [verificationEmail, setVerificationEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [verifying, setVerifying] = useState(false);
  const [resending, setResending] = useState(false);
  const [resendSeconds, setResendSeconds] = useState(60);

  useEffect(() => {
    async function loadOptions() {
      try {
        const response = await api.get("/registration/options");
        setRoles(response.data.roles || []);
        setDepartments(response.data.departments || []);
      } catch (err) {
        setError(
          err.response?.data?.detail ||
            "Unable to load registration options. Please try again."
        );
      } finally {
        setLoadingOptions(false);
      }
    }

    loadOptions();
  }, []);

  useEffect(() => {
    if (stage !== "verification" || resendSeconds <= 0) return;

    const timer = setTimeout(() => {
      setResendSeconds((previous) => Math.max(0, previous - 1));
    }, 1000);

    return () => clearTimeout(timer);
  }, [stage, resendSeconds]);

  function handleChange(e) {
    const { name, value } = e.target;

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }));
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSuccess("");

    if (form.password !== form.confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    if (form.password.length < 8) {
      setError("Password must contain at least 8 characters.");
      return;
    }

    if (!form.requested_role_slug || !form.requested_department_id) {
      setError("Please select both a role and a department.");
      return;
    }

    setLoading(true);

    try {
      const email = form.email.trim().toLowerCase();

      const response = await api.post("/registration/submit", {
        full_name: form.full_name.trim(),
        email,
        employee_id: form.employee_id.trim(),
        proof_reference: form.proof_reference.trim() || null,
        password: form.password,
        requested_role_slug: form.requested_role_slug,
        requested_department_id: form.requested_department_id,
      });

      setVerificationEmail(response.data.email || email);
      setOtp("");
      setResendSeconds(
        response.data.verification?.resend_after_seconds || 60
      );
      setStage("verification");

      if (response.data.email_delivery === "failed") {
        setError(
          "Your registration was saved, but the email could not be sent. Please use Resend Code when available."
        );
      } else {
        setSuccess(
          response.data.message ||
            "Registration submitted. Please verify your email."
        );
      }

      setForm({
        full_name: "",
        email: "",
        employee_id: "",
        proof_reference: "",
        password: "",
        confirmPassword: "",
        requested_role_slug: "",
        requested_department_id: "",
      });
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Registration failed. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleVerify(e) {
    e.preventDefault();
    setError("");
    setSuccess("");

    if (!/^\d{6}$/.test(otp)) {
      setError("Please enter a valid six-digit verification code.");
      return;
    }

    setVerifying(true);

    try {
      const response = await api.post("/registration/verify-email", {
        email: verificationEmail,
        code: otp,
      });

      if (response.data.email_verified) {
        setStage("complete");
        setSuccess(
          response.data.message ||
            "Your email address has been verified successfully."
        );
      }
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Email verification failed. Please check your code."
      );
    } finally {
      setVerifying(false);
    }
  }

  async function handleResend() {
    setError("");
    setSuccess("");
    setResending(true);

    try {
      const response = await api.post("/registration/resend-code", {
        email: verificationEmail,
      });

      setSuccess(
        response.data.message ||
          "If your registration is eligible, a new verification code will be sent."
      );

      setResendSeconds(
        response.data.verification?.resend_after_seconds || 60
      );
      setOtp("");
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to resend the verification code. Please try again."
      );

      if (err.response?.status === 429) {
        const retryAfter = Number(err.response.headers?.["retry-after"]);
        setResendSeconds(
          Number.isFinite(retryAfter) && retryAfter > 0 ? retryAfter : 60
        );
      }
    } finally {
      setResending(false);
    }
  }

  const inputClass =
    "w-full bg-[#F7F9FC] border border-[#DFE7EF] rounded-xl py-3.5 pl-11 pr-4 text-[#40566A] placeholder:text-[#A6B3BF] outline-none focus:border-[#8CB6C6] focus:ring-2 focus:ring-[#DDEEF1] transition";

  const labelClass = "text-sm font-medium text-[#536779] block mb-2";

  return (
    <div className="min-h-screen bg-[#F1F5FB] flex items-center justify-center p-4 sm:p-8">
      <div className="w-full max-w-5xl bg-white rounded-3xl shadow-xl overflow-hidden grid md:grid-cols-2">

        {/* Left decorative panel */}
        <div className="bg-gradient-to-br from-[#E2EFFB] via-[#E8F3F1] to-[#F1EAF7] p-8 sm:p-12 flex flex-col justify-between">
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
                Join SecureDocs
              </p>

              <h1 className="text-3xl sm:text-4xl font-bold text-[#344B65] leading-tight mt-4">
                Secure
                <br />
                Evidence.
                <br />
                Trusted Access.
              </h1>

              <p className="text-[#667B8D] mt-5 leading-relaxed max-w-sm">
                Request authorized access to a centralized digital evidence
                management platform.
              </p>
            </div>
          </div>

          <div className="hidden md:block bg-white/70 p-5 rounded-2xl mt-10">
            <div className="flex items-center gap-3">
              <CheckCircle2 className="text-[#6A9B88]" size={25} />

              <div>
                <p className="text-sm font-semibold text-[#40596E]">
                  Controlled Registration
                </p>

                <p className="text-xs text-[#81919D] mt-1">
                  Email verification and administrator approval are required.
                </p>
              </div>
            </div>
          </div>

          <p className="hidden md:block text-xs text-[#8495A2] mt-8">
            Secure Digital Evidence Management System
          </p>
        </div>

        {/* Right panel */}
        <div className="p-8 sm:p-10">
          <div className="mb-7">
            <div className="inline-flex items-center gap-2 bg-[#EAF4F0] text-[#548675] px-3 py-2 rounded-full text-xs font-semibold">
              <ShieldCheck size={15} />
              {stage === "registration"
                ? "ACCOUNT REQUEST"
                : stage === "verification"
                ? "EMAIL VERIFICATION"
                : "VERIFICATION COMPLETE"}
            </div>

            <h2 className="text-3xl font-bold text-[#354B61] mt-5">
              {stage === "registration"
                ? "Create Account"
                : stage === "verification"
                ? "Verify Your Email"
                : "Email Verified!"}
            </h2>

            <p className="text-[#8493A1] text-sm mt-2">
              {stage === "registration"
                ? "Enter your details to request system access."
                : stage === "verification"
                ? "Enter the six-digit code sent to your email address."
                : "Your registration request is awaiting administrator approval."}
            </p>
          </div>

          {(error || success) && (
            <div className="mb-5">
              {error && <MessageBox>{error}</MessageBox>}
              {success && (
                <MessageBox type="success">{success}</MessageBox>
              )}
            </div>
          )}

          {/* STAGE 1: REGISTRATION */}
          {stage === "registration" && (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className={labelClass}>Full Name</label>
                <div className="relative">
                  <User
                    size={18}
                    className="absolute left-4 top-1/2 -translate-y-1/2 text-[#91A5B5]"
                  />
                  <input
                    type="text"
                    name="full_name"
                    required
                    minLength={2}
                    maxLength={100}
                    value={form.full_name}
                    onChange={handleChange}
                    placeholder="Enter your full name"
                    className={inputClass}
                  />
                </div>
              </div>

              <div>
                <label className={labelClass}>Email Address</label>
                <div className="relative">
                  <Mail
                    size={18}
                    className="absolute left-4 top-1/2 -translate-y-1/2 text-[#91A5B5]"
                  />
                  <input
                    type="email"
                    name="email"
                    required
                    value={form.email}
                    onChange={handleChange}
                    placeholder="Enter your email"
                    className={inputClass}
                  />
                </div>
              </div>

              <div>
                <label className={labelClass}>Employee ID</label>
                <div className="relative">
                  <Fingerprint
                    size={18}
                    className="absolute left-4 top-1/2 -translate-y-1/2 text-[#91A5B5]"
                  />
                  <input
                    type="text"
                    name="employee_id"
                    required
                    minLength={2}
                    maxLength={64}
                    value={form.employee_id}
                    onChange={handleChange}
                    placeholder="Enter your employee ID"
                    className={inputClass}
                  />
                </div>
                <p className="mt-1 text-xs text-[#91A0AC]">
                  Use 2-64 letters, numbers, periods, underscores, slashes, or hyphens.
                </p>
              </div>

              <div>
                <label className={labelClass}>
                  Proof Reference <span className="font-normal text-slate-400">(optional)</span>
                </label>
                <div className="relative">
                  <FileCheck2
                    size={18}
                    className="absolute left-4 top-4 text-[#91A5B5]"
                  />
                  <textarea
                    name="proof_reference"
                    maxLength={500}
                    value={form.proof_reference}
                    onChange={handleChange}
                    placeholder="Add a document reference or short verification note"
                    rows={2}
                    className={`${inputClass} resize-y`}
                  />
                </div>
              </div>

              <div>
                <label className={labelClass}>Password</label>
                <div className="relative">
                  <Lock
                    size={18}
                    className="absolute left-4 top-1/2 -translate-y-1/2 text-[#91A5B5]"
                  />
                  <input
                    type="password"
                    name="password"
                    required
                    minLength={8}
                    maxLength={128}
                    value={form.password}
                    onChange={handleChange}
                    placeholder="Create a password"
                    className={inputClass}
                  />
                </div>
              </div>

              <div>
                <label className={labelClass}>Confirm Password</label>
                <div className="relative">
                  <Lock
                    size={18}
                    className="absolute left-4 top-1/2 -translate-y-1/2 text-[#91A5B5]"
                  />
                  <input
                    type="password"
                    name="confirmPassword"
                    required
                    value={form.confirmPassword}
                    onChange={handleChange}
                    placeholder="Re-enter your password"
                    className={inputClass}
                  />
                </div>
              </div>

              <div>
                <label className={labelClass}>Requested Role</label>
                <div className="relative">
                  <Briefcase
                    size={18}
                    className="absolute left-4 top-1/2 -translate-y-1/2 text-[#91A5B5] pointer-events-none"
                  />
                  <select
                    name="requested_role_slug"
                    required
                    value={form.requested_role_slug}
                    onChange={handleChange}
                    disabled={loadingOptions}
                    className={`${inputClass} appearance-none`}
                  >
                    <option value="">
                      {loadingOptions ? "Loading roles..." : "Select your role"}
                    </option>
                    {roles.map((role) => (
                      <option key={role.slug} value={role.slug}>
                        {role.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className={labelClass}>Requested Department</label>
                <div className="relative">
                  <Building2
                    size={18}
                    className="absolute left-4 top-1/2 -translate-y-1/2 text-[#91A5B5] pointer-events-none"
                  />
                  <select
                    name="requested_department_id"
                    required
                    value={form.requested_department_id}
                    onChange={handleChange}
                    disabled={loadingOptions}
                    className={`${inputClass} appearance-none`}
                  >
                    <option value="">
                      {loadingOptions
                        ? "Loading departments..."
                        : "Select your department"}
                    </option>
                    {departments.map((department) => (
                      <option
                        key={department.department_id}
                        value={department.department_id}
                      >
                        {department.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <button
                type="submit"
                disabled={
                  loading ||
                  loadingOptions ||
                  roles.length === 0 ||
                  departments.length === 0
                }
                className="w-full bg-[#789EAE] hover:bg-[#668D9E] disabled:opacity-50 text-white rounded-xl py-3.5 font-semibold flex items-center justify-center gap-2 transition shadow-sm"
              >
                {loading ? "Submitting..." : "Submit Registration"}
                {!loading && <ArrowRight size={18} />}
              </button>
            </form>
          )}

          {/* STAGE 2: EMAIL VERIFICATION */}
          {stage === "verification" && (
            <form onSubmit={handleVerify} className="space-y-5">
              <div className="bg-[#F3F7FA] rounded-xl p-4">
                <div className="flex items-center gap-2 text-[#668A9B]">
                  <Mail size={19} />
                  <span className="text-sm font-semibold">
                    Verification email
                  </span>
                </div>

                <p className="text-sm text-[#536779] mt-2 break-all">
                  {verificationEmail}
                </p>
              </div>

              <div>
                <label className={labelClass}>Six-Digit Verification Code</label>

                <input
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  required
                  value={otp}
                  onChange={(e) =>
                    setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))
                  }
                  placeholder="000000"
                  className="w-full bg-[#F7F9FC] border border-[#DFE7EF] rounded-xl py-4 px-4 text-center text-2xl tracking-[0.5em] font-bold text-[#40566A] placeholder:text-[#C2CDD6] outline-none focus:border-[#8CB6C6] focus:ring-2 focus:ring-[#DDEEF1] transition"
                />

                <p className="text-xs text-[#91A0AC] mt-2">
                  Your verification code expires after five minutes.
                </p>
              </div>

              <button
                type="submit"
                disabled={verifying || otp.length !== 6}
                className="w-full bg-[#789EAE] hover:bg-[#668D9E] disabled:opacity-50 text-white rounded-xl py-3.5 font-semibold flex items-center justify-center gap-2 transition shadow-sm"
              >
                {verifying ? "Verifying..." : "Verify Email"}
                {!verifying && <ArrowRight size={18} />}
              </button>

              <div className="text-center pt-2">
                {resendSeconds > 0 ? (
                  <p className="text-sm text-[#8998A5]">
                    Resend available in{" "}
                    <span className="font-semibold text-[#628E9F]">
                      {resendSeconds}s
                    </span>
                  </p>
                ) : (
                  <button
                    type="button"
                    onClick={handleResend}
                    disabled={resending}
                    className="inline-flex items-center gap-2 text-sm text-[#628E9F] font-semibold hover:text-[#456F81] disabled:opacity-50"
                  >
                    <RefreshCw size={15} />
                    {resending ? "Sending..." : "Resend Verification Code"}
                  </button>
                )}
              </div>
            </form>
          )}

          {/* STAGE 3: COMPLETION */}
          {stage === "complete" && (
            <div className="bg-[#EAF6EF] border border-[#CDE8D7] rounded-2xl p-6">
              <CheckCircle2 size={45} className="text-[#548F70] mb-4" />

              <h3 className="text-xl font-bold text-[#3F7157]">
                Email Verified Successfully!
              </h3>

              <p className="text-sm text-[#648472] mt-3 leading-relaxed">
                {success}
              </p>

              <p className="text-sm text-[#648472] mt-3">
                Your registration request is now awaiting Super Administrator
                approval. Email verification does not activate your account.
              </p>

              <button
                type="button"
                onClick={onBackToLogin}
                className="mt-6 w-full bg-[#789EAE] hover:bg-[#668D9E] text-white rounded-xl py-3 font-semibold transition"
              >
                Back to Sign In
              </button>
            </div>
          )}

          {stage !== "complete" && (
            <div className="mt-6 text-center">
              <p className="text-sm text-[#8998A5]">
                Already have an account?
              </p>

              <button
                type="button"
                onClick={onBackToLogin}
                className="text-[#628E9F] font-semibold text-sm mt-2 hover:text-[#456F81] transition"
              >
                Back to Sign In
              </button>
            </div>
          )}

          <p className="text-xs text-center text-[#A0ADB8] mt-7">
            All registration requests are subject to Super Administrator
            approval.
          </p>
        </div>
      </div>
    </div>
  );
}

export default Registration;
