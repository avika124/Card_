import type { CheckGroup, OfferCheck, OfferOptions } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";

const WORD: Record<OfferCheck["status"], { text: string; className: string }> = {
  fail: { text: "Fails", className: "text-danger-700" },
  confirm: { text: "To confirm", className: "text-warning-700" },
  pass: { text: "Passes", className: "text-success-700" },
};

export function CheckItem({ check }: { check: OfferCheck }) {
  const word = WORD[check.status];
  return (
    <li className="py-3">
      <p className="flex flex-wrap items-baseline gap-x-3 text-sm">
        <span className={cn("w-20 shrink-0 font-semibold", word.className)}>{word.text}</span>
        <span className="min-w-0 flex-1 font-medium text-ink">{check.label}</span>
      </p>
      <p className="mt-0.5 text-sm text-ink-2 sm:pl-[5.75rem]">{check.detail}</p>
      {check.citation && <p className="mt-0.5 text-xs text-ink-3 sm:pl-[5.75rem]">{check.citation}</p>}
    </li>
  );
}

/** Every check, by group. What passes is folded away so what needs attention is read first. */
export function CheckList({ checks, groups }: { checks: OfferCheck[]; groups: OfferOptions["check_groups"] }) {
  return (
    <div className="space-y-6">
      {groups.map((group) => {
        const mine = checks.filter((check) => check.group === (group.key as CheckGroup));
        if (mine.length === 0) return null;
        const open = mine.filter((check) => check.status !== "pass");
        const passed = mine.filter((check) => check.status === "pass");
        return (
          <section key={group.key} aria-label={group.label}>
            <h3 className="border-b border-line pb-1.5 text-sm font-semibold text-ink">{group.label}</h3>
            {open.length > 0 && (
              <ul className="divide-y divide-line">
                {open.map((check) => (
                  <CheckItem key={check.key} check={check} />
                ))}
              </ul>
            )}
            {passed.length > 0 && (
              <details className="group border-t border-line first:border-t-0">
                <summary className="cursor-pointer rounded-sm py-2.5 text-sm text-ink-2 hover:text-ink">
                  <span className="font-semibold text-success-700">
                    {plural(passed.length, "passes", "pass")}
                  </span>
                  <span className="ml-2 text-xs text-ink-3 group-open:hidden">Show</span>
                  <span className="ml-2 hidden text-xs text-ink-3 group-open:inline">Hide</span>
                </summary>
                <ul className="divide-y divide-line border-t border-line">
                  {passed.map((check) => (
                    <CheckItem key={check.key} check={check} />
                  ))}
                </ul>
              </details>
            )}
          </section>
        );
      })}
    </div>
  );
}
