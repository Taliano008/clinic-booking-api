import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import { Link } from "react-router";
import { errorText, useAppointments } from "../api";
import { buttonClass, cx, ErrorNote, Loading } from "../ui";
import { isUpcoming, VisitRow } from "./shared";

export function Appointments() {
  const visits = useAppointments();
  const [past, setPast] = useState(false);
  const all = visits.data ?? [];
  const list = past ? all.filter((a) => !isUpcoming(a)).reverse() : all.filter(isUpcoming);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Your visits</h1>
      <div className="grid grid-cols-2 gap-1 rounded-2xl bg-tint p-1" role="group" aria-label="Which visits">
        {[false, true].map((value) => (
          <button key={String(value)} type="button" aria-pressed={past === value} onClick={() => setPast(value)}
            className={cx("min-h-11 rounded-xl font-semibold", past === value && "bg-card")}>
            {value ? "Past and cancelled" : "Upcoming"}
          </button>
        ))}
      </div>
      {visits.isPending && <Loading />}
      <ErrorNote>{visits.isError && errorText(visits.error)}</ErrorNote>
      {visits.isSuccess && list.length === 0 && (
        <div className="space-y-3 rounded-2xl bg-tint p-4">
          <p>{past ? "No past visits." : "Nothing booked yet."}</p>
          {!past && <Link to="/book" className={buttonClass()}>Book a visit</Link>}
        </div>
      )}
      <ul className="space-y-2">
        <AnimatePresence mode="popLayout" initial={false}>
          {list.map((a) => (
            <motion.li key={a.id} layout initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, x: -24 }}>
              <VisitRow visit={a} />
            </motion.li>
          ))}
        </AnimatePresence>
      </ul>
    </div>
  );
}
