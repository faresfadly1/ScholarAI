"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { LoaderCircle } from "lucide-react";
import { api } from "@/lib/api";
import { fetchApplications } from "@/lib/applications";
import type { Analysis, Scholarship } from "@/types";
import { Button } from "./ui/button";

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
/** One button for the whole check: read the official requirements, compare them with the student's
 * documents, open the result. */
export function CheckEligibility({
  slug,
  scholarshipId,
  size,
  variant,
  text = "Check my eligibility",
}: {
  slug?: string | null;
  scholarshipId?: string | null;
  size?: "sm";
  variant?: "default" | "outline";
  text?: string;
}) {
  const router = useRouter(),
    client = useQueryClient();
  const mine = useQuery({ queryKey: ["applications"], queryFn: fetchApplications });
  const [step, setStep] = useState(""),
    [error, setError] = useState(""),
    [copy, setCopy] = useState<string | null>(null);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  if (mine.data && mine.data.documents.cv !== "Processed")
    return (
      <Button asChild size={size} variant={variant}>
        <Link href="/documents">
          {mine.data.documents.cv === "Processing"
            ? "Your CV is being read"
            : "Add your CV to check eligibility"}
        </Link>
      </Button>
    );
  async function run() {
    setError("");
    setStep("Reading the official requirements…");
    try {
      let id = scholarshipId || copy;
      if (!id) {
        id = (await api<Scholarship>(`/discovery/${slug}/add`, { method: "POST" })).id;
        setCopy(id);
      }
      let s = await api<Scholarship>(`/scholarships/${id}`);
      for (let i = 0; s.status === "Processing" && i < 120; i += 1) {
        await wait(1500);
        if (!alive.current) return;
        s = await api<Scholarship>(`/scholarships/${id}`);
      }
      if (s.status !== "Ready" || !s.requirements?.length) {
        router.push(`/scholarships/${id}`);
        return;
      }
      setStep("Comparing them with your documents…");
      const a = await api<Analysis>("/analyses", {
        method: "POST",
        body: JSON.stringify({ scholarship_id: id }),
      });
      client.invalidateQueries({ queryKey: ["applications"] });
      if (alive.current) router.push(`/analysis/${a.id}`);
    } catch (e) {
      setError((e as Error).message);
      setStep("");
    }
  }
  return (
    <>
      <Button size={size} variant={variant} disabled={!!step || mine.isLoading} onClick={run}>
        {step && <LoaderCircle className="spin" size={18} aria-hidden />}
        {step ? "Checking…" : text}
      </Button>
      {step && (
        <span className="hint" role="status">
          {step}
        </span>
      )}
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
    </>
  );
}
