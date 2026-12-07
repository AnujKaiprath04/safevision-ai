import { AlertTriangle, FileText, Loader2, RotateCw, Trash2, Upload } from "lucide-react";
import { type FormEvent, useRef, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { TableSkeleton } from "@/components/states/TableSkeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useDocumentAction, useDocuments, useUploadDocument } from "@/hooks/useCopilot";
import { ApiError, authedMediaUrl } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { KnowledgeDocument } from "@/lib/types";

const ACCEPT = ".pdf,.md,.txt";
const MAX_MB = 20;

/** The documents the Copilot can cite. Everyone can read them; managers and admins can change them. */
export function KnowledgeBase({ canManage }: { canManage: boolean }) {
  const docs = useDocuments();
  return (
    <div className="space-y-5">
      {canManage && <UploadForm />}
      {docs.isPending ? (
        <TableSkeleton rows={3} cols={2} />
      ) : docs.isError ? (
        <ErrorState error={docs.error} onRetry={() => docs.refetch()} />
      ) : docs.data.length === 0 ? (
        <EmptyState
          icon={FileText}
          title="No documents yet"
          description={
            canManage
              ? "Upload your site's SOPs and safety rules (PDF, Markdown or text) so the Copilot can quote them."
              : "Ask a manager to upload the site's SOPs so the Copilot can quote them."
          }
        />
      ) : (
        <ul className="divide-y rounded-lg border">
          {docs.data.map((d) => (
            <DocumentRow key={d.id} doc={d} canManage={canManage} />
          ))}
        </ul>
      )}
    </div>
  );
}

function UploadForm() {
  const upload = useUploadDocument();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);

  const pick = (f: File | null) => {
    setError(null);
    if (f && !/\.(pdf|md|txt)$/i.test(f.name)) return setError("Choose a PDF, Markdown (.md) or text (.txt) file.");
    if (f && f.size > MAX_MB * 1024 * 1024) return setError(`That file is larger than ${MAX_MB} MB.`);
    setFile(f);
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!file) return setError("Choose a file to upload.");
    upload.mutate(
      { file, title },
      {
        onSuccess: (d) => {
          toast.success(`Uploaded "${d.title}". Indexing now.`);
          setFile(null);
          setTitle("");
          if (fileRef.current) fileRef.current.value = "";
        },
        onError: (err) => setError(err instanceof ApiError ? err.message : "Upload failed. Try again."),
      },
    );
  };

  return (
    <form onSubmit={submit} className="space-y-3 rounded-lg border p-4" noValidate>
      <div className="space-y-1.5">
        <Label htmlFor="kb-file">Document</Label>
        <Input
          id="kb-file"
          ref={fileRef}
          type="file"
          accept={ACCEPT}
          onChange={(e) => pick(e.target.files?.[0] ?? null)}
          aria-invalid={!!error}
          aria-describedby="kb-file-help"
        />
        <p id="kb-file-help" className="text-xs text-muted-foreground">
          PDF, Markdown or text, up to {MAX_MB} MB. Scanned PDFs need text (OCR) first.
        </p>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="kb-title">Title (optional)</Label>
        <Input id="kb-title" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} placeholder="Uses the file name if empty" />
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <Button type="submit" disabled={upload.isPending}>
        {upload.isPending ? <Loader2 className="animate-spin" /> : <Upload />}
        Upload
      </Button>
    </form>
  );
}

function StatusBadge({ doc }: { doc: KnowledgeDocument }) {
  if (doc.status === "ready")
    return (
      <Badge variant="muted">
        {doc.pages} {doc.pages === 1 ? "page" : "pages"} · {doc.chunks} passages
      </Badge>
    );
  if (doc.status === "failed")
    return (
      <Badge variant="outline" title={doc.error ?? undefined}>
        <AlertTriangle aria-hidden="true" /> Failed
      </Badge>
    );
  return (
    <Badge variant="outline">
      <Loader2 className="animate-spin" aria-hidden="true" /> {doc.status === "queued" ? "Waiting" : "Indexing"}
    </Badge>
  );
}

function DocumentRow({ doc, canManage }: { doc: KnowledgeDocument; canManage: boolean }) {
  const action = useDocumentAction();
  const [confirm, setConfirm] = useState(false);
  const run = (kind: "delete" | "reindex") =>
    action.mutate(
      { id: doc.id, action: kind },
      {
        onSuccess: () => {
          setConfirm(false);
          toast.success(kind === "delete" ? `Deleted "${doc.title}"` : `Re-indexing "${doc.title}"`);
        },
        onError: (err) => toast.error(err instanceof Error ? err.message : "That didn't work"),
      },
    );

  return (
    <li className="flex flex-col gap-2 p-3 sm:flex-row sm:items-center">
      <div className="min-w-0 flex-1 space-y-1">
        <a
          href={authedMediaUrl(`/documents/${doc.id}/file`)}
          target="_blank"
          rel="noopener noreferrer"
          className="block truncate text-sm font-medium hover:underline focus-visible:outline-2 focus-visible:outline-ring"
        >
          {doc.title}
        </a>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <StatusBadge doc={doc} />
          {doc.demo && <Badge variant="outline">Sample</Badge>}
          <span>
            {doc.filename} · added {formatDateTime(doc.created_at)}
            {doc.uploaded_by_name ? ` by ${doc.uploaded_by_name}` : ""}
          </span>
        </div>
        {doc.status === "failed" && doc.error && <p className="text-xs text-destructive">{doc.error}</p>}
      </div>
      {canManage && (
        <div className="flex gap-1">
          <Button variant="ghost" size="icon" aria-label={`Re-index ${doc.title}`} onClick={() => run("reindex")} disabled={action.isPending}>
            <RotateCw />
          </Button>
          <Button variant="ghost" size="icon" aria-label={`Delete ${doc.title}`} onClick={() => setConfirm(true)}>
            <Trash2 />
          </Button>
          <ConfirmDialog
            open={confirm}
            onOpenChange={setConfirm}
            title={`Delete "${doc.title}"?`}
            description="The Copilot will stop citing it. Answers already given keep their text, but their links to it will stop working."
            confirmLabel="Delete document"
            onConfirm={() => run("delete")}
            pending={action.isPending}
          />
        </div>
      )}
    </li>
  );
}
