import { Suspense } from "react";
import { AssistantPage } from "@/components/chat";
export const metadata = { title: "AI assistant" };
export default function Page() {
  return (
    <Suspense>
      <AssistantPage />
    </Suspense>
  );
}
