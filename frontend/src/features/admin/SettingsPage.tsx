import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/feedback";
import { Facts } from "@/components/ui/layout";
import { Section, SectionBody, SectionHeader, textLink } from "@/components/ui/section";
import { useUser } from "@/lib/auth";

import { useTestSlack } from "./api";

export default function SettingsPage() {
  const user = useUser();
  const slack = useTestSlack();

  return (
    <div className="max-w-3xl space-y-10">
      <Section>
        <SectionHeader title="Organisation" />
        <SectionBody>
          <Facts
            items={[
              { label: "Name", value: user.company },
              { label: "Scope", value: "US consumer credit cards" },
            ]}
          />
        </SectionBody>
      </Section>

      <Section>
        <SectionHeader title="Sign-in rules" description="These apply to everyone and cannot be relaxed." />
        <SectionBody>
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-ink-2">
            <li>Passwords must be at least 12 characters.</li>
            <li>Five wrong passwords lock an account for 15 minutes.</li>
            <li>A password set by an administrator must be replaced at the next sign-in.</li>
            <li>Resetting a password signs that person out everywhere.</li>
          </ul>
          <p className="mt-4 text-sm">
            <Link to="/settings/people" className={textLink}>
              Manage people
            </Link>
          </p>
        </SectionBody>
      </Section>

      <Section>
        <SectionHeader
          title="Slack notifications"
          description="New submissions, decisions and regulator page changes can be posted to a Slack channel. The channel is set on the server with SLACK_WEBHOOK_URL."
        />
        <SectionBody className="space-y-4">
          <Button loading={slack.isPending} onClick={() => slack.mutate()}>
            Send a test message
          </Button>
          <div aria-live="polite">
            {slack.isError && <Callout tone="danger">{slack.error.message}</Callout>}
            {slack.data?.ok === true && <Callout tone="success">The test message was sent. Check the Slack channel.</Callout>}
            {slack.data?.ok === false && (
              <Callout tone="warning" title="The test message was not sent">
                Slack is not set up for this deployment, or the address is no longer valid. Set SLACK_WEBHOOK_URL in the
                server&apos;s environment, then try again.
              </Callout>
            )}
          </div>
        </SectionBody>
      </Section>
    </div>
  );
}
