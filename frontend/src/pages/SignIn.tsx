import { useMutation } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { HeartPulse } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, ApiError, errorText } from "../api";
import type { components } from "../schema";
import { ThemeButton } from "../theme";
import { Button, Card, ErrorNote, Field } from "../ui";

type Step = "email" | "code" | "profile";

export function SignIn({ onSignedIn }: { onSignedIn: (token: string) => void }) {
  const [step, setStep] = useState<Step>("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");

  const send = useMutation({
    mutationFn: () => api<components["schemas"]["CodeOut"]>("/auth/code", "POST", { email }),
    onSuccess: () => {
      setCode("");
      setStep("code");
    },
  });
  const verify = useMutation({
    mutationFn: () =>
      api<components["schemas"]["TokenOut"]>("/auth/token", "POST", {
        email,
        code,
        ...(step === "profile" && { name, phone: phone || null }),
      }),
    onSuccess: (data) => onSignedIn(data.access_token),
    onError: (e) => e instanceof ApiError && e.code === "PROFILE_REQUIRED" && setStep("profile"),
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (step === "email") send.mutate();
    else verify.mutate();
  };
  const failure = step === "email" ? send.error : (send.error ?? verify.error);
  const hidden = failure instanceof ApiError && failure.code === "PROFILE_REQUIRED";

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 px-4 py-8">
      <div className="fixed top-3 right-3">
        <ThemeButton />
      </div>
      <div className="text-center">
        <HeartPulse className="mx-auto size-12 text-brand" aria-hidden />
        <h1 className="mt-3 text-3xl font-bold">Book your clinic visit</h1>
        <p className="mt-1 text-soft">Find a free time, book it and manage it in one place.</p>
      </div>
      <Card>
        <AnimatePresence mode="wait" initial={false}>
          <motion.form
            key={step}
            onSubmit={submit}
            className="space-y-4"
            initial={{ opacity: 0, x: 24 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -24 }}
          >
            {step === "email" && (
              <Field label="Email" type="email" autoComplete="email" required autoFocus
                value={email} onChange={(e) => setEmail(e.target.value)} hint="We'll send you a 6-digit code. No password needed." />
            )}
            {step === "code" && (
              <>
                <p>Enter the code sent to <strong className="break-all">{email}</strong>.</p>
                {send.data?.dev_code && (
                  <p className="rounded-xl bg-tint px-4 py-3">
                    Test mode, no email is sent. Your code is <strong>{send.data.dev_code}</strong>
                  </p>
                )}
                <Field label="6-digit code" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6}
                  required autoFocus value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
              </>
            )}
            {step === "profile" && (
              <>
                <p>Welcome! Tell us who you are to finish.</p>
                <Field label="Full name" autoComplete="name" required autoFocus maxLength={120}
                  value={name} onChange={(e) => setName(e.target.value)} />
                <Field label="M-Pesa phone number (optional)" type="tel" autoComplete="tel"
                  value={phone} onChange={(e) => setPhone(e.target.value)} hint="Needed to pay a deposit, for example 0712 345 678." />
              </>
            )}
            <ErrorNote>{failure && !hidden && errorText(failure)}</ErrorNote>
            <Button type="submit" className="w-full" busy={send.isPending || verify.isPending}>
              {step === "email" ? "Send code" : step === "code" ? "Sign in" : "Create my account"}
            </Button>
            {step !== "email" && (
              <div className="flex justify-between">
                <Button variant="quiet" onClick={() => { send.reset(); verify.reset(); setStep("email"); }}>
                  Change email
                </Button>
                {step === "code" && (
                  <Button variant="quiet" onClick={() => { verify.reset(); send.mutate(); }}>
                    New code
                  </Button>
                )}
              </div>
            )}
          </motion.form>
        </AnimatePresence>
      </Card>
      <p className="text-center text-sm text-soft">In a medical emergency call 999 or 112.</p>
    </main>
  );
}
