import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, Loader2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link } from "react-router";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";

import { isEmail } from "@/lib/validation";

import { AuthLayout } from "./AuthLayout";
import { FormField } from "./FormField";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string>();
  const send = useMutation({
    mutationFn: () => api<{ message: string }>("/auth/forgot-password", { method: "POST", body: { email }, noRetry: true }),
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!isEmail(email)) {
      setError("Enter a valid email address");
      return;
    }
    setError(undefined);
    send.mutate();
  };

  return (
    <AuthLayout title="Reset your password" description="We'll send a link to set a new password.">
      {send.isSuccess ? (
        <div className="space-y-4">
          <Alert>
            <CheckCircle2 />
            <AlertDescription>{send.data.message} The link works for 30 minutes.</AlertDescription>
          </Alert>
          <Button asChild variant="outline" className="w-full">
            <Link to="/login">Back to sign in</Link>
          </Button>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-4">
          {send.error && (
            <Alert variant="destructive">
              <AlertDescription className="text-destructive">{send.error.message}</AlertDescription>
            </Alert>
          )}
          <FormField id="email" label="Email" error={error}>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              autoFocus
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={!!error}
              aria-describedby={error ? "email-error" : undefined}
            />
          </FormField>
          <Button type="submit" className="w-full" disabled={send.isPending}>
            {send.isPending && <Loader2 className="animate-spin" />}
            Send reset link
          </Button>
          <p className="text-center text-sm">
            <Link to="/login" className="text-primary underline-offset-4 hover:underline">
              Back to sign in
            </Link>
          </p>
        </form>
      )}
    </AuthLayout>
  );
}
