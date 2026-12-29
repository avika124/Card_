import { useMemo, useState } from "react";

import { TabIntro } from "@/app/SectionTabs";

import { Button } from "@/components/ui/button";
import { SearchInput } from "@/components/ui/controls";
import { Callout, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Select } from "@/components/ui/field";
import { Toolbar } from "@/components/ui/section";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { toast } from "@/components/ui/toast";
import { api } from "@/lib/api/client";
import type { AuditEntry } from "@/lib/api/types";
import { formatDateTime, plural } from "@/lib/format";

import { useAuditChain, useAuditLog } from "./api";
import { actionLabel, detailText } from "./labels";

const NONE: AuditEntry[] = [];

export default function AuditLogPage() {
  const log = useAuditLog();
  const chain = useAuditChain();
  const [search, setSearch] = useState("");
  const [action, setAction] = useState("all");
  const [exporting, setExporting] = useState(false);

  const entries = log.data ?? NONE;
  const actions = useMemo(() => [...new Set(entries.map((entry) => entry.action))].sort((a, b) => actionLabel(a).localeCompare(actionLabel(b))), [entries]);
  const needle = search.trim().toLowerCase();
  const shown = entries.filter(
    (entry) =>
      (action === "all" || entry.action === action) &&
      (!needle || [entry.user_email ?? "", detailText(entry), actionLabel(entry.action), entry.entity_type].some((text) => text.toLowerCase().includes(needle))),
  );

  async function exportLog() {
    setExporting(true);
    try {
      await api.downloadJson("/analytics/export/audit-log", "complyline-audit-log.json");
    } catch (cause) {
      toast.error("Could not export the audit log", cause instanceof Error ? cause.message : undefined);
    } finally {
      setExporting(false);
    }
  }

  return (
    <>
      <TabIntro
        actions={
          <Button onClick={exportLog} loading={exporting}>
            Export
          </Button>
        }
      >
        A record of who did what, and when. Entries cannot be edited or removed.{" "}
        {chain.data?.intact && (
          <span className="text-ink">
            Checked just now: all {plural(chain.data.sealed_entries, "sealed entry is", "sealed entries are")} in place and unchanged.
          </span>
        )}
      </TabIntro>
      {chain.data && !chain.data.intact && (
        <Callout tone="danger" title="The audit log has been altered" className="mb-6">
          {chain.data.problem?.detail} Entries are sealed in a chain, so this means the record was changed outside the
          application. Tell your administrator and your hosting provider before relying on it.
        </Callout>
      )}
        <Toolbar>
          <p className="mr-auto text-sm text-ink-2" aria-live="polite">
            {log.isSuccess ? `${plural(shown.length, "entry", "entries")}${entries.length >= 500 ? " (the latest 500 are shown; export for more)" : ""}` : " "}
          </p>
          <Select aria-label="Filter by action" value={action} onChange={(event) => setAction(event.target.value)} className="w-56">
            <option value="all">All actions</option>
            {actions.map((name) => (
              <option key={name} value={name}>
                {actionLabel(name)}
              </option>
            ))}
          </Select>
          <SearchInput value={search} onChange={setSearch} label="Search the audit log" placeholder="Search person or detail" className="w-full sm:w-64" />
        </Toolbar>
        {log.isPending ? (
          <SkeletonRows rows={8} />
        ) : log.isError ? (
          <ErrorState what="the audit log" error={log.error} onRetry={() => log.refetch()} />
        ) : entries.length === 0 ? (
          <EmptyState title="No activity recorded yet" />
        ) : shown.length === 0 ? (
          <EmptyState title="Nothing matches" description="Try another action, or clear the search." />
        ) : (
          <Table>
            <caption className="sr-only">Audit log entries, newest first</caption>
            <THead>
              <tr>
                <Th>When</Th>
                <Th>Who</Th>
                <Th>What</Th>
                <Th className="hidden @3xl:table-cell">Detail</Th>
                <Th className="hidden @5xl:table-cell">From</Th>
              </tr>
            </THead>
            <tbody>
              {shown.map((entry) => (
                <Tr key={entry.id}>
                  <Td className="tabular whitespace-nowrap">{formatDateTime(entry.timestamp)}</Td>
                  <Td className="max-w-56 truncate">{entry.user_email ?? <span className="text-ink-3">System</span>}</Td>
                  <Td className="font-medium whitespace-nowrap text-ink">{actionLabel(entry.action)}</Td>
                  <Td className="hidden max-w-0 min-w-40 truncate @3xl:table-cell" title={detailText(entry)}>
                    {detailText(entry) || <span className="text-ink-3">—</span>}
                  </Td>
                  <Td className="tabular hidden whitespace-nowrap @5xl:table-cell">{entry.ip_address || "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
    </>
  );
}
