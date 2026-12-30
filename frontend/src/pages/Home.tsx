import { useQuery } from "@tanstack/react-query";
import { CalendarPlus } from "lucide-react";
import { Link } from "react-router";
import { api, errorText, useAppointments, type Patient } from "../api";
import { buttonClass, ErrorNote, Loading } from "../ui";
import { isUpcoming, VisitRow } from "./shared";

export function Home() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Patient>("/auth/me") });
  const visits = useAppointments();
  const next = visits.data?.find(isUpcoming);

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Hello{me.data ? `, ${me.data.name}` : ""}</h1>
      <section className="space-y-2">
        <h2 className="font-semibold text-soft">Your next visit</h2>
        {visits.isPending && <Loading />}
        <ErrorNote>{visits.isError && errorText(visits.error)}</ErrorNote>
        {visits.isSuccess && (next ? <VisitRow visit={next} /> : <p className="rounded-2xl bg-tint p-4">Nothing booked yet.</p>)}
      </section>
      <Link to="/book" className={`${buttonClass()} w-full`}>
        <CalendarPlus className="size-5" aria-hidden /> Book a visit
      </Link>
      <p className="text-sm text-soft">This app is not for emergencies. Call 999 or 112.</p>
    </div>
  );
}
