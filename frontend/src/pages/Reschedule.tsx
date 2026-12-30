import { useMutation } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, ApiError, errorText, useAppointment, type Appointment } from "../api";
import { SlotPicker } from "../SlotPicker";
import { dateOf, dayOf, timeOf, upcomingDays } from "../time";
import { Button, buttonClass, ErrorNote, Loading, Sheet } from "../ui";

export function Reschedule() {
  const { id = "" } = useParams();
  const visit = useAppointment(id);
  const navigate = useNavigate();
  const [chosenDate, setDate] = useState<string | null>(null);
  const [start, setStart] = useState<string | null>(null);
  const move = useMutation({
    mutationFn: () => api<Appointment>(`/appointments/${id}/reschedule`, "PATCH", { new_start_time: start }),
    onSuccess: () => navigate(`/appointments/${id}`, { replace: true }),
    onError: (e) => e instanceof ApiError && e.code.startsWith("SLOT_") && setStart(null),
  });

  if (visit.isPending) return <Loading />;
  if (visit.isError) return <ErrorNote>{errorText(visit.error)}</ErrorNote>;
  const a = visit.data;
  const today = upcomingDays(1)[0].iso;
  const current = dateOf(a.start_time);
  const date = chosenDate ?? (current > today ? current : today);

  return (
    <div className="space-y-4">
      <Link to={`/appointments/${id}`} className={`${buttonClass("quiet")} -ml-4`}>
        <ArrowLeft className="size-4" aria-hidden /> Back
      </Link>
      <h1 className="text-2xl font-bold">Choose a new time</h1>
      <p className="text-soft">Now: {dayOf(a.start_time)} at {timeOf(a.start_time)}</p>
      <ErrorNote>{move.isError && !start && errorText(move.error)}</ErrorNote>
      <SlotPicker doctorId={a.doctor_id} date={date} value={start}
        onDate={(d) => { move.reset(); setDate(d); }}
        onPick={(s) => { move.reset(); setStart(s); }} />
      <Sheet open={start !== null} onClose={() => setStart(null)} title="Move your visit?">
        {start && (
          <div className="space-y-4">
            <p className="text-lg font-semibold">{dayOf(start)} at {timeOf(start)}</p>
            <ErrorNote>{move.isError && errorText(move.error)}</ErrorNote>
            <Button className="w-full" busy={move.isPending} onClick={() => move.mutate()}>Move visit</Button>
          </div>
        )}
      </Sheet>
    </div>
  );
}
