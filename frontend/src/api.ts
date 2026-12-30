import { useQuery } from "@tanstack/react-query";
import type { components } from "./schema";

type S = components["schemas"];
export type Doctor = S["DoctorOut"];
export type Appointment = S["AppointmentOut"];
export type Payment = S["PaymentOut"];
export type Availability = S["AvailabilityOut"];
export type Config = S["ConfigOut"];
export type Patient = S["PatientOut"];
export type ChatReply = S["ChatOut"];

export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

const KEY = "clinic.token";
export const session = {
  get: () => localStorage.getItem(KEY),
  set: (token: string) => localStorage.setItem(KEY, token),
  clear: () => localStorage.removeItem(KEY),
  onExpired: () => {},
};

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const token = session.get();
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: {
        ...(body !== undefined && { "Content-Type": "application/json" }),
        ...(token && { Authorization: `Bearer ${token}` }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("OFFLINE", "No connection", 0);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    // A 401 on a signed-in request means the session ended; during sign-in it is a wrong code.
    if (response.status === 401 && token) session.onExpired();
    throw new ApiError(data?.code ?? "UNKNOWN", data?.detail ?? "", response.status);
  }
  return data as T;
}

/** Words for the patient, chosen by the stable error code. */
const MESSAGES: Record<string, string> = {
  OFFLINE: "You appear to be offline. Check your connection and try again.",
  SLOT_TAKEN: "Someone just took that time. Please choose another.",
  SLOT_TOO_SOON: "That time is now too soon to book. Please choose a later one.",
  SLOT_IN_PAST: "That time has passed. Please choose another.",
  SAME_SLOT: "That is your current time. Choose a different one.",
  INVALID_CODE: "That code is wrong or has expired. Check it, or ask for a new one.",
  TOO_MANY_CODES: "Too many codes requested. Try again in 15 minutes.",
  EMAIL_DISABLED: "Sign-in by email is not set up on this server yet.",
  EMAIL_NOT_SENT: "We couldn't send the email. Please try again.",
  INVALID_PHONE: "Enter a Kenyan mobile number, for example 0712 345 678.",
  PAYMENTS_DISABLED: "M-Pesa payments are not available right now.",
  PAYMENT_IN_PROGRESS: "A payment is already in progress for this visit.",
  PAYMENT_IN_REVIEW: "Staff are checking an earlier payment.",
  PAYMENT_NOT_SENT: "We couldn't send the M-Pesa prompt. Check that your phone number is a Kenyan mobile.",
  ALREADY_CANCELLED: "This visit is already cancelled.",
  ASSISTANT_DISABLED: "The assistant is not available right now.",
};

export const errorText = (error: unknown) =>
  error instanceof ApiError
    ? (MESSAGES[error.code] ?? (error.message || "Something went wrong. Please try again."))
    : "Something went wrong. Please try again.";

export const useConfig = () =>
  useQuery({ queryKey: ["config"], queryFn: () => api<Config>("/config"), staleTime: Infinity });

export const useDoctors = () =>
  useQuery({ queryKey: ["doctors"], queryFn: () => api<Doctor[]>("/doctors"), staleTime: 300_000 });

export const useAppointments = () =>
  useQuery({
    queryKey: ["appointments"],
    queryFn: () => api<Appointment[]>("/patients/me/appointments?include=all"),
  });

export const useAppointment = (id: string) =>
  useQuery({
    queryKey: ["appointment", id],
    queryFn: () => api<Appointment>(`/appointments/${id}`),
  });

export const useSlots = (doctorId: number, date: string) =>
  useQuery({
    queryKey: ["slots", doctorId, date],
    queryFn: () => api<Availability>(`/doctors/${doctorId}/availability?date=${date}`),
    staleTime: 0,
    refetchOnWindowFocus: "always",
  });
