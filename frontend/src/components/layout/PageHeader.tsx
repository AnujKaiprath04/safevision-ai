import { type ReactNode, useEffect } from "react";

interface Props {
  title: string;
  description?: string;
  /** The page's primary action, shown top-right. */
  actions?: ReactNode;
}

/** Every page starts with this: a clear title, a one-line description and the main action. */
export function PageHeader({ title, description, actions }: Props) {
  useEffect(() => {
    document.title = `${title} · SafeVision AI`;
  }, [title]);
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}
