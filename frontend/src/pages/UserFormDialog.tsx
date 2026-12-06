import { Loader2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useCreateUser, useUpdateUser } from "@/hooks/useUsers";
import { ApiError } from "@/lib/api";
import { ROLE_LABELS, type Role, type User } from "@/lib/types";
import { isEmail, isStrongPassword, PASSWORD_RULE } from "@/lib/validation";

import { FormField } from "./FormField";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Pass a user to edit; leave empty to create a new one. */
  user?: User | null;
}

const ROLE_HELP: Record<Role, string> = {
  officer: "Watches live feeds and handles alerts.",
  manager: "Sees analytics, trends and reports.",
  admin: "Manages users, cameras, zones and settings.",
};

export function UserFormDialog({ open, onOpenChange, user }: Props) {
  // Remount the form whenever the dialog opens for a different user, so fields reset cleanly.
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        {open && <UserForm key={user?.id ?? "new"} user={user ?? null} onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  );
}

function UserForm({ user, onDone }: { user: User | null; onDone: () => void }) {
  const editing = !!user;
  const [name, setName] = useState(user?.name ?? "");
  const [email, setEmail] = useState(user?.email ?? "");
  const [role, setRole] = useState<Role>(user?.role ?? "officer");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const create = useCreateUser();
  const update = useUpdateUser();
  const mutation = editing ? update : create;

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const next: Record<string, string> = {};
    if (!name.trim()) next.name = "Enter a name";
    if (!editing && !isEmail(email)) next.email = "Enter a valid email address";
    if ((!editing || password) && !isStrongPassword(password)) next.password = PASSWORD_RULE;
    setErrors(next);
    if (Object.keys(next).length) return;

    const onSuccess = () => {
      toast.success(editing ? "Changes saved" : `${name.trim()} can now sign in`);
      onDone();
    };
    const onError = (err: Error) => {
      if (err instanceof ApiError) setErrors(err.fieldErrors);
    };
    if (editing) {
      update.mutate({ id: user.id, name: name.trim(), role, ...(password ? { password } : {}) }, { onSuccess, onError });
    } else {
      create.mutate({ name: name.trim(), email, role, password }, { onSuccess, onError });
    }
  };

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <DialogHeader>
        <DialogTitle>{editing ? "Edit user" : "Add a user"}</DialogTitle>
        <DialogDescription>
          {editing ? "Changing the password signs this person out everywhere." : "Share the password with them securely."}
        </DialogDescription>
      </DialogHeader>
      {mutation.error && !(mutation.error instanceof ApiError && mutation.error.code === "validation_error") && (
        <Alert variant="destructive">
          <AlertDescription className="text-destructive">{mutation.error.message}</AlertDescription>
        </Alert>
      )}
      <FormField id="u-name" label="Full name" error={errors.name}>
        <Input id="u-name" value={name} onChange={(e) => setName(e.target.value)} aria-invalid={!!errors.name} autoFocus />
      </FormField>
      <FormField id="u-email" label="Email" error={errors.email} hint={editing ? "Email can't be changed." : undefined}>
        <Input
          id="u-email"
          type="email"
          value={email}
          disabled={editing}
          onChange={(e) => setEmail(e.target.value)}
          aria-invalid={!!errors.email}
        />
      </FormField>
      <FormField id="u-role" label="Role" hint={ROLE_HELP[role]}>
        <Select value={role} onValueChange={(v) => setRole(v as Role)}>
          <SelectTrigger id="u-role" aria-describedby="u-role-hint">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {(Object.keys(ROLE_LABELS) as Role[]).map((r) => (
              <SelectItem key={r} value={r}>
                {ROLE_LABELS[r]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </FormField>
      <FormField
        id="u-password"
        label={editing ? "New password (optional)" : "Password"}
        error={errors.password}
        hint={editing ? "Leave blank to keep the current password." : PASSWORD_RULE}
      >
        <Input
          id="u-password"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-invalid={!!errors.password}
        />
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={mutation.isPending}>
          {mutation.isPending && <Loader2 className="animate-spin" />}
          {editing ? "Save changes" : "Add user"}
        </Button>
      </DialogFooter>
    </form>
  );
}
