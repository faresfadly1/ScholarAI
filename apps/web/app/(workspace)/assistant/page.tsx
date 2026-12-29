import { Suspense } from "react";
import { AskPage } from "@/components/ask";
export default function Page() {
  return (
    <Suspense>
      <AskPage />
    </Suspense>
  );
}
