import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AxiosError, type AxiosResponse } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RequireRole } from "@/App";
import { memberSchema } from "@/components/MemberDialogs";
import { api } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import type { Member } from "@/lib/types";
import { policySchema } from "@/pages/admin/Settings";
import { Login } from "@/pages/Auth";
import MarkAttendance from "@/pages/portal/MarkAttendance";

const student = { id: 2, code: "S001", name: "Priya Sharma", role: "STUDENT", must_change_password: false } as Member;
const ok = (data: unknown) => Promise.resolve({ data } as AxiosResponse);
const fail = (status: number, data: object) =>
  Promise.reject(new AxiosError("x", "ERR", undefined, undefined, { status, data } as AxiosResponse));

let me: Member | null;
let marked: () => Promise<AxiosResponse>;
let sent: FormData | undefined;

beforeEach(() => {
  me = null;
  sent = undefined;
  vi.spyOn(api, "get").mockImplementation(((url: string) => {
    if (url === "/auth/me") return me ? ok(me) : fail(401, {});
    if (url === "/attendance/today") return ok({ status: "PENDING", record: null, opens_at: "07:00", late_after: "09:15", closes_at: "18:00" });
    if (url === "/location") return ok({ is_enabled: true });
    if (url === "/location/validate") return ok({ ok: true, distance_m: 42, message: "Location verified." });
    return fail(404, {});
  }) as typeof api.get);
  vi.spyOn(api, "post").mockImplementation(((url: string, body: FormData) => {
    if (url === "/auth/login") return fail(401, { detail: "Incorrect ID/email or password.", code: "BAD_CREDENTIALS" });
    if (url === "/face/precheck") return ok({ faces: 1, ready: true, pose: "front", hint: null });
    if (url === "/attendance/mark") {
      sent = body;
      return marked();
    }
    return ok({});
  }) as typeof api.post);
});

const app = (path: string, element: React.ReactNode) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>{element}</AuthProvider>
    </MemoryRouter>,
  );

describe("login", () => {
  it("validates before calling the server and shows the server's error", async () => {
    app("/login", <Login />);
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter your ID or email")).toBeInTheDocument();
    expect(api.post).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText("ID or email"), "S001");
    await userEvent.type(screen.getByLabelText("Password"), "nope12345");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Incorrect ID/email or password."));
  });
});

describe("protected routes", () => {
  const routes = (
    <Routes>
      <Route path="/login" element={<p>login page</p>} />
      <Route path="/student/dashboard" element={<p>student home</p>} />
      <Route element={<RequireRole roles={["ADMIN"]} />}>
        <Route path="/admin/dashboard" element={<p>admin home</p>} />
      </Route>
      <Route path="/change-password" element={<p>change password page</p>} />
    </Routes>
  );

  it("sends signed-out visitors to the login page", async () => {
    app("/admin/dashboard", routes);
    expect(await screen.findByText("login page")).toBeInTheDocument();
  });

  it("redirects a student away from admin pages", async () => {
    me = student;
    app("/admin/dashboard", routes);
    expect(await screen.findByText("student home")).toBeInTheDocument();
  });

  it("forces a temporary password to be replaced", async () => {
    me = { ...student, role: "ADMIN", must_change_password: true };
    app("/admin/dashboard", routes);
    expect(await screen.findByText("change password page")).toBeInTheDocument();
  });
});

describe("attendance check-in", () => {
  beforeEach(() => {
    me = student;
    const stream = { getTracks: () => [{ stop: vi.fn() }] };
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: vi.fn().mockResolvedValue(stream) } });
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: {
        watchPosition: (success: PositionCallback) => {
          setTimeout(() => success({ coords: { latitude: 17.4, longitude: 78.3, accuracy: 8 } } as GeolocationPosition), 10);
          return 1;
        },
        clearWatch: vi.fn(),
      },
    });
    HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(HTMLVideoElement.prototype, "videoWidth", { configurable: true, get: () => 640 });
    Object.defineProperty(HTMLVideoElement.prototype, "videoHeight", { configurable: true, get: () => 480 });
    HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({ drawImage: vi.fn() }) as never;
    HTMLCanvasElement.prototype.toBlob = (callback) => callback(new Blob(["frame"], { type: "image/jpeg" }));
    URL.createObjectURL = vi.fn().mockReturnValue("blob:frame");
    URL.revokeObjectURL = vi.fn();
  });

  // The page waits for the signed-in user before rendering.
  function Gate() {
    return <Routes><Route element={<RequireRole />}><Route path="/student/attendance" element={<MarkAttendance />} /></Route></Routes>;
  }

  const start = async () => {
    app("/student/attendance", <Gate />);
    await userEvent.click(await screen.findByRole("button", { name: /start check-in/i }));
  };

  it("auto-captures a steady face and sends only evidence", async () => {
    marked = () => ok({ id: 1, date: "2026-03-10", status: "PRESENT", check_in_at: "2026-03-10T09:00:00+05:30", distance_m: 42 });
    await start();
    expect(await screen.findByText("You're in, Priya!", undefined, { timeout: 6000 })).toBeInTheDocument();
    expect([...sent!.keys()].sort()).toEqual(["accuracy", "file", "latitude", "longitude"]);
  }, 10000);

  it("shows the server's rejection reason and offers a retry", async () => {
    marked = () => fail(403, { code: "OUTSIDE_GEOFENCE", detail: "Outside college geofence: 900 m away, limit 200 m." });
    await start();
    expect(await screen.findByText(/900 m away/, undefined, { timeout: 6000 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  }, 10000);

  it("explains a denied camera permission", async () => {
    Object.defineProperty(window, "isSecureContext", { configurable: true, value: true });
    (navigator.mediaDevices.getUserMedia as ReturnType<typeof vi.fn>).mockRejectedValue(new DOMException("no", "NotAllowedError"));
    await start();
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Camera permission denied"));
  });
});

describe("validation", () => {
  const base = { code: "S1", name: "A", email: "a@b.co", phone: "", department_id: "", joining_date: "", roll_number: "", course: "", year: "", section: "", academic_year_id: "", designation: "" };

  it("requires a roll number for students only", () => {
    expect(memberSchema("students").safeParse(base).success).toBe(false);
    expect(memberSchema("faculty").safeParse(base).success).toBe(true);
    expect(memberSchema("faculty").safeParse({ ...base, code: "../x" }).success).toBe(false);
    expect(memberSchema("faculty").safeParse({ ...base, email: "bad" }).success).toBe(false);
  });

  it("keeps the attendance hours in order", () => {
    const policy = { opens_at: "07:00", late_after: "09:15", closes_at: "18:00", weekly_off: ["6"], max_gps_accuracy_m: 75, similarity_threshold: "", face_retention_days: 30, attempt_retention_days: 180 };
    expect(policySchema.safeParse(policy).success).toBe(true);
    expect(policySchema.safeParse({ ...policy, late_after: "06:00" }).success).toBe(false);
    expect(policySchema.safeParse({ ...policy, similarity_threshold: "0.2" }).success).toBe(false);
  });
});
