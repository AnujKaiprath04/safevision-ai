import { ChevronLeft, ChevronRight, MoreHorizontal, Pencil, UserPlus, Users, UserX, UserCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { TableSkeleton } from "@/components/states/TableSkeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useUpdateUser, useUsers } from "@/hooks/useUsers";
import { formatDateTime } from "@/lib/format";
import { ROLE_LABELS, type Role, type User } from "@/lib/types";
import { useAuthStore } from "@/stores/auth";

import { UserFormDialog } from "./UserFormDialog";

const PAGE_SIZE = 10;

function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function UsersPage() {
  const me = useAuthStore((s) => s.user);
  const [search, setSearch] = useState("");
  const [role, setRole] = useState<Role | "all">("all");
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<{ open: boolean; user: User | null }>({ open: false, user: null });
  const q = useDebounced(search);
  const query = useUsers({ page, page_size: PAGE_SIZE, q: q || undefined, role: role === "all" ? undefined : role });
  const update = useUpdateUser();

  const toggleActive = (u: User) =>
    update.mutate(
      { id: u.id, is_active: !u.is_active },
      {
        onSuccess: () => toast.success(u.is_active ? `${u.name} can no longer sign in` : `${u.name} can sign in again`),
        onError: (e) => toast.error(e.message),
      },
    );

  const data = query.data;
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const filtered = !!q || role !== "all";

  return (
    <>
      <PageHeader
        title="Users"
        description="Who can sign in, and what they can do."
        actions={
          <Button onClick={() => setDialog({ open: true, user: null })}>
            <UserPlus /> Add user
          </Button>
        }
      />
      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-col gap-3 sm:flex-row">
            <Input
              type="search"
              placeholder="Search by name or email"
              aria-label="Search users"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="sm:max-w-xs"
            />
            <Select value={role} onValueChange={(v) => {
                setRole(v as Role | "all");
                setPage(1);
              }}>
              <SelectTrigger className="sm:w-48" aria-label="Filter by role">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All roles</SelectItem>
                {(Object.keys(ROLE_LABELS) as Role[]).map((r) => (
                  <SelectItem key={r} value={r}>
                    {ROLE_LABELS[r]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {query.isPending ? (
            <TableSkeleton cols={5} />
          ) : query.isError ? (
            <ErrorState error={query.error} onRetry={() => query.refetch()} />
          ) : data && data.items.length === 0 ? (
            <EmptyState
              icon={Users}
              title={filtered ? "No users match" : "No users yet"}
              description={filtered ? "Try a different search or role." : "Add the people who will use SafeVision AI."}
            />
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Name</TableHead>
                    <TableHead>Role</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="hidden md:table-cell">Last sign-in</TableHead>
                    <TableHead className="w-12">
                      <span className="sr-only">Actions</span>
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data!.items.map((u) => (
                    <TableRow key={u.id}>
                      <TableCell>
                        <div className="font-medium">{u.name}</div>
                        <div className="text-xs text-muted-foreground">{u.email}</div>
                      </TableCell>
                      <TableCell>{ROLE_LABELS[u.role]}</TableCell>
                      <TableCell>
                        {u.is_active ? (
                          <Badge variant="outline">Active</Badge>
                        ) : (
                          <Badge variant="muted">Deactivated</Badge>
                        )}
                      </TableCell>
                      <TableCell className="hidden text-muted-foreground md:table-cell">{formatDateTime(u.last_login_at)}</TableCell>
                      <TableCell>
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button variant="ghost" size="icon" aria-label={`Actions for ${u.name}`}>
                              <MoreHorizontal />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            <DropdownMenuItem onSelect={() => setDialog({ open: true, user: u })}>
                              <Pencil /> Edit
                            </DropdownMenuItem>
                            {u.id !== me?.id && (
                              <DropdownMenuItem onSelect={() => toggleActive(u)}>
                                {u.is_active ? (
                                  <>
                                    <UserX /> Deactivate
                                  </>
                                ) : (
                                  <>
                                    <UserCheck /> Reactivate
                                  </>
                                )}
                              </DropdownMenuItem>
                            )}
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span>
                  {data!.total} {data!.total === 1 ? "user" : "users"}
                </span>
                <div className="flex items-center gap-2">
                  <Button variant="outline" size="icon" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                    <ChevronLeft />
                  </Button>
                  <span aria-live="polite">
                    Page {page} of {totalPages}
                  </span>
                  <Button
                    variant="outline"
                    size="icon"
                    aria-label="Next page"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    <ChevronRight />
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>
      <UserFormDialog open={dialog.open} user={dialog.user} onOpenChange={(open) => setDialog((d) => ({ ...d, open }))} />
    </>
  );
}
