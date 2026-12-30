import { AnimatePresence, motion } from "motion/react";
import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";

type Theme = "light" | "dark";
const KEY = "clinic.theme";
const device = window.matchMedia("(prefers-color-scheme: dark)");

// Storage can be blocked; the button still works for the current visit.
const saved = (): Theme | null => {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null;
  }
};
const current = (): Theme => saved() ?? (device.matches ? "dark" : "light");
const apply = (theme: Theme) => (document.documentElement.dataset.theme = theme);

apply(current()); // before the first paint, so the page doesn't flash

/** Follows the device until the patient picks a side. */
export function ThemeButton() {
  const [theme, setTheme] = useState(current);

  useEffect(() => {
    apply(theme);
  }, [theme]);
  useEffect(() => {
    const follow = () => setTheme(current());
    device.addEventListener("change", follow);
    return () => device.removeEventListener("change", follow);
  }, []);

  const next: Theme = theme === "dark" ? "light" : "dark";
  const Icon = next === "dark" ? Moon : Sun;
  const toggle = () => {
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // not remembered
    }
    setTheme(next);
  };

  return (
    <motion.button
      type="button"
      onClick={toggle}
      whileTap={{ scale: 0.9 }}
      aria-label={`Switch to ${next} mode`}
      title={`Switch to ${next} mode`}
      className="grid size-11 place-items-center rounded-xl text-soft hover:bg-tint"
    >
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={next}
          initial={{ rotate: -90, opacity: 0 }}
          animate={{ rotate: 0, opacity: 1 }}
          exit={{ rotate: 90, opacity: 0 }}
          transition={{ duration: 0.15 }}
        >
          <Icon className="size-5" aria-hidden />
        </motion.span>
      </AnimatePresence>
    </motion.button>
  );
}
