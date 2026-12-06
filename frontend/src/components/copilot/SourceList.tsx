import { ChevronDown, ExternalLink } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import type { CopilotSource } from "@/lib/types";
import { cn } from "@/lib/utils";

import { SOURCE_KIND, sourceLink } from "./sources";

interface Props {
  sources: CopilotSource[];
  cited: number[];
  /** Source number to highlight (after a citation click). */
  active: number | null;
  idPrefix: string;
}

/** Cited sources first; the other retrieved passages are one click away. Every row opens its source. */
export function SourceList({ sources, cited, active, idPrefix }: Props) {
  const [showAll, setShowAll] = useState(false);
  if (sources.length === 0) return null;
  const citedSet = new Set(cited);
  const primary = sources.filter((s) => citedSet.has(s.n));
  const rest = sources.filter((s) => !citedSet.has(s.n));
  const shown = showAll || primary.length === 0 ? [...primary, ...rest] : primary;

  return (
    <div className="space-y-2">
      <h4 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">Sources</h4>
      <ol className="space-y-1.5">
        {shown.map((s) => (
          <SourceRow key={s.n} s={s} active={active === s.n} id={`${idPrefix}-src-${s.n}`} />
        ))}
      </ol>
      {rest.length > 0 && primary.length > 0 && (
        <button
          type="button"
          onClick={() => setShowAll((v) => !v)}
          className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring"
          aria-expanded={showAll}
        >
          <ChevronDown className={cn("size-3.5 transition-transform", showAll && "rotate-180")} aria-hidden="true" />
          {showAll ? "Hide" : "Show"} {rest.length} more retrieved {rest.length === 1 ? "passage" : "passages"}
        </button>
      )}
    </div>
  );
}

function SourceRow({ s, active, id }: { s: CopilotSource; active: boolean; id: string }) {
  const { label, icon: Icon } = SOURCE_KIND[s.kind];
  const { href, external } = sourceLink(s);
  const body = (
    <>
      <span className="flex size-5 shrink-0 items-center justify-center rounded bg-muted text-[11px] font-semibold">{s.n}</span>
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-1.5 font-medium">
          <Icon className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
          <span className="truncate">{s.title}</span>
          {external && <ExternalLink className="size-3 shrink-0 text-muted-foreground" aria-label="opens in a new tab" />}
        </span>
        <span className="line-clamp-2 text-xs text-muted-foreground">
          <span className="sr-only">{label}. </span>
          {s.snippet}
        </span>
      </span>
    </>
  );
  const cls = cn(
    "flex gap-2 rounded-md border p-2 text-sm transition-colors hover:bg-muted/60 focus-visible:outline-2 focus-visible:outline-ring",
    active && "border-primary bg-primary/5",
  );
  return (
    <li id={id}>
      {external ? (
        <a href={href} target="_blank" rel="noopener noreferrer" className={cls}>
          {body}
        </a>
      ) : (
        <Link to={href} className={cls}>
          {body}
        </Link>
      )}
    </li>
  );
}
