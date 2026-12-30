import { useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { CalendarDays, CalendarPlus, House, LogOut, MessageCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation } from "react-router";
import { session, useConfig } from "./api";
import { Assistant } from "./pages/Assistant";
import { AppointmentPage } from "./pages/Appointment";
import { Appointments } from "./pages/Appointments";
import { Book } from "./pages/Book";
import { Home } from "./pages/Home";
import { Reschedule } from "./pages/Reschedule";
import { SignIn } from "./pages/SignIn";
import { ThemeButton } from "./theme";
import { cx } from "./ui";

const NAV = [
  { to: "/", label: "Home", icon: House },
  { to: "/book", label: "Book", icon: CalendarPlus },
  { to: "/appointments", label: "Visits", icon: CalendarDays },
  { to: "/assistant", label: "Assistant", icon: MessageCircle },
];

export function App() {
  const [token, setToken] = useState(session.get);
  const cache = useQueryClient();
  const location = useLocation();
  const config = useConfig();

  // Never leave one patient's data in memory for the next.
  const signOut = () => {
    session.clear();
    cache.clear();
    setToken(null);
  };
  useEffect(() => {
    session.onExpired = signOut;
  });
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [location.pathname]);

  if (!token)
    return (
      <SignIn
        onSignedIn={(t) => {
          session.set(t);
          setToken(t);
        }}
      />
    );

  const chat = config.data?.chat_enabled ?? false;
  const nav = NAV.filter((n) => n.to !== "/assistant" || chat);

  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:m-2 focus:rounded focus:bg-card focus:p-3">
        Skip to content
      </a>
      <header className="mx-auto flex max-w-2xl items-center justify-between px-4 py-3">
        <p className="text-lg font-bold text-heading">Clinic appointments</p>
        <div className="flex items-center gap-1">
          <ThemeButton />
        <button type="button" onClick={signOut} className="flex min-h-11 items-center gap-2 rounded-xl px-3 text-soft hover:bg-tint">
          <LogOut className="size-4" aria-hidden /> Sign out
        </button>
        </div>
      </header>

      <motion.main
        id="main"
        key={location.pathname}
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="mx-auto max-w-2xl px-4 pb-28"
      >
        <Routes location={location}>
          <Route path="/" element={<Home />} />
          <Route path="/book" element={<Book />} />
          <Route path="/appointments" element={<Appointments />} />
          <Route path="/appointments/:id" element={<AppointmentPage />} />
          <Route path="/appointments/:id/reschedule" element={<Reschedule />} />
          <Route path="/assistant" element={<Assistant />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </motion.main>

      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-10 border-t border-line bg-card pb-[env(safe-area-inset-bottom)]">
        <ul className="mx-auto flex max-w-2xl">
          {nav.map(({ to, label, icon: Icon }) => (
            <li key={to} className="flex-1">
              <NavLink to={to} end={to === "/"} className="relative flex min-h-16 flex-col items-center justify-center gap-1 text-sm">
                {({ isActive }) => (
                  <>
                    {isActive && <motion.span layoutId="nav" className="absolute inset-x-4 top-0 h-1 rounded-b bg-brand" />}
                    <Icon className={cx("size-5", isActive ? "text-brand" : "text-soft")} aria-hidden />
                    <span className={isActive ? "font-semibold text-brand" : "text-soft"}>{label}</span>
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </>
  );
}
