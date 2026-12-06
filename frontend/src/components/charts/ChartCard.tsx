import { BarChart3, Table2 } from "lucide-react";
import { type ReactNode, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

interface Props {
  title: string;
  description?: ReactNode;
  /** Legend or other key shown above the chart. */
  legend?: ReactNode;
  /** Chart and table renderers; the table is always available so no value depends on colour or hover. */
  chart: () => ReactNode;
  table: () => ReactNode;
  loading?: boolean;
  /** A newer range is loading: keep the old render, dimmed. */
  stale?: boolean;
  empty?: ReactNode;
  isEmpty?: boolean;
  className?: string;
}

export function ChartCard({ title, description, legend, chart, table, loading, stale, empty, isEmpty, className }: Props) {
  const [asTable, setAsTable] = useState(false);
  return (
    <Card className={cn("min-w-0", className)}>
      <CardHeader className="flex flex-row items-start justify-between gap-2 space-y-0">
        <div className="min-w-0 space-y-1">
          <CardTitle className="text-base">{title}</CardTitle>
          {description && <CardDescription>{description}</CardDescription>}
        </div>
        {!loading && !isEmpty && (
          <Button
            variant="ghost"
            size="sm"
            aria-pressed={asTable}
            onClick={() => setAsTable((v) => !v)}
            aria-label={asTable ? `Show ${title} as a chart` : `Show ${title} as a table`}
          >
            {asTable ? <BarChart3 /> : <Table2 />}
            {asTable ? "Chart" : "Table"}
          </Button>
        )}
      </CardHeader>
      <CardContent className={cn("space-y-3 transition-opacity", stale && "opacity-60")} aria-busy={stale || loading}>
        {loading ? (
          <Skeleton className="h-56 w-full" />
        ) : isEmpty ? (
          empty
        ) : (
          <>
            {!asTable && legend}
            {asTable ? <div className="max-h-80 overflow-auto">{table()}</div> : chart()}
          </>
        )}
      </CardContent>
    </Card>
  );
}
