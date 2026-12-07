import { Bot, BookOpen, Info, Loader2, MessageSquarePlus, Send, Trash2 } from "lucide-react";
import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { toast } from "sonner";

import { AnswerText } from "@/components/copilot/AnswerText";
import { KnowledgeBase } from "@/components/copilot/KnowledgeBase";
import { SourceList } from "@/components/copilot/SourceList";
import { PageHeader } from "@/components/layout/PageHeader";
import { ErrorState } from "@/components/states/ErrorState";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useAskCopilot, useChatSession, useChatSessions, useCopilotStatus, useDeleteChat } from "@/hooks/useCopilot";
import { ApiError } from "@/lib/api";
import { viewerTimeZone } from "@/lib/range";
import { timeAgo } from "@/lib/time";
import type { ChatMessage } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/auth";

const SUGGESTIONS = [
  "Which zone had the most helmet violations last week and what does the SOP say?",
  "How many high or critical incidents were there in the last 7 days?",
  "What should a supervisor do when someone enters the forklift lane?",
  "Which camera had the most false positives this month?",
];
const MAX_CHARS = 1000;

export function CopilotPage() {
  const [params, setParams] = useSearchParams();
  const chatId = params.get("chat");
  const role = useAuthStore((s) => s.user?.role);
  const canManage = role === "admin" || role === "manager";
  const status = useCopilotStatus();
  const sessions = useChatSessions();
  const session = useChatSession(chatId);
  const ask = useAskCopilot();
  const remove = useDeleteChat();
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [kbOpen, setKbOpen] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const messages: ChatMessage[] = chatId ? (session.data?.messages ?? []) : [];
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  }, [messages.length, pending]);

  const openChat = (id: string | null) => {
    const next = new URLSearchParams(params);
    if (id) next.set("chat", id);
    else next.delete("chat");
    setParams(next);
    setPending(null);
    inputRef.current?.focus();
  };

  const send = (text: string) => {
    const message = text.trim();
    if (message.length < 2 || ask.isPending) return;
    setPending(message);
    setDraft("");
    ask.mutate(
      { message, session_id: chatId ?? undefined, tz: viewerTimeZone() },
      {
        onSuccess: (reply) => {
          setPending(null);
          if (reply.session_id !== chatId) openChat(reply.session_id);
        },
        onError: (err) => {
          setPending(null);
          setDraft(message); // give the question back so nothing is lost
          const retry = err instanceof ApiError && err.status === 429 ? " Wait a minute and try again." : "";
          toast.error(`${err instanceof Error ? err.message : "The Copilot didn't answer."}${retry}`);
        },
      },
    );
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    send(draft);
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send(draft);
    }
  };

  return (
    <>
      <PageHeader
        title="Safety Copilot"
        description="Ask about incidents, trends and your safety documents. Every answer links to its sources."
        actions={
          <>
            <Button variant="outline" onClick={() => setKbOpen(true)}>
              <BookOpen /> Documents{status.data ? ` (${status.data.documents})` : ""}
            </Button>
            <Button onClick={() => openChat(null)}>
              <MessageSquarePlus /> New chat
            </Button>
          </>
        }
      />

      {status.data && !status.data.llm && (
        <Alert className="mb-4">
          <Info aria-hidden="true" />
          <AlertTitle>Sources only</AlertTitle>
          <AlertDescription>
            No language model is configured, so the Copilot shows the most relevant passages instead of a written answer.
            {canManage ? " Add GROQ_API_KEY to the server's .env file to turn on written answers." : ""}
          </AlertDescription>
        </Alert>
      )}

      <div className="grid gap-4 lg:grid-cols-[16rem_1fr]">
        <Card className="hidden h-fit lg:block">
          <CardContent className="space-y-2 p-3">
            <h2 className="px-2 pt-1 text-xs font-medium tracking-wide text-muted-foreground uppercase">Recent chats</h2>
            {sessions.isPending ? (
              <div className="space-y-2" role="status" aria-label="Loading chats">
                <Skeleton className="h-8" />
                <Skeleton className="h-8" />
              </div>
            ) : sessions.isError ? (
              <p className="px-2 text-sm text-muted-foreground">Couldn't load your chats.</p>
            ) : sessions.data.length === 0 ? (
              <p className="px-2 pb-1 text-sm text-muted-foreground">Your chats will appear here.</p>
            ) : (
              <ul className="space-y-0.5">
                {sessions.data.map((s) => (
                  <li key={s.id} className="group flex items-center">
                    <button
                      type="button"
                      onClick={() => openChat(s.id)}
                      aria-current={s.id === chatId ? "page" : undefined}
                      className={cn(
                        "min-w-0 flex-1 rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring",
                        s.id === chatId && "bg-muted font-medium",
                      )}
                    >
                      <span className="block truncate">{s.title}</span>
                      <span className="block text-xs text-muted-foreground">{timeAgo(s.updated_at)}</span>
                    </button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-7 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                      aria-label={`Delete chat "${s.title}"`}
                      onClick={() =>
                        remove.mutate(s.id, {
                          onSuccess: () => {
                            if (s.id === chatId) openChat(null);
                            toast.success("Chat deleted");
                          },
                        })
                      }
                    >
                      <Trash2 />
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card className="flex min-h-[32rem] flex-col">
          <CardContent className="flex flex-1 flex-col gap-4 p-4 sm:p-6">
            <div className="flex-1 space-y-6" aria-live="polite">
              {chatId && session.isPending ? (
                <div className="space-y-3" role="status" aria-label="Loading chat">
                  <Skeleton className="ml-auto h-10 w-2/3" />
                  <Skeleton className="h-24 w-full" />
                </div>
              ) : chatId && session.isError ? (
                <ErrorState error={session.error} onRetry={() => session.refetch()} title="We couldn't open this chat" />
              ) : messages.length === 0 && !pending ? (
                <Welcome onPick={send} disabled={ask.isPending} />
              ) : (
                messages.map((m, i) => <Message key={`${chatId}-${i}`} m={m} id={`m${i}`} />)
              )}
              {pending && (
                <>
                  <UserBubble text={pending} />
                  <div className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
                    <Loader2 className="size-4 animate-spin" aria-hidden="true" /> Searching documents and incident records…
                  </div>
                </>
              )}
              <div ref={endRef} />
            </div>

            <form onSubmit={onSubmit} className="space-y-1.5 border-t pt-4">
              <label htmlFor="copilot-input" className="sr-only">
                Ask the Copilot
              </label>
              <div className="flex items-end gap-2">
                <Textarea
                  id="copilot-input"
                  ref={inputRef}
                  value={draft}
                  maxLength={MAX_CHARS}
                  rows={2}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={onKey}
                  placeholder="Ask about incidents, zones or your SOPs…"
                  className="min-h-[2.75rem] resize-none"
                  aria-describedby="copilot-hint"
                />
                <Button type="submit" size="icon" aria-label="Send" disabled={ask.isPending || draft.trim().length < 2}>
                  {ask.isPending ? <Loader2 className="animate-spin" /> : <Send />}
                </Button>
              </div>
              <p id="copilot-hint" className="flex justify-between text-xs text-muted-foreground">
                <span>Enter to send, Shift+Enter for a new line. Counts come from the database, not the AI.</span>
                {draft.length > MAX_CHARS - 100 && (
                  <span>
                    {draft.length}/{MAX_CHARS}
                  </span>
                )}
              </p>
            </form>
          </CardContent>
        </Card>
      </div>

      <Dialog open={kbOpen} onOpenChange={setKbOpen}>
        <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>Knowledge documents</DialogTitle>
            <DialogDescription>
              SOPs and guidelines the Copilot can quote. Incidents are added automatically every minute.
            </DialogDescription>
          </DialogHeader>
          <KnowledgeBase canManage={canManage} />
        </DialogContent>
      </Dialog>
    </>
  );
}

function Welcome({ onPick, disabled }: { onPick: (q: string) => void; disabled: boolean }) {
  return (
    <div className="flex flex-col items-center gap-4 py-8 text-center">
      <div className="flex size-12 items-center justify-center rounded-full bg-muted">
        <Bot className="size-6 text-muted-foreground" aria-hidden="true" />
      </div>
      <div className="space-y-1">
        <h2 className="text-base font-semibold">What would you like to know?</h2>
        <p className="mx-auto max-w-md text-sm text-muted-foreground">
          The Copilot answers from your SOPs and incident history, and counts incidents straight from the database.
        </p>
      </div>
      <div className="grid w-full max-w-2xl gap-2 sm:grid-cols-2">
        {SUGGESTIONS.map((q) => (
          <button
            key={q}
            type="button"
            disabled={disabled}
            onClick={() => onPick(q)}
            className="rounded-lg border p-3 text-left text-sm hover:bg-muted/60 focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50"
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  );
}

function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-4 py-2 text-sm whitespace-pre-wrap text-primary-foreground">{text}</p>
    </div>
  );
}

function Message({ m, id }: { m: ChatMessage; id: string }) {
  const [active, setActive] = useState<number | null>(null);
  if (m.role === "user") return <UserBubble text={m.content} />;
  const cite = (n: number) => {
    setActive(n);
    document.getElementById(`${id}-src-${n}`)?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  };
  return (
    <div className="flex gap-3">
      <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-muted" aria-hidden="true">
        <Bot className="size-4 text-muted-foreground" />
      </div>
      <div className="min-w-0 flex-1 space-y-3">
        <AnswerText text={m.content} sources={m.sources} onCite={cite} />
        <SourceList sources={m.sources} cited={m.cited} active={active} idPrefix={id} />
        <p className="text-xs text-muted-foreground">
          {m.mode === "retrieval_only" ? "Sources only (no language model)" : m.model ? `Written by ${m.model}` : null}
          {m.tool_calls.some((t) => !t.error) ? " · counted in the database" : ""}
        </p>
      </div>
    </div>
  );
}
