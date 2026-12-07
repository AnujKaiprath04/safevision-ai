import { AlertCircle, Loader2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useLogin } from "@/hooks/useAuth";
import { ApiError } from "@/lib/api";

import { isEmail } from "@/lib/validation";

import { AuthLayout } from "./AuthLayout";
import { FormField } from "./FormField";

export function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [touched, setTouched] = useState(false);
  const login = useLogin();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/dashboard";

  const emailError = touched && !isEmail(email) ? "Enter a valid email address" : undefined;
  const passwordError = touched && !password ? "Enter your password" : undefined;

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (!isEmail(email) || !password) return;
    login.mutate({ email, password }, { onSuccess: () => navigate(from, { replace: true }) });
  };

  const serverError = login.error instanceof ApiError ? login.error : login.error ? new Error("Sign-in failed") : null;
  const retryAfter =
    serverError instanceof ApiError && serverError.code === "rate_limited"
      ? (serverError.details as { retry_after?: number })?.retry_after
      : undefined;

  return (
    <AuthLayout title="Sign in" description="Use the email and password your admin gave you.">
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        {serverError && (
          <Alert variant="destructive">
            <AlertCircle />
            <AlertDescription className="text-destructive">
              {serverError.message}
              {retryAfter ? ` Try again in ${retryAfter} seconds.` : ""}
            </AlertDescription>
          </Alert>
        )}
        <FormField id="email" label="Email" error={emailError}>
          <Input
            id="email"
            type="email"
            autoComplete="username"
            autoFocus
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-invalid={!!emailError}
            aria-describedby={emailError ? "email-error" : undefined}
          />
        </FormField>
        <FormField id="password" label="Password" error={passwordError}>
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={!!passwordError}
            aria-describedby={passwordError ? "password-error" : undefined}
          />
        </FormField>
        <Button type="submit" className="w-full" disabled={login.isPending}>
          {login.isPending && <Loader2 className="animate-spin" />}
          Sign in
        </Button>
        <p className="text-center text-sm">
          <Link to="/forgot-password" className="text-primary underline-offset-4 hover:underline">
            Forgot your password?
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
