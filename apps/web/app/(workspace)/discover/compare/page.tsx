import { Suspense } from "react";
import { ComparePage } from "@/components/discover";
export default function Page() {
  return (
    <Suspense>
      <ComparePage />
    </Suspense>
  );
}
