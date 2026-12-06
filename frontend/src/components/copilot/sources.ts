import { Bell, Database, FileText, type LucideIcon } from "lucide-react";

import { API_BASE, authedMediaUrl } from "@/lib/api";
import type { CopilotSource, SourceKind } from "@/lib/types";

export const SOURCE_KIND: Record<SourceKind, { label: string; icon: LucideIcon }> = {
  document: { label: "Document", icon: FileText },
  incident: { label: "Incident", icon: Bell },
  query: { label: "Database count", icon: Database },
};

/**
 * Where a source opens. Documents are API files (opened in a new tab with the token in the query,
 * jumping to the cited page); incidents and counts are app routes.
 */
export function sourceLink(s: CopilotSource): { href: string; external: boolean } {
  if (s.kind === "document") {
    const [path, hash] = s.url.split("#");
    const apiPath = path.startsWith("/api/v1") ? path.slice("/api/v1".length) : path.replace(API_BASE, "");
    return { href: authedMediaUrl(apiPath) + (hash ? `#${hash}` : ""), external: true };
  }
  return { href: s.url, external: false };
}

export type Segment = { type: "text"; text: string } | { type: "cite"; n: number } | { type: "bold"; text: string };

const TOKEN = /\[(\d+(?:\s*,\s*\d+)*)\]|\*\*([^*]+)\*\*/g;

/** Splits a line into text, **bold** and [n] citation segments (no HTML is ever injected). */
export function parseLine(line: string, valid: Set<number>): Segment[] {
  const out: Segment[] = [];
  let last = 0;
  for (const m of line.matchAll(TOKEN)) {
    if (m.index > last) out.push({ type: "text", text: line.slice(last, m.index) });
    if (m[1]) {
      for (const x of m[1].split(",")) {
        const n = Number(x.trim());
        if (valid.has(n)) out.push({ type: "cite", n });
      }
    } else {
      out.push({ type: "bold", text: m[2] });
    }
    last = m.index + m[0].length;
  }
  if (last < line.length) out.push({ type: "text", text: line.slice(last) });
  return out;
}

export type Block = { type: "p"; text: string } | { type: "ul"; items: string[] };

/** Paragraphs and bullet lists, which is all the Copilot is asked to write. */
export function parseBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    const bullet = /^\s*(?:[-*•]|\d+[.)])\s+(.*)$/.exec(line);
    const prev = blocks[blocks.length - 1];
    if (bullet) {
      if (prev?.type === "ul") prev.items.push(bullet[1]);
      else blocks.push({ type: "ul", items: [bullet[1]] });
    } else if (line.trim()) {
      blocks.push({ type: "p", text: line.replace(/^#+\s*/, "") });
    }
  }
  return blocks;
}
