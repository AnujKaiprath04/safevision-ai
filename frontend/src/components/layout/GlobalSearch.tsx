import { Search } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";

import { Input } from "@/components/ui/input";
import { CURRENT_PHASE, navForRole } from "@/config/nav";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/auth";

/**
 * Top-bar search. In Phase 1 it jumps to pages; later phases add incidents and
 * cameras to the same list. Press "/" anywhere to focus it.
 */
export function GlobalSearch() {
  const role = useAuthStore((s) => s.user?.role);
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listId = useId();

  const pages = useMemo(
    () => navForRole(role).flatMap((s) => s.items).filter((i) => i.phase <= CURRENT_PHASE),
    [role],
  );
  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    return pages.filter((p) => p.label.toLowerCase().includes(q) || p.description.toLowerCase().includes(q));
  }, [pages, query]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (e.key === "/" && !["INPUT", "TEXTAREA"].includes(target.tagName) && !target.isContentEditable) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const go = (to: string) => {
    navigate(to);
    setQuery("");
    setOpen(false);
    inputRef.current?.blur();
  };

  return (
    <div className="relative w-full max-w-md">
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
      <Input
        ref={inputRef}
        type="search"
        role="combobox"
        aria-expanded={open && results.length > 0}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-label="Search pages"
        placeholder="Search pages…"
        aria-keyshortcuts="/"
        className="rounded-full pl-9 md:pr-9"
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setActive(0);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => Math.min(a + 1, results.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, 0));
          } else if (e.key === "Enter" && results[active]) {
            go(results[active].to);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      <kbd
        aria-hidden="true"
        className="pointer-events-none absolute top-1/2 right-2 hidden -translate-y-1/2 rounded-md border bg-muted px-1.5 text-xs text-muted-foreground md:block"
      >
        /
      </kbd>
      {open && query.trim() && (
        <ul
          id={listId}
          role="listbox"
          className="absolute top-full z-50 mt-1 w-full overflow-hidden rounded-xl border bg-popover p-1 shadow-xl backdrop-blur-xl"
        >
          {results.length === 0 ? (
            <li className="px-3 py-2 text-sm text-muted-foreground">No matching pages</li>
          ) : (
            results.map((r, i) => (
              <li
                key={r.to}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => go(r.to)}
                className={cn(
                  "flex cursor-pointer items-center gap-3 rounded-sm px-3 py-2 text-sm",
                  i === active && "bg-accent text-accent-foreground",
                )}
              >
                <r.icon className="size-4 text-muted-foreground" aria-hidden="true" />
                <span className="font-medium">{r.label}</span>
                <span className="truncate text-muted-foreground">{r.description}</span>
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
}
