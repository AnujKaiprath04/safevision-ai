import { Loader2, Upload } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useSaveCamera, useUploadVideo } from "@/hooks/useCameras";
import { ApiError } from "@/lib/api";
import { type Camera, SOURCE_LABELS, type SourceType } from "@/lib/types";
import { validateSource } from "@/lib/validation";

import { FormField } from "./FormField";

const SOURCE_HELP: Record<SourceType, { label: string; placeholder: string; hint: string }> = {
  rtsp: {
    label: "RTSP address",
    placeholder: "rtsp://user:password@192.168.1.20:554/stream1",
    hint: "Found in your camera's network settings. The password is hidden after saving.",
  },
  http: {
    label: "Stream address",
    placeholder: "http://192.168.1.30:8080/video",
    hint: "For example, a phone running an IP-webcam app on the same Wi-Fi.",
  },
  device: {
    label: "Webcam number",
    placeholder: "0",
    hint: "0 is the first webcam on the computer that runs the vision service.",
  },
  file: { label: "Video file", placeholder: "", hint: "MP4, AVI, MOV, MKV or WEBM, up to 500 MB. It plays on a loop." },
};

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  camera?: Camera | null;
}

export function CameraFormDialog({ open, onOpenChange, camera }: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        {open && <CameraForm key={camera?.id ?? "new"} camera={camera ?? null} onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  );
}

function CameraForm({ camera, onDone }: { camera: Camera | null; onDone: () => void }) {
  const editing = !!camera;
  const [name, setName] = useState(camera?.name ?? "");
  const [location, setLocation] = useState(camera?.location ?? "");
  const [sourceType, setSourceType] = useState<SourceType>(camera?.source_type ?? "rtsp");
  // The stored address is never sent back (it may hold a password); leave blank to keep it.
  const [sourceUri, setSourceUri] = useState("");
  const [fileName, setFileName] = useState<string>();
  const [fps, setFps] = useState(String(camera?.fps_target ?? 5));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const save = useSaveCamera();
  const upload = useUploadVideo();

  const sourceChanged = !editing || sourceType !== camera.source_type || sourceUri !== "";
  const help = SOURCE_HELP[sourceType];

  const onFile = (file: File | undefined) => {
    if (!file) return;
    setErrors((e) => ({ ...e, source_uri: "" }));
    upload.mutate(file, {
      onSuccess: (res) => {
        setSourceUri(res.source_uri);
        setFileName(res.filename);
      },
      onError: (err) => setErrors((e) => ({ ...e, source_uri: err.message })),
    });
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const next: Record<string, string> = {};
    if (!name.trim()) next.name = "Enter a name";
    const fpsNum = Number(fps);
    if (!Number.isInteger(fpsNum) || fpsNum < 1 || fpsNum > 30) next.fps_target = "Choose 1 to 30";
    if (sourceChanged) {
      const err = validateSource(sourceType, sourceUri);
      if (err) next.source_uri = err;
    }
    setErrors(next);
    if (Object.keys(next).length) return;

    const body = {
      id: camera?.id,
      name: name.trim(),
      location: location.trim(),
      fps_target: fpsNum,
      ...(sourceChanged ? { source_type: sourceType, source_uri: sourceUri.trim() } : {}),
    };
    save.mutate(body, {
      onSuccess: () => {
        toast.success(editing ? "Camera updated" : `${name.trim()} added. It will appear in Live monitoring shortly.`);
        onDone();
      },
      onError: (err) => err instanceof ApiError && setErrors(err.fieldErrors),
    });
  };

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <DialogHeader>
        <DialogTitle>{editing ? "Edit camera" : "Add a camera"}</DialogTitle>
        <DialogDescription>Cameras start analysing video as soon as they are saved.</DialogDescription>
      </DialogHeader>
      {save.error && !(save.error instanceof ApiError && save.error.code === "validation_error") && (
        <Alert variant="destructive">
          <AlertDescription className="text-destructive">{save.error.message}</AlertDescription>
        </Alert>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField id="c-name" label="Name" error={errors.name}>
          <Input id="c-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Gate 1" autoFocus aria-invalid={!!errors.name} />
        </FormField>
        <FormField id="c-location" label="Location (optional)">
          <Input id="c-location" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="North entrance" />
        </FormField>
      </div>
      <FormField id="c-type" label="Video source">
        <Select
          value={sourceType}
          onValueChange={(v) => {
            setSourceType(v as SourceType);
            setSourceUri("");
            setFileName(undefined);
            setErrors((e) => ({ ...e, source_uri: "" }));
          }}
        >
          <SelectTrigger id="c-type">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {(Object.keys(SOURCE_LABELS) as SourceType[]).map((t) => (
              <SelectItem key={t} value={t}>
                {SOURCE_LABELS[t]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </FormField>
      {sourceType === "file" ? (
        <FormField id="c-file" label={help.label} error={errors.source_uri} hint={fileName ? `Uploaded: ${fileName}` : help.hint}>
          <label
            htmlFor="c-file"
            className="flex cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed px-4 py-6 text-sm text-muted-foreground hover:bg-muted/50 focus-within:outline-2 focus-within:outline-ring"
          >
            {upload.isPending ? <Loader2 className="size-4 animate-spin" /> : <Upload className="size-4" />}
            {upload.isPending ? "Uploading…" : fileName ? "Choose a different file" : "Choose a video file"}
            <input
              id="c-file"
              type="file"
              accept="video/mp4,video/x-msvideo,video/quicktime,video/x-matroska,video/webm,.mp4,.avi,.mov,.mkv,.webm"
              className="sr-only"
              onChange={(e) => onFile(e.target.files?.[0])}
            />
          </label>
        </FormField>
      ) : (
        <FormField
          id="c-uri"
          label={help.label}
          error={errors.source_uri}
          hint={editing && camera.source_type === sourceType ? `Current: ${camera.source_display}. Leave blank to keep it.` : help.hint}
        >
          <Input
            id="c-uri"
            value={sourceUri}
            onChange={(e) => setSourceUri(e.target.value)}
            placeholder={help.placeholder}
            inputMode={sourceType === "device" ? "numeric" : "url"}
            aria-invalid={!!errors.source_uri}
          />
        </FormField>
      )}
      <FormField
        id="c-fps"
        label="Frames analysed per second"
        error={errors.fps_target}
        hint="Higher catches faster movement but uses more computing power. 5 suits most sites."
      >
        <Input id="c-fps" type="number" min={1} max={30} value={fps} onChange={(e) => setFps(e.target.value)} className="w-28" />
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={save.isPending || upload.isPending}>
          {save.isPending && <Loader2 className="animate-spin" />}
          {editing ? "Save changes" : "Add camera"}
        </Button>
      </DialogFooter>
    </form>
  );
}
