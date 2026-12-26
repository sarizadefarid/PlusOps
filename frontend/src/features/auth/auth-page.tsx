import { cloneElement, isValidElement, useEffect, useId, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { Activity, ArrowLeft, Eye, EyeOff } from "lucide-react";
import { useAuth } from "@/app/providers/auth-provider";
import { Button, buttonStyles } from "@/components/ui/button";
import { authApi } from "@/services/api/auth";
import { normalizeApiError } from "@/services/api/errors";
import { cn, postLoginPath } from "@/lib/utils";

type Mode = "login" | "register" | "forgot" | "reset" | "verify";
type FormValues = {
  email: string;
  password: string;
  passwordConfirm: string;
  token: string;
};
/** Router state passed between auth pages. Never contains tokens or passwords. */
type AuthLocationState = { from?: string; email?: string; notice?: string } | null;

const copy: Record<Mode, { heading: string; subtitle: string; submit: string }> = {
  login: {
    heading: "Welcome back",
    subtitle: "Sign in to your PlusOps workspace.",
    submit: "Sign in",
  },
  register: {
    heading: "Create your account",
    subtitle: "Start monitoring your applications in minutes.",
    submit: "Create account",
  },
  forgot: {
    heading: "Reset your password",
    subtitle: "Enter your account email and we’ll send reset instructions.",
    submit: "Send reset link",
  },
  reset: {
    heading: "Choose a new password",
    subtitle: "Enter the reset token from the email we sent you and a new password.",
    submit: "Reset password",
  },
  verify: {
    heading: "Verify your email",
    subtitle: "Enter the verification token from the email we sent you.",
    submit: "Verify email",
  },
};

const fieldsByMode: Record<Mode, (keyof FormValues)[]> = {
  login: ["email", "password"],
  register: ["email", "password", "passwordConfirm"],
  forgot: ["email"],
  reset: ["email", "token", "password", "passwordConfirm"],
  verify: ["email", "token"],
};

/** Backend field names → form fields. */
const backendFields: Record<string, keyof FormValues> = {
  email: "email",
  password: "password",
  new_password: "password",
  password_confirm: "passwordConfirm",
  token: "token",
};

function schemaFor(mode: Mode) {
  return z
    .object({
      email: z.email("Enter a valid email address"),
      password: z.string(),
      passwordConfirm: z.string(),
      token: z.string(),
    })
    .superRefine((values, context) => {
      const fields = fieldsByMode[mode];
      if (mode === "login" && !values.password)
        context.addIssue({ code: "custom", path: ["password"], message: "Enter your password" });
      if (fields.includes("passwordConfirm")) {
        if (values.password.length < 8)
          context.addIssue({ code: "custom", path: ["password"], message: "Use at least 8 characters" });
        if (values.password !== values.passwordConfirm)
          context.addIssue({ code: "custom", path: ["passwordConfirm"], message: "Passwords do not match" });
      }
      if (fields.includes("token") && !values.token.trim())
        context.addIssue({ code: "custom", path: ["token"], message: "Paste the token from the email" });
    });
}

/**
 * Email links open /verify-email or /reset-password with ?email=…&token=….
 * Read them once, then drop them from the address bar (and so from history)
 * without a router navigation, which would remount the form.
 */
function useEmailLinkParams(mode: Mode) {
  const location = useLocation();
  const [params] = useState(() => {
    if (mode !== "verify" && mode !== "reset") return { email: "", token: "" };
    const search = new URLSearchParams(location.search);
    return { email: search.get("email")?.trim() ?? "", token: search.get("token")?.trim() ?? "" };
  });
  useEffect(() => {
    if (params.email || params.token) {
      window.history.replaceState(window.history.state, "", location.pathname);
    }
  }, [params, location.pathname]);
  return params;
}

function AuthPage({ mode }: { mode: Mode }) {
  // Remount on every navigation so form state and notices never leak between auth pages.
  const location = useLocation();
  return <AuthForm key={location.key} mode={mode} />;
}

function AuthForm({ mode }: { mode: Mode }) {
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as AuthLocationState;
  const { signIn, register } = useAuth();
  const [visible, setVisible] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [notice, setNotice] = useState<string | null>(state?.notice ?? null);
  const [formError, setFormError] = useState<string | null>(null);
  // Login 400 = bad credentials or unverified account (backend does not say which).
  const [loginRejected, setLoginRejected] = useState(false);
  const [resending, setResending] = useState(false);
  const fields = fieldsByMode[mode];
  const link = useEmailLinkParams(mode);
  const autoVerify = mode === "verify" && Boolean(link.email && link.token);
  const autoVerified = useRef(false);
  const {
    register: field,
    handleSubmit,
    setError,
    getValues,
    trigger,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schemaFor(mode)),
    defaultValues: {
      email: link.email || state?.email || "",
      password: "",
      passwordConfirm: "",
      token: link.token,
    },
  });

  /** Shows backend errors next to their fields; anything else goes in the form banner. */
  function showError(error: unknown) {
    const apiError = normalizeApiError(error);
    setLoginRejected(mode === "login" && apiError.status === 400);
    const unmapped: string[] = [];
    for (const [name, messages] of Object.entries(apiError.fieldErrors)) {
      const target = backendFields[name];
      if (target && fields.includes(target)) setError(target, { message: messages.join(" ") });
      else unmapped.push(...messages);
    }
    const hasFieldErrors = Object.keys(apiError.fieldErrors).length > 0;
    setFormError(unmapped.length ? unmapped.join(" ") : hasFieldErrors ? null : apiError.message);
  }

  const onSubmit = handleSubmit(async ({ email, password, passwordConfirm, token }) => {
    setFormError(null);
    setNotice(null);
    try {
      if (mode === "login") {
        await signIn({ email, password });
        navigate(postLoginPath(state), { replace: true });
      } else if (mode === "register") {
        const result = await register({ email, password, passwordConfirm });
        // The account stays inactive until verified: no sign-in here.
        navigate("/verify-email", { state: { email: result.user.email, notice: result.message } });
      } else if (mode === "verify") {
        const result = await authApi.verifyEmail(email, token.trim());
        navigate("/login", { state: { email, notice: result.message } });
      } else if (mode === "forgot") {
        // Same generic response whether or not the account exists.
        const result = await authApi.requestPasswordReset(email);
        setNotice(result.message);
        setSubmitted(true);
      } else {
        const result = await authApi.confirmPasswordReset(email, token.trim(), password);
        navigate("/login", { state: { email, notice: result.message } });
      }
    } catch (error) {
      showError(error);
    }
  });

  // A verification link carries everything needed: submit it once on arrival.
  useEffect(() => {
    if (!autoVerify || autoVerified.current) return;
    autoVerified.current = true;
    void onSubmit();
  }, [autoVerify, onSubmit]);

  async function resendVerification() {
    if (!(await trigger("email"))) return;
    setFormError(null);
    setNotice(null);
    setResending(true);
    try {
      const result = await authApi.resendVerification(getValues("email"));
      setNotice(result.message);
    } catch (error) {
      showError(error);
    } finally {
      setResending(false);
    }
  }

  const { heading, submit } = copy[mode];
  let { subtitle } = copy[mode];
  if (autoVerify) subtitle = "Confirming the address from your email link…";
  else if (mode === "reset" && link.token) subtitle = "Your reset link is filled in. Choose a new password.";
  const showBack = mode === "forgot" || mode === "reset" || mode === "verify";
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
          <h1 className="text-4xl font-semibold leading-tight tracking-[-.04em]">
            Know what broke.
            <br />
            Fix it before anyone asks.
          </h1>
          <p className="mt-4 max-w-md text-sm leading-6 text-muted-foreground">
            One clear view of errors, performance, and application health across
            every service you ship.
          </p>
          {/* What the product does, not live figures: this page has no data to show. */}
          <ul className="mt-10 space-y-3 text-sm text-muted-foreground">
            {[
              "Errors and events from every environment, grouped into issues",
              "Alert rules that notify your team by email or webhook",
              "Workspaces with roles, so each person sees what they need",
            ].map((item) => (
              <li key={item} className="flex items-start gap-2.5">
                <span className="mt-2 size-1.5 shrink-0 rounded-full bg-primary" aria-hidden="true" />
                {item}
              </li>
            ))}
          </ul>
        </div>
        <div className="relative z-10 text-xs text-muted-foreground">
          © {new Date().getFullYear()} PlusOps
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
          {showBack && (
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
              ? (notice ??
                "If an account exists for that address, reset instructions will arrive shortly.")
              : subtitle}
          </p>
          {mode === "forgot" && submitted ? (
            <div className="mt-7 space-y-2">
              <Link
                to="/reset-password"
                state={{ email: getValues("email") }}
                className={cn(buttonStyles(), "w-full")}
              >
                I have a reset token
              </Link>
              <Button
                variant="secondary"
                className="w-full"
                onClick={() => {
                  setNotice(null);
                  setSubmitted(false);
                }}
              >
                Send another link
              </Button>
            </div>
          ) : (
            <form onSubmit={onSubmit} className="mt-7 space-y-4" noValidate>
              {notice && (
                <p
                  role="status"
                  className="rounded-md border border-emerald-400/25 bg-emerald-400/10 px-3 py-2.5 text-xs leading-5 text-emerald-200"
                >
                  {notice}
                </p>
              )}
              {formError && (
                <div
                  role="alert"
                  className="rounded-md border border-red-400/25 bg-red-400/10 px-3 py-2.5 text-xs leading-5 text-red-200"
                >
                  {formError}
                  {loginRejected && (
                    <>
                      {" "}
                      <Link
                        to="/verify-email"
                        state={{ email: getValues("email") }}
                        className="underline hover:text-foreground"
                      >
                        Verify your email
                      </Link>
                    </>
                  )}
                </div>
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
              {fields.includes("token") && (
                <Field
                  label={mode === "verify" ? "Verification token" : "Reset token"}
                  error={errors.token?.message}
                >
                  <input
                    autoComplete="one-time-code"
                    spellCheck={false}
                    {...field("token")}
                    placeholder="Paste the token from the email"
                    className="form-input font-mono"
                  />
                </Field>
              )}
              {fields.includes("password") && (
                <Field
                  label={mode === "reset" ? "New password" : "Password"}
                  error={errors.password?.message}
                >
                  <div className="relative">
                    <input
                      type={visible ? "text" : "password"}
                      autoComplete={mode === "login" ? "current-password" : "new-password"}
                      aria-invalid={errors.password ? true : undefined}
                      {...field("password")}
                      placeholder={mode === "login" ? "Your password" : "At least 8 characters"}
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
              {fields.includes("passwordConfirm") && (
                <Field label="Confirm password" error={errors.passwordConfirm?.message}>
                  <input
                    type={visible ? "text" : "password"}
                    autoComplete="new-password"
                    {...field("passwordConfirm")}
                    placeholder="Repeat the password"
                    className="form-input"
                  />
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
              <Button type="submit" className="w-full" disabled={isSubmitting || resending}>
                {isSubmitting ? "Please wait…" : submit}
              </Button>
              {mode === "verify" && (
                <Button
                  variant="secondary"
                  className="w-full"
                  disabled={isSubmitting || resending}
                  onClick={() => void resendVerification()}
                >
                  {resending ? "Sending…" : "Resend verification email"}
                </Button>
              )}
              {mode === "forgot" && (
                <p className="text-center text-xs text-muted-foreground">
                  Already have a token?{" "}
                  <Link
                    to="/reset-password"
                    className="text-foreground hover:text-primary"
                  >
                    Reset your password
                  </Link>
                </p>
              )}
            </form>
          )}
          {(mode === "login" || mode === "register") && (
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
  const errorId = useId();
  // The field's control is marked invalid and points at its message, so screen
  // readers announce the error with the field (not only visually).
  const control =
    isValidElement<Record<string, unknown>>(children) &&
    (children.type === "input" || children.type === "select" || children.type === "textarea")
    ? cloneElement(children, {
        "aria-invalid": error ? true : undefined,
        "aria-describedby": error ? errorId : undefined,
      })
    : children;
  return (
    <label className="block text-xs font-medium">
      {label}
      <div className="mt-1.5">{control}</div>
      {error && (
        <span id={errorId} role="alert" className="mt-1 block text-xs text-red-300">
          {error}
        </span>
      )}
    </label>
  );
}

export { AuthPage };
