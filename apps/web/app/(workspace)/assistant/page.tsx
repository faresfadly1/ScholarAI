import { Suspense } from "react";
import { GroundedAssistant } from "@/components/grounded-assistant";
export default function Page() {
  return (
    <Suspense>
      <GroundedAssistant />
    </Suspense>
  );
}
