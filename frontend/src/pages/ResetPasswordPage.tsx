import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, Loader2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { isStrongPassword, PASSWORD_RULE } from "@/lib/validation";

import { AuthLayout } from "./AuthLayout";
import { FormField } from "./FormField";

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<{ password?: string; confirm?: string }>({});
  const reset = useMutation({
    mutationFn: () => api<void>("/auth/reset-password", { method: "POST", body: { token, password }, noRetry: true }),
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const next: typeof errors = {};
    if (!isStrongPassword(password)) next.password = PASSWORD_RULE;
    if (password !== confirm) next.confirm = "Passwords don't match";
    setErrors(next);
    if (Object.keys(next).length === 0) reset.mutate();
  };

  if (!token) {
    return (
      <AuthLayout title="Link not valid" description="This reset link is missing its code.">
        <Button asChild className="w-full">
          <Link to="/forgot-password">Request a new link</Link>
        </Button>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title="Choose a new password" description="You'll be signed out on every other device.">
      {reset.isSuccess ? (
        <div className="space-y-4">
          <Alert>
            <CheckCircle2 />
            <AlertDescription>Your password has been changed.</AlertDescription>
          </Alert>
          <Button asChild className="w-full">
            <Link to="/login">Sign in</Link>
          </Button>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-4">
          {reset.error && (
            <Alert variant="destructive">
              <AlertDescription className="text-destructive">
                {reset.error.message}{" "}
                {reset.error instanceof ApiError && reset.error.code === "invalid_reset_token" && (
                  <Link to="/forgot-password" className="underline">
                    Request a new link
                  </Link>
                )}
              </AlertDescription>
            </Alert>
          )}
          <FormField id="password" label="New password" error={errors.password} hint={PASSWORD_RULE}>
            <Input
              id="password"
              type="password"
              autoComplete="new-password"
              autoFocus
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={!!errors.password}
              aria-describedby={errors.password ? "password-error" : "password-hint"}
            />
          </FormField>
          <FormField id="confirm" label="Confirm new password" error={errors.confirm}>
            <Input
              id="confirm"
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              aria-invalid={!!errors.confirm}
              aria-describedby={errors.confirm ? "confirm-error" : undefined}
            />
          </FormField>
          <Button type="submit" className="w-full" disabled={reset.isPending}>
            {reset.isPending && <Loader2 className="animate-spin" />}
            Save new password
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
