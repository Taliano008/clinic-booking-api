import { ChevronRight } from "lucide-react";
import { Link } from "react-router";
import { useDoctors, type Appointment } from "../api";
import { dayOf, timeOf } from "../time";

export function useDoctorName() {
  const doctors = useDoctors();
  return (id: number) => doctors.data?.find((d) => d.id === id)?.name ?? "Your doctor";
}

export function VisitRow({ visit }: { visit: Appointment }) {
  const doctorName = useDoctorName();
  return (
    <Link to={`/appointments/${visit.id}`} className="flex items-center gap-3 rounded-2xl border border-line bg-card p-4 hover:bg-tint">
      <div className="min-w-0 flex-1">
        <p className="font-semibold">{dayOf(visit.start_time)}, {timeOf(visit.start_time)}</p>
        <p className="text-soft">{doctorName(visit.doctor_id)}</p>
        {visit.status === "cancelled" && <p className="text-sm font-semibold text-danger">Cancelled</p>}
      </div>
      <ChevronRight className="size-5 text-soft" aria-hidden />
    </Link>
  );
}

export const isUpcoming = (a: Appointment) =>
  a.status === "booked" && new Date(a.start_time).getTime() >= Date.now();
