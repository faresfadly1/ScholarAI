import { Suspense } from "react";
import { DiscoverPage } from "@/components/discover";
export default function Page() {
  return (
    <Suspense>
      <DiscoverPage />
    </Suspense>
  );
}
