import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { api, errorText, useAppointment, type Appointment, type Payment } from "../api";
import { dayOf, timeOf } from "../time";
import { Button, buttonClass, Card, ErrorNote, Loading, Sheet } from "../ui";
import { Deposit } from "./Deposit";
import { isUpcoming, useDoctorName } from "./shared";

export function AppointmentPage() {
  const { id = "" } = useParams();
  const visit = useAppointment(id);
  const doctorName = useDoctorName();
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("");
  const paid = useQuery({
    queryKey: ["deposit-check", id],
    queryFn: () => api<Payment | null>(`/appointments/${id}/deposit`),
    enabled: cancelling,
  });
  const cancel = useMutation({
    mutationFn: () => api<Appointment>(`/appointments/${id}/cancel`, "PATCH", { reason }),
    onSuccess: () => setCancelling(false),
  });

  if (visit.isPending) return <Loading />;
  if (visit.isError) return <ErrorNote>{errorText(visit.error)}</ErrorNote>;
  const a = visit.data;
  const open = isUpcoming(a);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    cancel.mutate();
  };

  return (
    <div className="space-y-4">
      <Link to="/appointments" className={`${buttonClass("quiet")} -ml-4`}>
        <ArrowLeft className="size-4" aria-hidden /> Your visits
      </Link>
      <Card>
        <p className="text-sm font-semibold text-soft">
          {a.status === "cancelled" ? "Cancelled" : open ? "Booked" : "Past visit"}
        </p>
        <h1 className="text-2xl font-bold">{dayOf(a.start_time)}</h1>
        <p className="text-lg">{timeOf(a.start_time)} to {timeOf(a.end_time)}</p>
        <p className="text-soft">{doctorName(a.doctor_id)}</p>
        {a.cancel_reason && <p className="mt-2">Reason: {a.cancel_reason}</p>}
      </Card>
      <Deposit visit={a} canPay={open} />
      {open && (
        <div className="grid grid-cols-2 gap-3">
          <Link to={`/appointments/${a.id}/reschedule`} className={buttonClass("secondary")}>Reschedule</Link>
          <Button variant="danger" onClick={() => setCancelling(true)}>Cancel visit</Button>
        </div>
      )}
      <Sheet open={cancelling} onClose={() => setCancelling(false)} title="Cancel this visit?">
        <form onSubmit={submit} className="space-y-4">
          <label className="block">
            <span className="mb-1 block font-medium">Why are you cancelling?</span>
            <textarea required maxLength={500} rows={3} value={reason} onChange={(e) => setReason(e.target.value)}
              className="w-full rounded-xl border border-line bg-card p-3" />
          </label>
          {paid.data?.status === "paid" && (
            <p className="rounded-xl bg-tint p-3 text-warn">
              You paid a deposit for this visit. Refunds are not automatic: contact the clinic.
            </p>
          )}
          <ErrorNote>{cancel.isError && errorText(cancel.error)}</ErrorNote>
          <Button type="submit" variant="danger" className="w-full" busy={cancel.isPending} disabled={!reason.trim()}>
            Yes, cancel visit
          </Button>
          <Button variant="secondary" className="w-full" onClick={() => setCancelling(false)}>Keep my visit</Button>
        </form>
      </Sheet>
    </div>
  );
}
