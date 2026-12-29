import { Suspense } from "react";
import { DiscoverPage } from "@/components/discover";
export const metadata = { title: "Discover" };
export default function Page() {
  return (
    <Suspense>
      <DiscoverPage />
    </Suspense>
  );
}
