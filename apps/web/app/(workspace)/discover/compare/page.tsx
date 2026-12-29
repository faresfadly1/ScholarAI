import { Suspense } from "react";
import { CompareListings } from "@/components/scholarship-page";
export const metadata = { title: "Compare scholarships" };
export default function Page() {
  return (
    <Suspense>
      <CompareListings />
    </Suspense>
  );
}
