import { FileSearch } from "lucide-react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/feedback";

export default function NotFound() {
  return (
    <EmptyState
      icon={FileSearch}
      title="Page not found"
      description="The address may be mistyped, or the page may have moved."
      action={
        <Button asChild variant="primary">
          <Link to="/">Go to the dashboard</Link>
        </Button>
      }
      className="py-24"
    />
  );
}
