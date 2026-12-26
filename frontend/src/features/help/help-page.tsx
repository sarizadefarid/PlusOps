import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { Check, Copy, LifeBuoy, Mail } from "lucide-react";
import { PageHeader } from "@/components/ui/data-states";
import { Button } from "@/components/ui/button";
import { SUPPORT_EMAIL } from "@/lib/support";

const sections = [
  { id: "create-workspace", title: "Create a workspace" },
  { id: "create-project", title: "Create a project and API keys" },
  { id: "send-first-event", title: "Send your first event" },
  { id: "issues-alerts", title: "Issues and alerts" },
  { id: "team-access", title: "Invite your team" },
  { id: "faq", title: "Frequently asked questions" },
] as const;

const faqs: { question: string; answer: ReactNode }[] = [
  {
    question: "I lost an API key. Can I see it again?",
    answer:
      "No. Keys are stored only as a hash and shown once. Rotate the key on the project page to get a new one; the old key stops working immediately.",
  },
  {
    question: "Why don’t my events create an issue?",
    answer:
      "Issues are grouped from technical events with level error or fatal. Custom events and info/warning levels are stored as events only.",
  },
  {
    question: "Why can’t I see a button or a page?",
    answer:
      "Your role in the workspace decides what you can do. Ask a workspace owner or admin to change your role in Settings → Members.",
  },
  {
    question: "Which time zone are the charts in?",
    answer: "Times are shown in your browser’s time zone; chart buckets are calculated in UTC.",
  },
  {
    question: "I didn’t receive the verification or invitation email.",
    answer:
      "Check your spam folder first. You can request a new verification email from the sign-in page; invitations can be resent by a workspace admin.",
  },
];

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), 1500);
    return () => window.clearTimeout(timer);
  }, [copied]);
  return (
    <Button
      variant="secondary"
      size="sm"
      aria-label={copied ? "Copied" : label}
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => setCopied(true));
      }}
    >
      {copied ? <Check size={13} /> : <Copy size={13} />}
      {copied ? "Copied" : "Copy"}
    </Button>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-20 rounded-lg border border-border bg-surface p-4 sm:p-5">
      <h2 id={`${id}-title`} className="text-sm font-medium">
        {title}
      </h2>
      <div className="mt-2 space-y-2 text-xs leading-5 text-muted-foreground">{children}</div>
    </section>
  );
}

function HelpPage() {
  const location = useLocation();
  const origin = typeof window === "undefined" ? "https://your-plusops-host" : window.location.origin;
  const curl = [
    `curl -X POST ${origin}/api/v1/ingest/events/ \\`,
    `  -H "X-API-Key: <your project API key>" \\`,
    `  -H "Content-Type: application/json" \\`,
    `  -d '{"event_type": "checkout_failed", "category": "technical", "level": "error", "message": "Payment gateway timeout"}'`,
  ].join("\n");

  // Anchor links (e.g. /help#send-first-event) scroll once the page renders.
  useEffect(() => {
    if (!location.hash) return;
    document.getElementById(location.hash.slice(1))?.scrollIntoView({ block: "start" });
  }, [location.hash]);

  return (
    <div>
      <PageHeader
        title="Help & Support"
        description="Get set up, find answers and reach the PlusOps team."
        actions={
          <a
            href={`mailto:${SUPPORT_EMAIL}`}
            className="inline-flex h-8 items-center gap-1.5 rounded-md bg-primary px-3 text-xs font-medium text-primary-foreground"
          >
            <Mail size={14} aria-hidden="true" />
            Contact support
          </a>
        }
      />
      <div className="mt-6 grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        <nav aria-label="Help topics" className="lg:sticky lg:top-20 lg:self-start">
          <ul className="flex gap-1 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible">
            {sections.map((section) => (
              <li key={section.id} className="shrink-0">
                <a
                  href={`#${section.id}`}
                  className="block rounded-md px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-surface-hover hover:text-foreground"
                >
                  {section.title}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div className="min-w-0 space-y-4">
          <Section id="create-workspace" title="Create a workspace">
            <p>
              A workspace holds your projects, issues, alerts and team. Open the workspace switcher at the top of the
              sidebar and choose <strong className="text-foreground">Create workspace</strong>. You become its owner.
            </p>
          </Section>
          <Section id="create-project" title="Create a project and API keys">
            <p>
              Go to <Link to="/projects" className="text-primary">Projects</Link> and choose{" "}
              <strong className="text-foreground">Create project</strong>. Each project gets production, staging and
              development environments, each with its own API key.
            </p>
            <p>Keys are shown only once. Store them in your application’s secret configuration, never in client-side code.</p>
          </Section>
          <Section id="send-first-event" title="Send your first event">
            <p>Send events from your backend with the environment’s API key in the <code className="text-foreground">X-API-Key</code> header:</p>
            <div className="overflow-hidden rounded-md border border-border bg-background">
              <div className="flex items-center justify-between border-b border-border px-3 py-1.5">
                <span className="text-[11px] text-muted-foreground">curl</span>
                <CopyButton text={curl} label="Copy curl example" />
              </div>
              <pre className="overflow-x-auto p-3 font-mono text-[11px] leading-5 text-foreground">{curl}</pre>
            </div>
            <p>
              <code className="text-foreground">category</code> is <code>technical</code> or <code>custom</code>; technical
              events need a <code>level</code> (fatal, error, warning, info or debug). Up to 100 events can be sent at once
              to <code className="text-foreground">/api/v1/ingest/events/batch/</code> as{" "}
              <code>{'{"events": [...]}'}</code>.
            </p>
          </Section>
          <Section id="issues-alerts" title="Issues and alerts">
            <p>
              Error and fatal events are grouped into <Link to="/issues" className="text-primary">issues</Link> by
              fingerprint. Resolve, ignore or reprioritise them from the issue page.
            </p>
            <p>
              <Link to="/alerts" className="text-primary">Alert rules</Link> notify email or webhook channels when error
              counts or rates cross a threshold. Webhook requests carry an <code>X-PlusOps-Signature</code> header you can
              verify with the channel’s signing secret.
            </p>
          </Section>
          <Section id="team-access" title="Invite your team">
            <p>
              Owners and admins invite people from <Link to="/settings/members" className="text-primary">Settings → Members</Link>.
              Invitees accept from the link in their email after signing in with the invited address.
            </p>
          </Section>
          <Section id="faq" title="Frequently asked questions">
            <div className="divide-y divide-border">
              {faqs.map((faq) => (
                <details key={faq.question} className="group py-2">
                  <summary className="cursor-pointer list-none rounded text-xs font-medium text-foreground marker:hidden">
                    {faq.question}
                  </summary>
                  <p className="mt-1.5">{faq.answer}</p>
                </details>
              ))}
            </div>
          </Section>
          <section aria-label="Contact support" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface p-4 sm:p-5">
            <div className="flex items-start gap-3">
              <span className="grid size-8 shrink-0 place-items-center rounded-md bg-surface-hover">
                <LifeBuoy size={16} className="text-primary" aria-hidden="true" />
              </span>
              <div>
                <h2 className="text-sm font-medium">Still stuck?</h2>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  Email <span className="text-foreground">{SUPPORT_EMAIL}</span> with your workspace name and what you tried.
                </p>
              </div>
            </div>
            <a
              href={`mailto:${SUPPORT_EMAIL}`}
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border px-3 text-xs text-muted-foreground hover:text-foreground"
            >
              <Mail size={14} aria-hidden="true" />
              Email support
            </a>
          </section>
        </div>
      </div>
    </div>
  );
}

export { HelpPage };
