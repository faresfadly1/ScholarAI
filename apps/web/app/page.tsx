import Link from "next/link";
import { Logo } from "@/components/shell";
import { Button } from "@/components/ui/button";

const EXAMPLE = [
  { tone: "tone-good", status: "Met", text: "Bachelor’s degree in a related subject" },
  { tone: "tone-bad", status: "Not met", text: "IELTS 6.5 or higher. Your certificate shows 6.0" },
  { tone: "tone-due", status: "Missing", text: "Second recommendation letter" },
];
export default function Home() {
  const pagesPreview = process.env.GITHUB_PAGES === "true";
  const base = pagesPreview
    ? (process.env.NEXT_PUBLIC_APP_URL || "https://scholarai-indol.vercel.app").replace(/\/$/, "")
    : "";
  return (
    <div className="front">
      <header className="front-top">
        <Logo />
        <Link href={`${base}/login`}>{pagesPreview ? "Open ScholarAI" : "Sign in"}</Link>
      </header>
      <main>
        <section className="front-hero">
          <h1>Find scholarships you can actually apply for</h1>
          <p>
            Search scholarships checked on their official pages, compare the requirements with your
            own CV, and see what is still missing before the deadline.
          </p>
          <div className="actions">
            <Button asChild>
              <Link href={`${base}/register`}>Create a free account</Link>
            </Button>
            <Button asChild variant="outline">
              <Link href={`${base}/login?demo=1`}>Try the demo</Link>
            </Button>
          </div>
        </section>
        <section className="front-section" aria-labelledby="example">
          <div>
            <h2 id="example">What you get</h2>
            <p className="muted">A made-up example of one result</p>
          </div>
          <ul className="entries">
            {EXAMPLE.map((e) => (
              <li key={e.text} className="entry">
                <strong className={e.tone}>{e.status}</strong>
                <span className="entry-main">{e.text}</span>
              </li>
            ))}
          </ul>
        </section>
        <section className="front-section" aria-labelledby="how">
          <h2 id="how">How it works</h2>
          <ol className="steps">
            <li>
              <div>
                <strong>Add your CV</strong>
                <p className="muted">PDF, Word or a photo. Only you can open it.</p>
              </div>
            </li>
            <li>
              <div>
                <strong>Pick a scholarship</strong>
                <p className="muted">From the search, or from any official link or file.</p>
              </div>
            </li>
            <li>
              <div>
                <strong>See where you stand</strong>
                <p className="muted">
                  Every requirement is quoted next to the line in your documents that answers it.
                </p>
              </div>
            </li>
          </ol>
        </section>
      </main>
      <footer className="front-footer">
        <span>ScholarAI checks requirements. It does not predict or promise admission.</span>
        <span>Free to use</span>
      </footer>
    </div>
  );
}
