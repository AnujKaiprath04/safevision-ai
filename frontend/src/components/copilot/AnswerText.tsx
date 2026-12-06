import { Fragment } from "react";

import type { CopilotSource } from "@/lib/types";

import { parseBlocks, parseLine } from "./sources";

interface Props {
  text: string;
  sources: CopilotSource[];
  onCite: (n: number) => void;
}

/** The answer, with each [n] rendered as a small button that jumps to source n below. */
export function AnswerText({ text, sources, onCite }: Props) {
  const valid = new Set(sources.map((s) => s.n));
  const line = (t: string) =>
    parseLine(t, valid).map((seg, i) =>
      seg.type === "text" ? (
        <Fragment key={i}>{seg.text}</Fragment>
      ) : seg.type === "bold" ? (
        <strong key={i}>{seg.text}</strong>
      ) : (
        <button
          key={i}
          type="button"
          onClick={() => onCite(seg.n)}
          className="mx-0.5 inline-flex h-4.5 min-w-4.5 -translate-y-px items-center justify-center rounded bg-primary/10 px-1 align-middle text-[11px] font-semibold text-primary hover:bg-primary/20 focus-visible:outline-2 focus-visible:outline-ring"
          aria-label={`Source ${seg.n}: ${sources.find((s) => s.n === seg.n)?.title ?? ""}`}
        >
          {seg.n}
        </button>
      ),
    );
  return (
    <div className="space-y-2 text-sm leading-relaxed">
      {parseBlocks(text).map((b, i) =>
        b.type === "p" ? (
          <p key={i}>{line(b.text)}</p>
        ) : (
          <ul key={i} className="list-disc space-y-1 pl-5">
            {b.items.map((item, j) => (
              <li key={j}>{line(item)}</li>
            ))}
          </ul>
        ),
      )}
    </div>
  );
}
