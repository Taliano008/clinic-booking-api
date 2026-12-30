import { AnimatePresence, motion } from "motion/react";
import { errorText, useSlots } from "./api";
import { timeOf, upcomingDays } from "./time";
import { cx, ErrorNote, Loading } from "./ui";

const DAYS = 21;

/** Choose a date, then a free time. `value` is the start time exactly as the API sent it. */
export function SlotPicker(props: {
  doctorId: number;
  date: string;
  onDate: (date: string) => void;
  value: string | null;
  onPick: (start: string) => void;
}) {
  const days = upcomingDays(DAYS);
  const slots = useSlots(props.doctorId, props.date);
  const all = slots.data?.slots ?? [];
  const groups = [
    ["Morning", all.filter((s) => timeOf(s.start_time) < "12:00")],
    ["Afternoon", all.filter((s) => timeOf(s.start_time) >= "12:00")],
  ] as const;

  return (
    <div className="space-y-5">
      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 py-1" role="group" aria-label="Date">
        {days.map((d) => (
          <button
            key={d.iso}
            type="button"
            aria-pressed={d.iso === props.date}
            onClick={() => props.onDate(d.iso)}
            className={cx(
              "relative flex min-w-16 shrink-0 flex-col items-center rounded-2xl border border-line px-2 py-2",
              d.iso === props.date ? "text-on-brand" : "bg-card",
            )}
          >
            {d.iso === props.date && (
              <motion.span layoutId="day" className="absolute inset-0 rounded-2xl bg-brand" />
            )}
            <span className="relative text-xs">{d.weekday}</span>
            <span className="relative text-xl font-bold">{d.day}</span>
            <span className="relative text-xs">{d.month}</span>
          </button>
        ))}
      </div>

      {slots.isPending && <Loading label="Finding free times" />}
      <ErrorNote>{slots.isError && errorText(slots.error)}</ErrorNote>
      {slots.isSuccess && all.length === 0 && (
        <p className="rounded-2xl bg-tint p-4">No free times on this day. Try another date.</p>
      )}
      {groups.map(
        ([name, list]) =>
          list.length > 0 && (
            <section key={`${props.date}-${name}`}>
              <h3 className="mb-2 font-semibold text-soft">{name}</h3>
              <motion.ul
                className="grid grid-cols-3 gap-2 sm:grid-cols-4"
                initial="hidden"
                animate="shown"
                variants={{ shown: { transition: { staggerChildren: 0.025 } } }}
              >
                <AnimatePresence>
                  {list.map((s) => (
                    <motion.li
                      key={s.start_time}
                      layout
                      variants={{ hidden: { opacity: 0, y: 8 }, shown: { opacity: 1, y: 0 } }}
                      exit={{ opacity: 0, scale: 0.8 }}
                    >
                      <motion.button
                        type="button"
                        whileTap={{ scale: 0.95 }}
                        aria-pressed={props.value === s.start_time}
                        onClick={() => props.onPick(s.start_time)}
                        className={cx(
                          "min-h-12 w-full rounded-xl border border-line font-semibold",
                          props.value === s.start_time ? "bg-brand text-on-brand" : "bg-card hover:bg-tint",
                        )}
                      >
                        {timeOf(s.start_time)}
                      </motion.button>
                    </motion.li>
                  ))}
                </AnimatePresence>
              </motion.ul>
            </section>
          ),
      )}
    </div>
  );
}
