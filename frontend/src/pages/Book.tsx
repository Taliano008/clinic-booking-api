import { useMutation } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, Stethoscope } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, ApiError, errorText, useDoctors, type Appointment } from "../api";
import { SlotPicker } from "../SlotPicker";
import { dayOf, timeOf, upcomingDays } from "../time";
import { Button, buttonClass, ErrorNote, Loading, Sheet, SuccessMark } from "../ui";

export function Book() {
  const doctors = useDoctors();
  const [params, setParams] = useSearchParams();
  const [start, setStart] = useState<string | null>(null);
  const doctor = doctors.data?.find((d) => d.id === Number(params.get("doctor")));
  const date = params.get("date") ?? upcomingDays(1)[0].iso;

  const book = useMutation({
    mutationFn: () => api<Appointment>("/appointments", "POST", { doctor_id: doctor!.id, start_time: start }),
    onError: (e) => {
      // The time is gone: close the sheet and let the fresh slot list show.
      if (e instanceof ApiError && e.code.startsWith("SLOT_")) setStart(null);
    },
  });

  if (book.data)
    return (
      <div className="space-y-4 py-10 text-center">
        <SuccessMark />
        <h1 className="text-2xl font-bold">You're booked</h1>
        <p role="status">
          {dayOf(book.data.start_time)} at {timeOf(book.data.start_time)} with {doctor?.name}
        </p>
        <Link to={`/appointments/${book.data.id}`} className={`${buttonClass()} w-full`}>
          View visit and pay deposit
        </Link>
        <Link to="/" className={`${buttonClass("quiet")} w-full`}>Done</Link>
      </div>
    );

  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={doctor ? "time" : "doctor"}
        initial={{ opacity: 0, x: doctor ? 30 : -30 }}
        animate={{ opacity: 1, x: 0 }}
        exit={{ opacity: 0, x: doctor ? -30 : 30 }}
        className="space-y-4"
      >
        {!doctor ? (
          <>
            <h1 className="text-2xl font-bold">Who would you like to see?</h1>
            {doctors.isPending && <Loading />}
            <ErrorNote>{doctors.isError && errorText(doctors.error)}</ErrorNote>
            <ul className="space-y-2">
              {doctors.data?.map((d) => (
                <motion.li key={d.id} whileTap={{ scale: 0.98 }}>
                  <button type="button" onClick={() => { book.reset(); setParams({ doctor: String(d.id) }); }}
                    className="flex w-full items-center gap-3 rounded-2xl border border-line bg-card p-4 text-left hover:bg-tint">
                    <span className="grid size-11 place-items-center rounded-full bg-tint text-brand">
                      <Stethoscope className="size-5" aria-hidden />
                    </span>
                    <span>
                      <span className="block font-semibold">{d.name}</span>
                      <span className="text-soft">{d.specialty}</span>
                    </span>
                  </button>
                </motion.li>
              ))}
            </ul>
          </>
        ) : (
          <>
            <Button variant="quiet" className="-ml-4" onClick={() => { book.reset(); setStart(null); setParams({}); }}>
              <ArrowLeft className="size-4" aria-hidden /> All doctors
            </Button>
            <h1 className="text-2xl font-bold">{doctor.name}</h1>
            <p className="text-soft">{doctor.specialty}. Times are clinic time (Nairobi).</p>
            <ErrorNote>{book.isError && !start && errorText(book.error)}</ErrorNote>
            <SlotPicker doctorId={doctor.id} date={date} value={start}
              onDate={(d) => { book.reset(); setParams({ doctor: String(doctor.id), date: d }, { replace: true }); }}
              onPick={(s) => { book.reset(); setStart(s); }} />
            <Sheet open={start !== null} onClose={() => setStart(null)} title="Confirm your visit">
              {start && (
                <div className="space-y-4">
                  <p className="text-lg font-semibold">{dayOf(start)} at {timeOf(start)}</p>
                  <p>{doctor.name}, {doctor.specialty}</p>
                  <ErrorNote>{book.isError && errorText(book.error)}</ErrorNote>
                  <Button className="w-full" busy={book.isPending} onClick={() => book.mutate()}>Book this time</Button>
                </div>
              )}
            </Sheet>
          </>
        )}
      </motion.div>
    </AnimatePresence>
  );
}
