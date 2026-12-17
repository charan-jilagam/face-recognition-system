export type Role = "ADMIN" | "FACULTY" | "STAFF" | "STUDENT";
export type Status =
  | "PRESENT" | "LATE" | "ABSENT" | "REJECTED"
  | "HOLIDAY" | "LEAVE" | "WEEKEND" | "PENDING" | "UPCOMING" | "NONE";

export interface Member {
  id: number;
  code: string;
  name: string;
  email: string;
  phone: string;
  role: Role;
  is_active: boolean;
  face_enrolled: boolean;
  face_images: number;
  consent_at: string | null;
  department?: string | null;
  department_id?: number | null;
  joining_date?: string | null;
  designation?: string;
  roll_number?: string;
  course?: string;
  year?: number | null;
  section?: string;
  academic_year_id?: number | null;
  last_login_at?: string | null;
  must_change_password?: boolean;
  temporary_password?: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface AttendanceRecord {
  id: number | null;
  user_id?: number;
  date: string;
  check_in_at?: string | null;
  outside_campus?: boolean;
  check_out_outside?: boolean;
  location_verified?: boolean;
  can_retake_check_in?: boolean;
  can_retake_check_out?: boolean;
  check_out_at?: string | null;
  worked_minutes?: number | null;
  status: Status;
  method?: string;
  distance_m?: number | null;
  gps_accuracy_m?: number | null;
  similarity?: number | null;
  code?: string;
  name?: string;
  role?: Role;
  department?: string | null;
}

export interface Summary {
  working_days: number;
  present_days: number;
  absent_days: number;
  late_days: number;
  leave_days?: number;
  percentage: number | null;
}

export interface DayEntry {
  date: string;
  status: Status;
  holiday?: string | null;
  record: AttendanceRecord | null;
}

export interface History {
  summary: Summary;
  days: DayEntry[];
}

export interface Department {
  id: number;
  code: string;
  name: string;
  is_active: boolean;
  members: number;
}

export interface CampusLocation {
  name: string;
  address: string;
  latitude: number | null;
  longitude: number | null;
  radius_m: number;
  is_enabled: boolean;
  max_gps_accuracy_m: number;
}

export interface Leave {
  id: number;
  leave_type: string;
  from: string;
  to: string;
  days: number;
  reason: string;
  status: "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED";
  decision_note: string;
  name?: string;
  code?: string;
  department?: string | null;
}

export interface Tracking { enabled: boolean; consented: boolean; active: boolean }
export interface Ping { at: string; latitude: number; longitude: number; accuracy_m: number; distance_m: number | null; inside: boolean | null }
