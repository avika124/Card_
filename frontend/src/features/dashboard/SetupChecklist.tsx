import { useState } from "react";
import { Link } from "react-router-dom";

import { Section, SectionHeader, textLink } from "@/components/ui/section";
import { useUsers } from "@/features/admin/api";
import { useKnowledgeStats, useMemoryStats } from "@/features/knowledge/api";
import { useAuth, useUser } from "@/lib/auth";
import { cn } from "@/lib/cn";

interface Step {
  key: string;
  title: string;
  why: string;
  to: string;
  action: string;
  done: boolean;
}

const hiddenKey = (userId: string) => `complyline.setup-hidden.${userId}`;

function wasHidden(userId: string): boolean {
  try {
    return window.localStorage.getItem(hiddenKey(userId)) === "1";
  } catch {
    return false;
  }
}

/**
 * What a new organisation has to do before the product is useful, shown to reviewers until
 * it is all done. Each step is ticked from the real state of the system, not from a click.
 */
export function SetupChecklist({ hasSubmissions }: { hasSubmissions: boolean }) {
  const user = useUser();
  const { isAdmin } = useAuth();
  const knowledge = useKnowledgeStats();
  const memory = useMemoryStats();
  const users = useUsers({ enabled: isAdmin });
  const [hidden, setHidden] = useState(() => wasHidden(user.id));

  // Say nothing until every answer is in: a list that ticks itself off while loading is noise.
  if (hidden || !knowledge.isSuccess || !memory.isSuccess || (isAdmin && !users.isSuccess)) return null;

  const steps: Step[] = [
    {
      key: "regulations",
      title: "Load the regulations",
      why: "So that each finding can quote the rule it relies on.",
      to: "/library/regulations",
      action: "Open Regulations",
      done: knowledge.data.total_chunks > 0,
    },
    {
      key: "memory",
      title: "Add earlier communications",
      why: "So that new documents can be checked for contradictions with what the company has already said.",
      to: "/library/company-memory",
      action: "Open Company memory",
      done: memory.data.total > 0,
    },
  ];
  if (isAdmin) {
    steps.push({
      key: "people",
      title: "Add the people who will use it",
      why: "Submitters send documents; reviewers in Compliance and Legal decide on them.",
      to: "/settings/people",
      action: "Open People",
      done: (users.data ?? []).filter((person) => person.is_active).length > 1,
    });
  }
  steps.push({
    key: "first",
    title: "Submit a first document",
    why: "To see the findings, the highlighted wording and the decision step.",
    to: "/submit",
    action: "Submit a document",
    done: hasSubmissions,
  });

  const left = steps.filter((step) => !step.done).length;
  if (left === 0) return null;

  function hide() {
    try {
      window.localStorage.setItem(hiddenKey(user.id), "1");
    } catch {
      // Private browsing: it stays hidden for this visit only.
    }
    setHidden(true);
  }

  return (
    <Section className="mt-10" aria-label="Get set up">
      <SectionHeader
        title="Get set up"
        actions={
          <button type="button" className={cn(textLink, "text-ink-2 decoration-line-strong hover:decoration-ink")} onClick={hide}>
            Hide this list
          </button>
        }
      />
      <ol>
        {steps.map((step, index) => (
          <li key={step.key} className="flex flex-wrap items-baseline gap-x-6 gap-y-1 border-b border-line px-1 py-3.5">
            <span className="tabular w-4 shrink-0 text-sm text-ink-3" aria-hidden>
              {index + 1}
            </span>
            <span className="min-w-0 flex-1 basis-64">
              <span className={cn("block text-base font-medium", step.done ? "text-ink-3 line-through" : "text-ink")}>{step.title}</span>
              {!step.done && <span className="mt-0.5 block text-13 text-ink-3">{step.why}</span>}
            </span>
            {step.done ? (
              <span className="text-sm font-medium text-success-700">Done</span>
            ) : (
              <Link to={step.to} className={cn(textLink, "text-sm")}>
                {step.action}
              </Link>
            )}
          </li>
        ))}
      </ol>
    </Section>
  );
}
