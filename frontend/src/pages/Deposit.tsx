import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Smartphone } from "lucide-react";
import { api, errorText, useConfig, type Appointment, type Payment } from "../api";
import { Button, Card, ErrorNote, SuccessMark } from "../ui";

export function Deposit({ visit, canPay }: { visit: Appointment; canPay: boolean }) {
  const config = useConfig();
  const cache = useQueryClient();
  const key = ["deposit", visit.id];
  const deposit = useQuery({
    queryKey: key,
    queryFn: async () => {
      const latest = await api<Payment | null>(`/appointments/${visit.id}/deposit`);
      // Reading a pending payment by id lets the server check with M-Pesa if needed.
      return latest?.status === "pending" ? api<Payment>(`/payments/${latest.id}`) : latest;
    },
    refetchInterval: (query) => {
      const p = query.state.data;
      if (p?.status !== "pending") return false;
      // Quick while the prompt is on the phone, gentle afterwards.
      return Date.now() - new Date(p.created_at).getTime() < 120_000 ? 2500 : 15_000;
    },
  });
  const pay = useMutation({
    mutationFn: () => api<Payment>(`/appointments/${visit.id}/deposit`, "POST"),
    onSuccess: (payment) => cache.setQueryData(key, payment),
  });

  if (!config.data || deposit.isPending) return null;
  const p = deposit.data;
  if (!p && (!canPay || !config.data.payments_enabled)) return null;
  const amount = `KES ${p?.amount_kes ?? config.data.deposit_amount_kes}`;

  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-bold">Deposit</h2>
      <div role="status" className="space-y-3">
        {p?.status === "pending" && (
          <div className="flex items-center gap-4">
            <motion.span
              className="grid size-14 place-items-center rounded-full bg-tint text-brand"
              animate={{ scale: [1, 1.12, 1] }}
              transition={{ repeat: Infinity, duration: 1.6 }}
            >
              <Smartphone className="size-6" aria-hidden />
            </motion.span>
            <p><strong>Check your phone.</strong> Enter your M-Pesa PIN to pay {amount}.</p>
          </div>
        )}
        {p?.status === "paid" && (
          <div className="space-y-2 text-center">
            <SuccessMark />
            <p className="font-semibold">{amount} paid</p>
            {p.receipt && <p className="text-soft">M-Pesa receipt {p.receipt}</p>}
          </div>
        )}
        {p?.status === "review" && (
          <p className="text-warn">Staff are checking this payment. Please don't pay again.</p>
        )}
        {p?.status === "failed" && (
          <p className="text-danger">The payment didn't go through{p.detail ? `: ${p.detail}` : "."}</p>
        )}
      </div>
      <ErrorNote>{pay.isError && errorText(pay.error)}</ErrorNote>
      {canPay && config.data.payments_enabled && (!p || p.status === "failed") && (
        <>
          {!p && <p>Pay {amount} now with M-Pesa. It is optional and your visit stays booked.</p>}
          <Button className="w-full" busy={pay.isPending} onClick={() => pay.mutate()}>
            {p ? "Try again" : `Pay ${amount}`}
          </Button>
        </>
      )}
      {config.data.demo_payments && (
        <p className="text-sm text-soft">Demo: no real money is taken.</p>
      )}
    </Card>
  );
}
