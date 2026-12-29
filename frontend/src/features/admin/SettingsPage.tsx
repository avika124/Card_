import { Send } from "lucide-react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Callout } from "@/components/ui/feedback";
import { Facts, Page, PageHeader } from "@/components/ui/layout";
import { useUser } from "@/lib/auth";

import { useTestSlack } from "./api";

export default function SettingsPage() {
  const user = useUser();
  const slack = useTestSlack();

  return (
    <Page narrow>
      <PageHeader title="Settings" description="How ComplyLine is set up for your organisation." />
      <div className="space-y-6">
        <Card>
          <CardHeader title="Organisation" />
          <CardBody>
            <Facts
              items={[
                { label: "Name", value: user.company },
                { label: "Scope", value: "US consumer credit cards" },
              ]}
            />
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Sign-in rules" description="These apply to everyone and cannot be relaxed." />
          <CardBody>
            <ul className="list-disc space-y-1.5 pl-5 text-sm text-ink-2">
              <li>Passwords must be at least 12 characters.</li>
              <li>Five wrong passwords lock an account for 15 minutes.</li>
              <li>A password set by an administrator must be replaced at the next sign-in.</li>
              <li>Resetting a password signs that person out everywhere.</li>
            </ul>
            <Button asChild className="mt-4" size="sm">
              <Link to="/admin/users">Manage users</Link>
            </Button>
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title="Slack notifications"
            description="New submissions, decisions and regulator page changes can be posted to a Slack channel. The channel is set on the server with SLACK_WEBHOOK_URL."
          />
          <CardBody className="space-y-4">
            <Button loading={slack.isPending} onClick={() => slack.mutate()}>
              {!slack.isPending && <Send />}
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
          </CardBody>
        </Card>
      </div>
    </Page>
  );
}
