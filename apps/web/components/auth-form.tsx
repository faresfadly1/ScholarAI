"use client";
import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { LoaderCircle } from "lucide-react";
import { api } from "@/lib/api";
import type { Auth } from "@/types";
import { Logo } from "./shell";
import { Button } from "./ui/button";
const schema = z.object({
  name: z.string().optional(),
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(12, "Use at least 12 characters."),
});
type Values = z.infer<typeof schema>;
const subscribe = () => () => {};
// Account links carry the token in the URL fragment (#token=…), which browsers never send to a
// server, so it cannot appear in request logs. Read it once, then remove it from the address bar.
let linkToken: string | null = null;
function readLinkToken() {
  if (linkToken === null) {
    const fromHash = new URLSearchParams(window.location.hash.slice(1)).get("token");
    const fromQuery = new URLSearchParams(window.location.search).get("token");
    linkToken = fromHash || fromQuery || "";
    if (linkToken) window.history.replaceState(null, "", window.location.pathname);
  }
  return linkToken;
}
export function AuthForm({
  mode,
}: {
  mode: "login" | "register" | "forgot-password" | "reset-password" | "verify-email";
}) {
  const ready = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
  const router = useRouter(),
    search = useSearchParams(),
    client = useQueryClient();
  const token = useSyncExternalStore(subscribe, readLinkToken, () => "");
  const demoRequested = mode === "login" && search.get("demo") === "1";
  const authMode = mode === "login" || mode === "register";
  useEffect(() => {
    // Start waking the free backend while the visitor fills in the form.
    void fetch("/api/ready", {
      cache: "no-store",
      credentials: "same-origin",
      signal: AbortSignal.timeout(45_000),
    }).catch(() => {});
  }, []);
  const form = useForm<Values>({
    resolver: authMode ? zodResolver(schema) : undefined,
    defaultValues: { name: "", email: "", password: "" },
  });
  const mutation = useMutation({
    mutationFn: async (values: Values) => {
      if (demoRequested)
        return api<Auth & { message: string }>("/auth/demo", { method: "POST", body: "{}" });
      const payload =
        mode === "register"
          ? values
          : mode === "login"
            ? { email: values.email, password: values.password }
            : mode === "forgot-password"
              ? { email: values.email }
              : mode === "reset-password"
                ? { token, password: values.password }
                : { token };
      return api<Auth & { message: string }>(`/auth/${mode}`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    onSuccess: (data) => {
      if (data.user) {
        client.setQueryData(["session"], data);
        router.push(mode === "register" ? "/onboarding" : "/dashboard");
      }
    },
  });
  // Show that the page is still working while the free server wakes up.
  const [waitedSeconds, setWaitedSeconds] = useState(0);
  useEffect(() => {
    if (!mutation.isPending) return;
    const started = Date.now();
    const timer = setInterval(
      () => setWaitedSeconds(Math.floor((Date.now() - started) / 1000)),
      1000,
    );
    return () => {
      clearInterval(timer);
      setWaitedSeconds(0);
    };
  }, [mutation.isPending]);
  const titles = {
    login: demoRequested ? "Try the demo" : "Sign in",
    register: "Create your account",
    "forgot-password": "Reset your password",
    "reset-password": "Choose a new password",
    "verify-email": "Confirm your email",
  };
  const field = (name: "email" | "password") => {
    const message = form.formState.errors[name]?.message;
    return {
      input: {
        "aria-invalid": message ? true : undefined,
        "aria-describedby": message ? `${name}-error` : undefined,
        ...form.register(name),
      },
      error: message && (
        <span className="field-error" id={`${name}-error`}>
          {message}
        </span>
      ),
    };
  };
  const email = field("email"),
    password = field("password");
  const waiting = mutation.isPending && (
    <p className="hint" role="status">
      {waitedSeconds < 5
        ? "Connecting…"
        : `Starting the server, ${waitedSeconds} s. It sleeps when nobody uses it and can need two minutes to wake. Keep this page open, it continues by itself.`}
    </p>
  );
  const problem = mutation.error && (
    <p className="error-message" role="alert">
      {mutation.error.message}
      {mode === "reset-password" && (
        <>
          {" "}
          <Link href="/forgot-password">Request a new link</Link>
        </>
      )}
      {mode === "verify-email" && (
        <>
          {" "}
          Sign in and ask for a new link under <Link href="/settings">Account</Link>.
        </>
      )}
    </p>
  );
  return (
    <main className="auth">
      <Link href="/" className="logo-link" aria-label="ScholarAI, front page">
        <Logo />
      </Link>
      <h1>{titles[mode]}</h1>
      {mutation.isSuccess && !authMode ? (
        <>
          <p className="notice is-good" role="status">
            {mutation.data.message}
          </p>
          <Link href="/login">Go to sign in</Link>
        </>
      ) : demoRequested ? (
        <>
          <p>
            A shared account with made-up documents and results. Do not add personal information
            there.
          </p>
          {problem}
          <Button
            disabled={!ready || mutation.isPending}
            onClick={() => mutation.mutate({ email: "", password: "" })}
          >
            {mutation.isPending && <LoaderCircle size={18} className="spin" aria-hidden />}
            Open the demo
          </Button>
          {waiting}
          <p>
            <Link href="/register">Create your own account</Link> or{" "}
            <Link href="/login">sign in</Link>.
          </p>
        </>
      ) : (
        <form onSubmit={form.handleSubmit((v) => mutation.mutate(v))} noValidate={authMode}>
          <fieldset className="form-stack" disabled={!ready}>
            {mode === "register" && (
              <label>
                Full name
                <input autoComplete="name" required {...form.register("name")} />
              </label>
            )}
            {["login", "register", "forgot-password"].includes(mode) && (
              <label>
                Email
                <input type="email" autoComplete="email" required {...email.input} />
                {email.error}
              </label>
            )}
            {["login", "register", "reset-password"].includes(mode) && (
              <label>
                Password
                <input
                  type="password"
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  minLength={12}
                  required
                  {...password.input}
                />
                {password.error ||
                  (mode !== "login" && <span className="hint">At least 12 characters</span>)}
              </label>
            )}
            {mode === "login" && <Link href="/forgot-password">Forgot your password?</Link>}
            {problem}
            {!authMode && mode !== "forgot-password" && ready && !token && (
              <p className="error-message" role="alert">
                Open this page from the link in your email.{" "}
                {mode === "reset-password" ? (
                  <Link href="/forgot-password">Request a new link</Link>
                ) : (
                  <Link href="/settings">Get a new link</Link>
                )}
              </p>
            )}
            <Button
              disabled={mutation.isPending || (!authMode && mode !== "forgot-password" && !token)}
              type="submit"
            >
              {mutation.isPending && <LoaderCircle size={18} className="spin" aria-hidden />}
              {BUTTONS[mode]}
            </Button>
            {waiting}
          </fieldset>
        </form>
      )}
      {authMode && !demoRequested && (
        <p>
          {mode === "login" ? "New here? " : "Already have an account? "}
          <Link href={mode === "login" ? "/register" : "/login"}>
            {mode === "login" ? "Create an account" : "Sign in"}
          </Link>
        </p>
      )}
    </main>
  );
}
const BUTTONS = {
  login: "Sign in",
  register: "Create account",
  "forgot-password": "Send the link",
  "reset-password": "Save password",
  "verify-email": "Confirm email",
};
