import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { Activity, ArrowLeft, Eye, EyeOff } from "lucide-react";
import { useAuth } from "@/app/providers/auth-provider";
import { Button } from "@/components/ui/button";

type Mode = "login" | "register" | "forgot";
type FormValues = { email: string; password?: string; name?: string };

function AuthPage({ mode }: { mode: Mode }) {
  const [visible, setVisible] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const { signIn, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const schema = z
    .object({
      email: z.email("Enter a valid email address"),
      password: z.string().optional(),
      name: z.string().optional(),
    })
    .superRefine((values, context) => {
      if (mode !== "forgot" && (!values.password || values.password.length < 8))
        context.addIssue({
          code: "custom",
          path: ["password"],
          message: "Use at least 8 characters",
        });
      if (
        mode === "register" &&
        (!values.name || values.name.trim().length < 2)
      )
        context.addIssue({
          code: "custom",
          path: ["name"],
          message: "Enter your name",
        });
    });
  const {
    register: field,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", email: "", password: "" },
  });
  const onSubmit = handleSubmit(async (values) => {
    if (mode === "forgot") {
      setSubmitted(true);
      return;
    }
    if (mode === "register")
      await register({
        name: values.name!,
        email: values.email,
        password: values.password!,
      });
    else if (mode === "login")
      await signIn({ email: values.email, password: values.password! });
    navigate(
      (location.state as { from?: string } | null)?.from ?? "/dashboard",
      { replace: true },
    );
  });
  const heading =
    mode === "login"
      ? "Welcome back"
      : mode === "register"
        ? "Create your workspace"
        : "Reset your password";
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_1fr]">
      <aside className="relative hidden flex-col justify-between overflow-hidden border-r border-border bg-[#0c0f12] p-10 lg:flex">
        <div className="relative z-10 flex items-center gap-2.5">
          <span className="grid size-8 place-items-center rounded-lg bg-primary text-primary-foreground">
            <Activity size={17} />
          </span>
          <span className="text-base font-semibold">PlusOps</span>
        </div>
        <div className="relative z-10 max-w-lg pb-8">
          <div className="mb-5 flex items-center gap-2 text-xs text-emerald-300">
            <span className="size-1.5 rounded-full bg-emerald-400" />
            All systems operational
          </div>
          <h1 className="text-4xl font-semibold leading-tight tracking-[-.04em]">
            Know what broke.
            <br />
            Fix it before anyone asks.
          </h1>
          <p className="mt-4 max-w-md text-sm leading-6 text-muted-foreground">
            One clear view of errors, performance, and application health across
            every service you ship.
          </p>
          <div className="mt-10 rounded-lg border border-border bg-surface/75 p-4">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Events ingested · last 24h</span>
              <span className="text-foreground">2.4M</span>
            </div>
            <div className="mt-4 flex h-14 items-end gap-1">
              {[
                30, 48, 38, 61, 43, 72, 57, 83, 62, 75, 52, 92, 64, 78, 68, 98,
                70, 84, 63, 90, 72, 100, 77, 88, 70, 95, 74, 82, 65, 91, 78,
                100,
              ].map((h, i) => (
                <span
                  key={i}
                  className="flex-1 rounded-t-sm bg-primary/55"
                  style={{ height: `${h}%` }}
                />
              ))}
            </div>
          </div>
        </div>
        <div className="relative z-10 text-xs text-muted-foreground">
          © 2025 PlusOps · Preview environment
        </div>
        <div className="pointer-events-none absolute -right-32 top-1/4 size-[430px] rounded-full border border-white/[.035]" />
        <div className="pointer-events-none absolute -right-20 top-[30%] size-[300px] rounded-full border border-white/[.04]" />
      </aside>
      <main className="flex items-center justify-center px-5 py-12">
        <div className="w-full max-w-[380px]">
          <div className="mb-9 flex items-center gap-2.5 lg:hidden">
            <span className="grid size-8 place-items-center rounded-lg bg-primary text-primary-foreground">
              <Activity size={17} />
            </span>
            <span className="text-base font-semibold">PlusOps</span>
          </div>
          {mode === "forgot" && (
            <Link
              to="/login"
              className="mb-7 inline-flex items-center gap-2 text-xs text-muted-foreground hover:text-foreground"
            >
              <ArrowLeft size={14} />
              Back to sign in
            </Link>
          )}
          <h2 className="text-[25px] font-semibold tracking-tight">
            {submitted ? "Check your inbox" : heading}
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">
            {submitted
              ? "If an account exists for that address, reset instructions will arrive shortly."
              : mode === "login"
                ? "Sign in to your PlusOps workspace."
                : mode === "register"
                  ? "Start monitoring your applications in minutes."
                  : "Enter your account email and we’ll send reset instructions."}
          </p>
          {mode === "forgot" && submitted ? (
            <div className="mt-7">
              <Button className="w-full" onClick={() => setSubmitted(false)}>
                Send another link
              </Button>
            </div>
          ) : (
            <form onSubmit={onSubmit} className="mt-7 space-y-4">
              {mode === "register" && (
                <Field label="Full name" error={errors.name?.message}>
                  <input
                    autoComplete="name"
                    {...field("name")}
                    placeholder="Alex Morgan"
                    className="form-input"
                  />
                </Field>
              )}
              <Field label="Email address" error={errors.email?.message}>
                <input
                  type="email"
                  autoComplete="email"
                  {...field("email")}
                  placeholder="you@company.com"
                  className="form-input"
                />
              </Field>
              {mode !== "forgot" && (
                <Field label="Password" error={errors.password?.message}>
                  <div className="relative">
                    <input
                      type={visible ? "text" : "password"}
                      autoComplete={
                        mode === "login" ? "current-password" : "new-password"
                      }
                      {...field("password")}
                      placeholder="At least 8 characters"
                      className="form-input pr-10"
                    />
                    <button
                      type="button"
                      onClick={() => setVisible(!visible)}
                      className="absolute inset-y-0 right-3 text-muted-foreground hover:text-foreground"
                      aria-label={visible ? "Hide password" : "Show password"}
                    >
                      {visible ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  </div>
                </Field>
              )}
              {mode === "login" && (
                <div className="-mt-1 flex justify-end">
                  <Link
                    to="/forgot-password"
                    className="text-xs text-muted-foreground hover:text-primary"
                  >
                    Forgot password?
                  </Link>
                </div>
              )}
              {mode === "login" && (
                <p className="rounded-md border border-border bg-surface px-3 py-2.5 text-[11px] leading-5 text-muted-foreground">
                  Preview sign-in: any valid email and password will create a
                  local demo session. This is not real authentication.
                </p>
              )}
              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting
                  ? "Please wait…"
                  : mode === "login"
                    ? "Sign in"
                    : mode === "register"
                      ? "Create account"
                      : "Send reset link"}
              </Button>
            </form>
          )}
          {mode !== "forgot" && (
            <p className="mt-6 text-center text-xs text-muted-foreground">
              {mode === "login" ? (
                <>
                  New to PlusOps?{" "}
                  <Link
                    className="text-foreground hover:text-primary"
                    to="/register"
                  >
                    Create an account
                  </Link>
                </>
              ) : (
                <>
                  Already have an account?{" "}
                  <Link
                    className="text-foreground hover:text-primary"
                    to="/login"
                  >
                    Sign in
                  </Link>
                </>
              )}
            </p>
          )}
          <p className="mt-10 text-center text-[10px] text-muted-foreground">
            Protected by PlusOps ·{" "}
            <Link to="/" className="hover:text-foreground">
              Privacy
            </Link>{" "}
            ·{" "}
            <Link to="/" className="hover:text-foreground">
              Terms
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}

function Field({
  label,
  error,
  children,
}: {
  label: string;
  error?: string;
  children: import("react").ReactNode;
}) {
  return (
    <label className="block text-xs font-medium">
      {label}
      <div className="mt-1.5">{children}</div>
      {error && (
        <span className="mt-1 block text-[11px] text-red-300">{error}</span>
      )}
    </label>
  );
}

export { AuthPage };
