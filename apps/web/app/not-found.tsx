import Link from "next/link";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <main className="page">
      <div className="state">
        <h1>We can’t find that page</h1>
        <p className="muted">The link may be old, or the item may have been deleted.</p>
        <Button asChild>
          <Link href="/dashboard">Go to Home</Link>
        </Button>
      </div>
    </main>
  );
}
