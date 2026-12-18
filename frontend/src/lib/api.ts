import axios, { AxiosError } from "axios";

export interface ApiErrorBody {
  detail?: string | { msg: string; loc: (string | number)[] }[];
  code?: string;
  distance_m?: number | null;
  similarity?: number | null;
  results?: { angle: string; status: string; reason: string | null }[];
}

export const apiBase = `${import.meta.env.BASE_URL}api`;

export const api = axios.create({
  baseURL: apiBase,
  timeout: 45000,
  // The session is an httpOnly cookie; this header is the CSRF check.
  headers: { "X-Requested-With": "XMLHttpRequest" },
});

let onSessionEnd: () => void = () => {};
export const setSessionEndHandler = (handler: () => void) => {
  onSessionEnd = handler;
};

api.interceptors.response.use(undefined, (error: AxiosError<ApiErrorBody>) => {
  const code = error.response?.data?.code;
  if (error.response?.status === 401 && code !== "BAD_CREDENTIALS" && !error.config?.url?.startsWith("/auth/")) onSessionEnd();
  return Promise.reject(error);
});

export const errorBody = (error: unknown): ApiErrorBody =>
  (axios.isAxiosError(error) && (error.response?.data as ApiErrorBody)) || {};

export function errorMessage(error: unknown): string {
  const { detail } = errorBody(error);
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) return `${detail[0].loc.at(-1)}: ${detail[0].msg}`;
  if (axios.isAxiosError(error) && !error.response) return "Cannot reach the server. Check your connection.";
  return "Something went wrong. Please try again.";
}

export const get = async <T>(url: string, params?: object) => (await api.get<T>(url, { params })).data;
