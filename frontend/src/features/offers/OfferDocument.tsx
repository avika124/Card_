import { Fragment } from "react";

import type { OfferBlock, OfferDocument as Doc } from "@/lib/api/types";
import { cn } from "@/lib/cn";

const SOURCE_NOTE: Partial<Record<OfferBlock["source"], string>> = { house: "Your wording", ai: "Drafted by AI" };

function Missing() {
  return <span className="font-sans text-sm font-medium text-danger-700">A figure this wording needs has not been entered.</span>;
}

function Body({ block }: { block: OfferBlock }) {
  return block.text ? <>{block.text}</> : <Missing />;
}

function RatesTable({ blocks }: { blocks: OfferBlock[] }) {
  let group = "";
  let parent = "";
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[30rem] border-collapse border border-line-strong text-left">
        <caption className="sr-only">Rates and fees</caption>
        <tbody>
          {blocks.map((block) => {
            const newGroup = block.group !== group;
            const newParent = block.parent !== parent && block.parent !== "";
            group = block.group;
            parent = block.parent;
            return (
              <Fragment key={block.key}>
                {newGroup && (
                  <tr>
                    <th colSpan={2} scope="colgroup" className="border border-line-strong bg-sunken px-3 py-2 font-sans text-sm font-semibold text-ink">
                      {block.group}
                    </th>
                  </tr>
                )}
                {newParent && (
                  <tr>
                    <th colSpan={2} scope="colgroup" className="border border-line-strong px-3 py-1.5 font-sans text-xs font-semibold text-ink-2">
                      {block.parent}
                    </th>
                  </tr>
                )}
                <tr>
                  <th scope="row" className="w-2/5 border border-line-strong px-3 py-2 align-top font-sans text-sm font-semibold text-ink">
                    {block.label}
                  </th>
                  <td className="border border-line-strong px-3 py-2 align-top text-[0.9375rem] leading-relaxed text-ink">
                    <Body block={block} />
                  </td>
                </tr>
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** The offer as it will read: the letter, the rates and fees table, the rewards summary and the notices. */
export function OfferDocument({ document, className }: { document: Doc; className?: string }) {
  return (
    <article aria-label="The offer as it will read" className={cn("border border-line bg-surface px-6 py-6 font-serif text-ink", className)}>
      <p className="text-xl font-semibold">{document.name || "Untitled card"}</p>
      <p className="font-sans text-xs text-ink-3">{document.issuer}</p>
      {document.sections.map((section) => (
        <section key={section.key} className="mt-6">
          {section.key !== "letter" && section.key !== "below" && <h3 className="mb-3 font-sans text-xs font-semibold tracking-wide text-ink-3 uppercase">{section.title}</h3>}
          {section.key === "table" ? (
            <RatesTable blocks={section.blocks} />
          ) : (
            <div className="space-y-3">
              {section.blocks.map((block) => (
                <p key={block.key} className={cn("text-[1.0625rem] leading-[1.7]", block.key === "headline" && "text-2xl leading-snug font-semibold", section.key === "notices" && "text-[0.9375rem]")}>
                  <Body block={block} />
                  {SOURCE_NOTE[block.source] && block.text && <span className="ml-2 font-sans text-2xs whitespace-nowrap text-ink-3">{SOURCE_NOTE[block.source]}</span>}
                </p>
              ))}
            </div>
          )}
        </section>
      ))}
    </article>
  );
}
