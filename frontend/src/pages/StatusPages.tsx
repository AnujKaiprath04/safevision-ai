import { Compass, ShieldX } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { Button } from "@/components/ui/button";

export function ForbiddenPage() {
  return (
    <>
      <PageHeader title="No access" />
      <EmptyState
        icon={ShieldX}
        title="You don't have permission to view this page"
        description="If you think you should, ask your admin to change your role."
        action={
          <Button asChild variant="outline">
            <Link to="/dashboard">Go to dashboard</Link>
          </Button>
        }
      />
    </>
  );
}

export function NotFoundPage() {
  return (
    <div className="flex min-h-svh items-center justify-center p-6">
      <EmptyState
        icon={Compass}
        title="Page not found"
        description="The link may be old or mistyped."
        className="w-full max-w-md"
        action={
          <Button asChild>
            <Link to="/dashboard">Go to dashboard</Link>
          </Button>
        }
      />
    </div>
  );
}
