import type { SourceType } from "./types";

// Mirrors the backend rule in app/models/user.py so users see the same message before submitting.
export const PASSWORD_RULE = "At least 8 characters, with a letter and a number.";
export const isStrongPassword = (p: string) => p.length >= 8 && /[A-Za-z]/.test(p) && /\d/.test(p);
export const isEmail = (e: string) => /^\S+@\S+\.\S+$/.test(e);

/** Mirrors the backend's camera source rules (app/models/camera.py). */
export function validateSource(type: SourceType, uri: string): string | undefined {
  const v = uri.trim();
  if (type === "rtsp" && !/^rtsps?:\/\//i.test(v)) return "Must start with rtsp://";
  if (type === "http" && !/^https?:\/\//i.test(v)) return "Must start with http:// or https://";
  if (type === "device" && !(/^\d+$/.test(v) && Number(v) < 16)) return "Enter a number from 0 to 15";
  if (type === "file" && !v) return "Choose a video file";
  return undefined;
}
