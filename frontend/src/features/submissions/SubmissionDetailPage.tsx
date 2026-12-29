import { useParams } from "react-router-dom";

import { Workbench } from "./Workbench";

/** One document on the review screen, opened from the list of submissions. */
export default function SubmissionDetailPage() {
  const { id = "" } = useParams();
  return (
    <div className="h-[calc(100dvh-2.75rem)] min-h-96">
      <Workbench key={id} id={id} back={{ to: "/submissions", label: "Submissions" }} />
    </div>
  );
}
