import { useMutation } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Send } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, errorText, type ChatReply } from "../api";
import { Button, cx, ErrorNote } from "../ui";

const TRY = ["Can I see a skin doctor this week?", "Nataka kuona daktari kesho saa tatu asubuhi"];

export function Assistant() {
  const [messages, setMessages] = useState<{ me: boolean; text: string }[]>([]);
  const [draft, setDraft] = useState("");
  const conversation = useRef<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const send = useMutation({
    mutationFn: (message: string) =>
      api<ChatReply>("/chat", "POST", { message, conversation_id: conversation.current }),
    onSuccess: (r) => {
      conversation.current = r.conversation_id;
      setMessages((m) => [...m, { me: false, text: r.reply }]);
    },
  });
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, send.isPending]);

  const say = (text: string) => {
    if (!text.trim() || send.isPending) return;
    setMessages((m) => [...m, { me: true, text }]);
    setDraft("");
    send.mutate(text);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    say(draft);
  };

  return (
    <div className="space-y-3">
      <h1 className="text-2xl font-bold">Assistant</h1>
      <p className="text-sm text-soft">This is an AI, not a medical service. Write in English or Swahili.</p>
      <div role="log" aria-live="polite" className="flex flex-col gap-2">
        {messages.map((m, i) => (
          <motion.p key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
            className={cx("max-w-[85%] rounded-2xl px-4 py-2 whitespace-pre-wrap", m.me ? "self-end bg-brand text-on-brand" : "self-start border border-line bg-card")}>
            {m.text}
          </motion.p>
        ))}
        {send.isPending && <p className="self-start text-soft">Typing…</p>}
      </div>
      {messages.length === 0 && (
        <div className="flex flex-wrap gap-2">
          {TRY.map((t) => <Button key={t} variant="secondary" onClick={() => say(t)}>{t}</Button>)}
        </div>
      )}
      <ErrorNote>{send.isError && errorText(send.error)}</ErrorNote>
      <form onSubmit={submit} className="flex gap-2">
        <input aria-label="Message" maxLength={1000} value={draft} onChange={(e) => setDraft(e.target.value)}
          className="min-h-12 min-w-0 flex-1 rounded-xl border border-line bg-card px-4" />
        <Button type="submit" busy={send.isPending}>
          <Send className="size-4" aria-hidden /><span className="sr-only">Send</span>
        </Button>
      </form>
      <div ref={end} />
    </div>
  );
}
