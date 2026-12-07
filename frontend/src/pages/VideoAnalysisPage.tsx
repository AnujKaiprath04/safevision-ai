import { AlertTriangle, Film, Loader2, Upload } from "lucide-react";
import { type FormEvent, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { TableSkeleton } from "@/components/states/TableSkeleton";
import { VideoJobStatusBadge } from "@/components/video/VideoJobStatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useUploadVideo, useVideoJobs } from "@/hooks/useVideoJobs";
import { ApiError } from "@/lib/api";
import { formatBytes, formatClock, formatDateTime } from "@/lib/format";
import type { PpeItem } from "@/lib/types";

const PPE: { value: PpeItem; label: string }[] = [
  { value: "helmet", label: "Helmet" },
  { value: "vest", label: "Hi-vis vest" },
  { value: "mask", label: "Mask" },
  { value: "goggles", label: "Goggles" },
  { value: "gloves", label: "Gloves" },
  { value: "boots", label: "Safety boots" },
];
const EXT = /\.(mp4|mov|avi|mkv|webm)$/i;
const MAX_MB = 500;

export function VideoAnalysisPage() {
  const jobs = useVideoJobs();
  return (
    <>
      <PageHeader
        title="Video analysis"
        description="Check a recorded clip with the same detector and alert rules as the live cameras. Findings link to the moment they happen."
      />
      <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
        <UploadCard />
        <Card>
          <CardHeader>
            <CardTitle>Analyses</CardTitle>
            <CardDescription>Newest first. Progress updates by itself.</CardDescription>
          </CardHeader>
          <CardContent>
            {jobs.isPending ? (
              <TableSkeleton rows={4} cols={4} />
            ) : jobs.isError ? (
              <ErrorState error={jobs.error} onRetry={() => jobs.refetch()} />
            ) : jobs.data.length === 0 ? (
              <EmptyState icon={Film} title="No videos analysed yet" description="Upload a clip on the left. MP4 (H.264) plays best in the browser." />
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Video</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="hidden text-right sm:table-cell">Findings</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {jobs.data.map((j) => (
                    <TableRow key={j.id} className="relative">
                      <TableCell>
                        <Link
                          to={`/video/${j.id}`}
                          className="font-medium after:absolute after:inset-0 hover:underline focus-visible:outline-2 focus-visible:outline-ring"
                        >
                          {j.title}
                        </Link>
                        <div className="text-xs text-muted-foreground">
                          {j.duration_s ? `${formatClock(j.duration_s)} · ` : ""}
                          {formatBytes(j.size)} · {formatDateTime(j.created_at)}
                          {j.created_by_name ? ` · ${j.created_by_name}` : ""}
                        </div>
                      </TableCell>
                      <TableCell>
                        <VideoJobStatusBadge job={j} />
                      </TableCell>
                      <TableCell className="hidden text-right tabular-nums sm:table-cell">{j.status === "done" ? j.findings_count : "-"}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}

function UploadCard() {
  const upload = useUploadVideo();
  const navigate = useNavigate();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [ppe, setPpe] = useState<PpeItem[]>(["helmet", "vest"]);
  const [fps, setFps] = useState("5");
  const [error, setError] = useState<string | null>(null);

  const pick = (f: File | null) => {
    setError(null);
    if (f && !EXT.test(f.name)) return setError("Choose an MP4, MOV, AVI, MKV or WebM file.");
    if (f && f.size > MAX_MB * 1024 * 1024) return setError(`That file is larger than ${MAX_MB} MB.`);
    setFile(f);
  };
  const toggle = (item: PpeItem) => setPpe((cur) => (cur.includes(item) ? cur.filter((p) => p !== item) : [...cur, item]));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!file) return setError("Choose a video to upload.");
    if (ppe.length === 0) return setError("Pick at least one item of required PPE.");
    upload.mutate(
      { file, title, ppe, fps: Number(fps) },
      {
        onSuccess: (job) => {
          toast.success(`Uploaded "${job.title}". Analysing now.`);
          navigate(`/video/${job.id}`);
        },
        onError: (err) => setError(err instanceof ApiError ? err.message : "Upload failed. Try again."),
      },
    );
  };

  return (
    <Card className="h-fit">
      <CardHeader>
        <CardTitle>Analyse a video</CardTitle>
        <CardDescription>The whole frame is treated as one zone that needs the PPE you tick. Falls are checked too.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-4" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="video-file">Video file</Label>
            <Input
              id="video-file"
              ref={fileRef}
              type="file"
              accept="video/*,.mkv"
              onChange={(e) => pick(e.target.files?.[0] ?? null)}
              aria-describedby="video-file-help"
            />
            <p id="video-file-help" className="text-xs text-muted-foreground">
              Up to {MAX_MB} MB. MP4 (H.264) also plays back in the browser.
            </p>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="video-title">Title (optional)</Label>
            <Input id="video-title" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} placeholder="Uses the file name if empty" />
          </div>
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">Required PPE</legend>
            <div className="grid grid-cols-2 gap-2">
              {PPE.map((p) => (
                <label key={p.value} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" className="size-4 accent-primary" checked={ppe.includes(p.value)} onChange={() => toggle(p.value)} />
                  {p.label}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="space-y-1.5">
            <Label htmlFor="video-fps">Frames checked per second</Label>
            <Select value={fps} onValueChange={setFps}>
              <SelectTrigger id="video-fps">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="2">2 (fastest)</SelectItem>
                <SelectItem value="5">5 (same as live cameras)</SelectItem>
                <SelectItem value="10">10 (most thorough)</SelectItem>
              </SelectContent>
            </Select>
          </div>
          {error && (
            <p role="alert" className="flex items-center gap-1.5 text-sm text-destructive">
              <AlertTriangle className="size-4 shrink-0" aria-hidden="true" /> {error}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={upload.isPending}>
            {upload.isPending ? <Loader2 className="animate-spin" /> : <Upload />}
            {upload.isPending ? "Uploading…" : "Upload and analyse"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
