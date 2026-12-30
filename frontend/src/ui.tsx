import * as Dialog from "@radix-ui/react-dialog";
import { AnimatePresence, motion } from "motion/react";
import { Check, LoaderCircle, X } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";

export const cx = (...parts: (string | false | null | undefined)[]) =>
  parts.filter(Boolean).join(" ");

const VARIANTS = {
  primary: "bg-brand text-on-brand hover:opacity-90",
  secondary: "border border-line bg-card text-ink hover:bg-tint",
  danger: "border border-danger text-danger hover:bg-tint",
  quiet: "text-accent hover:bg-tint",
};

export const buttonClass = (variant: keyof typeof VARIANTS = "primary") =>
  cx(
    "inline-flex min-h-12 items-center justify-center gap-2 rounded-xl px-5 font-semibold",
    "transition-colors disabled:opacity-50",
    VARIANTS[variant],
  );

type ButtonProps = ComponentProps<typeof motion.button> & {
  variant?: keyof typeof VARIANTS;
  busy?: boolean;
  children: ReactNode;
};

export function Button({ variant, busy, className, children, disabled, ...props }: ButtonProps) {
  return (
    <motion.button
      type="button"
      whileTap={{ scale: 0.97 }}
      className={cx(buttonClass(variant), className)}
      disabled={disabled || busy}
      aria-busy={busy}
      {...props}
    >
      {busy && <LoaderCircle className="size-5 animate-spin motion-reduce:animate-none" aria-hidden />}
      {children}
    </motion.button>
  );
}

export function Field({ label, hint, ...props }: ComponentProps<"input"> & { label: string; hint?: string }) {
  return (
    <label className="block">
      <span className="mb-1 block font-medium">{label}</span>
      <input
        className="min-h-12 w-full rounded-xl border border-line bg-card px-4 text-base"
        {...props}
      />
      {hint && <span className="mt-1 block text-sm text-soft">{hint}</span>}
    </label>
  );
}

export const Card = ({ className, children }: { className?: string; children: ReactNode }) => (
  <div className={cx("rounded-2xl border border-line bg-card p-4", className)}>{children}</div>
);

export function ErrorNote({ children }: { children?: ReactNode }) {
  return (
    <AnimatePresence>
      {children && (
        <motion.p
          role="alert"
          initial={{ opacity: 0, y: -4 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0 }}
          className="rounded-xl border border-danger px-4 py-3 text-danger"
        >
          {children}
        </motion.p>
      )}
    </AnimatePresence>
  );
}

export const Loading = ({ label = "Loading" }: { label?: string }) => (
  <div role="status" className="space-y-3">
    <span className="sr-only">{label}</span>
    {[0, 1, 2].map((i) => (
      <div key={i} className="h-16 animate-pulse rounded-2xl bg-tint motion-reduce:animate-none" />
    ))}
  </div>
);

export function SuccessMark() {
  return (
    <motion.div
      initial={{ scale: 0.5, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      transition={{ type: "spring", stiffness: 260, damping: 18 }}
      className="mx-auto grid size-20 place-items-center rounded-full bg-tint text-ok"
      aria-hidden
    >
      <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ delay: 0.12 }}>
        <Check className="size-10" strokeWidth={3} />
      </motion.span>
    </motion.div>
  );
}

/** A bottom sheet on phones, a centred dialog on wider screens. Focus is trapped by Radix. */
export function Sheet(props: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
}) {
  return (
    <Dialog.Root open={props.open} onOpenChange={(open) => !open && props.onClose()}>
      <AnimatePresence>
        {props.open && (
          <Dialog.Portal forceMount>
            <Dialog.Overlay asChild forceMount>
              <motion.div
                className="fixed inset-0 z-20 bg-black/50"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
              />
            </Dialog.Overlay>
            <div className="pointer-events-none fixed inset-0 z-30 flex items-end justify-center sm:items-center">
              <Dialog.Content asChild forceMount aria-describedby={undefined}>
                <motion.div
                  className="pointer-events-auto max-h-[90dvh] w-full max-w-md overflow-auto rounded-t-3xl border border-line bg-card p-5 sm:rounded-3xl"
                  initial={{ y: 60, opacity: 0 }}
                  animate={{ y: 0, opacity: 1 }}
                  exit={{ y: 60, opacity: 0 }}
                  transition={{ duration: 0.22, ease: "easeOut" }}
                >
                  <div className="mb-3 flex items-center justify-between gap-3">
                    <Dialog.Title className="text-xl font-bold">{props.title}</Dialog.Title>
                    <Dialog.Close className="grid size-11 place-items-center rounded-full hover:bg-tint">
                      <X className="size-5" aria-hidden />
                      <span className="sr-only">Close</span>
                    </Dialog.Close>
                  </div>
                  {props.children}
                </motion.div>
              </Dialog.Content>
            </div>
          </Dialog.Portal>
        )}
      </AnimatePresence>
    </Dialog.Root>
  );
}
