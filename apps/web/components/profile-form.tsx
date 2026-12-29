"use client";
import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Profile } from "@/types";
import { ProfileHeader } from "./profile-nav";
import { Button } from "./ui/button";
import { ErrorState, Loading, PageHeader } from "./ui/common";

export function ProfilePage({ onboarding = false }: { onboarding?: boolean }) {
  const q = useQuery({
    queryKey: ["profile"],
    queryFn: () => api<{ data: Profile; version: number }>("/profile"),
  });
  return (
    <>
      {onboarding ? (
        <PageHeader
          title="Tell us what you are looking for"
          description="You can change this at any time."
        >
          <Button asChild variant="ghost">
            <Link href="/dashboard">Skip for now</Link>
          </Button>
        </PageHeader>
      ) : (
        <ProfileHeader />
      )}
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={q.error} retry={() => q.refetch()} />
      ) : (
        q.data && <ProfileEditor data={q.data.data} onboarding={onboarding} />
      )}
    </>
  );
}

const LINES = ["research", "experience"];
const LISTS = [
  "skills",
  "research",
  "experience",
  "courses",
  "target_fields",
  "preferred_countries",
] as const;
type ListKey = (typeof LISTS)[number];
const number = (v: number | null | undefined) =>
  v === undefined || v === null || Number.isNaN(v) ? null : v;

function ProfileEditor({ data, onboarding }: { data: Profile; onboarding: boolean }) {
  const router = useRouter(),
    client = useQueryClient();
  const { register, handleSubmit } = useForm<Profile>({
    defaultValues: {
      ...data,
      gpa_scale: data.gpa_scale || 4,
      target_degree: data.target_degree || "Master's",
    },
  });
  const [lists, setLists] = useState(
    () =>
      Object.fromEntries(
        LISTS.map((k) => [
          k,
          ((data[k] as string[] | undefined) || []).join(LINES.includes(k) ? "\n" : ", "),
        ]),
      ) as Record<ListKey, string>,
  );
  const save = useMutation({
    mutationFn: (v: Profile) =>
      api("/profile", {
        method: "PUT",
        body: JSON.stringify({
          ...v,
          ...Object.fromEntries(
            LISTS.map((k) => [
              k,
              lists[k]
                .split(LINES.includes(k) ? "\n" : ",")
                .map((s) => s.trim())
                .filter(Boolean),
            ]),
          ),
          gpa: number(v.gpa),
          gpa_scale: number(v.gpa_scale) ?? 4,
          english_score: number(v.english_score),
          graduation_year: number(v.graduation_year),
          date_of_birth: v.date_of_birth || null,
          graduation_date: v.graduation_date || null,
          test_date: v.test_date || null,
        }),
      }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["profile"] });
      if (onboarding) router.push("/documents");
    },
  });
  const list = (key: ListKey, title: string, placeholder: string) => {
    const props = {
      value: lists[key],
      placeholder,
      onChange: (e: { target: { value: string } }) => setLists({ ...lists, [key]: e.target.value }),
    };
    return LINES.includes(key) ? (
      <label>
        {title}, one per line
        <textarea rows={4} {...props} />
      </label>
    ) : (
      <label>
        {title}, separated by commas
        <input {...props} />
      </label>
    );
  };
  const goal = (
    <fieldset>
      <legend>What I am looking for</legend>
      <div className="form-grid">
        <label>
          Study level
          <select {...register("target_degree")}>
            <option>Master&apos;s</option>
            <option>PhD</option>
            <option>Bachelor&apos;s</option>
          </select>
        </label>
        {list("target_fields", "Subjects", "Data science, energy")}
      </div>
      {list("preferred_countries", "Countries", "Germany, Türkiye, South Korea")}
    </fieldset>
  );
  const nationality = (
    <label>
      Nationality
      <input {...register("nationality")} placeholder="Egypt" />
    </label>
  );
  const birth = (
    <label>
      Date of birth
      <input {...register("date_of_birth")} type="date" autoComplete="bday" />
    </label>
  );
  return (
    <form className="form" onSubmit={handleSubmit((v) => save.mutate(v))}>
      {!onboarding && (
        <p className="hint">
          Your <Link href="/documents">documents</Link> count first. What you type here is used when
          no document shows it.
        </p>
      )}
      {onboarding ? (
        <>
          {goal}
          <fieldset>
            <legend>About me</legend>
            <div className="form-grid">
              {nationality}
              {birth}
            </div>
            <p className="hint">Some scholarships have age or nationality rules.</p>
          </fieldset>
        </>
      ) : (
        <>
          <fieldset>
            <legend>About me</legend>
            <div className="form-grid">
              <label>
                Full name
                <input {...register("full_name")} autoComplete="name" />
              </label>
              {birth}
              {nationality}
              <label>
                Country I live in
                <input {...register("country_of_residence")} placeholder="Türkiye" />
              </label>
            </div>
          </fieldset>
          {goal}
          <fieldset>
            <legend>Education</legend>
            <div className="form-grid">
              <label>
                University
                <input {...register("university")} />
              </label>
              <label>
                Degree
                <input {...register("degree")} placeholder="Bachelor of Engineering" />
              </label>
              <label>
                Subject
                <input {...register("field_of_study")} placeholder="Computer engineering" />
              </label>
              <label>
                Graduation date (or expected)
                <input {...register("graduation_date")} type="date" />
              </label>
              <label>
                GPA
                <input
                  {...register("gpa", { valueAsNumber: true })}
                  type="number"
                  inputMode="decimal"
                  min="0"
                  step="0.01"
                />
              </label>
              <label>
                Highest possible GPA
                <input
                  {...register("gpa_scale", { valueAsNumber: true })}
                  type="number"
                  inputMode="decimal"
                  min="1"
                  max="100"
                  step="0.01"
                />
              </label>
              <label>
                Graduation year
                <input
                  {...register("graduation_year", { valueAsNumber: true })}
                  type="number"
                  inputMode="numeric"
                  min="1900"
                  max="2200"
                />
              </label>
            </div>
            {list("courses", "Relevant courses", "Machine learning, linear algebra")}
          </fieldset>
          <fieldset>
            <legend>English test</legend>
            <div className="form-grid">
              <label>
                Test
                <select {...register("english_test")}>
                  <option value="">None yet</option>
                  <option>TOEFL</option>
                  <option>IELTS</option>
                  <option>Other</option>
                </select>
              </label>
              <label>
                Total score
                <input
                  {...register("english_score", { valueAsNumber: true })}
                  type="number"
                  inputMode="decimal"
                  min="0"
                  max="120"
                  step="0.5"
                />
              </label>
              <label>
                Test date
                <input {...register("test_date")} type="date" />
              </label>
            </div>
          </fieldset>
          <fieldset>
            <legend>Skills and experience</legend>
            {list("skills", "Skills", "Python, statistics, Docker")}
            {list("research", "Research and publications", "")}
            {list("experience", "Jobs, internships and volunteering", "")}
          </fieldset>
        </>
      )}
      {save.error && (
        <p className="error-message" role="alert">
          {save.error.message}
        </p>
      )}
      <div className="form-save">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? "Saving…" : onboarding ? "Save and continue" : "Save profile"}
        </Button>
        {save.isSuccess && !onboarding && (
          <span className="success-text" role="status">
            Saved
          </span>
        )}
      </div>
    </form>
  );
}
