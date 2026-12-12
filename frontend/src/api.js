import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://127.0.0.1:8000",
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");

  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }

  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status;
    const requestUrl = error.config?.url || "";

    // Handle expired/invalid sessions only. A login attempt that
    // returns 401 (wrong credentials) must not trigger a logout,
    // and 403 or network errors must never force a redirect.
    const isLoginRequest = requestUrl.includes("/login");
    const hasSession = Boolean(localStorage.getItem("access_token"));

    if (status === 401 && hasSession && !isLoginRequest) {
      localStorage.removeItem("access_token");

      window.dispatchEvent(
        new CustomEvent("sdems:session-expired")
      );
    }

    return Promise.reject(error);
  }
);

export default api;
