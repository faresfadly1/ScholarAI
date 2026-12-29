"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { api, downloadJson } from "@/lib/api";
import type { Auth, Profile } from "@/types";
import { Button } from "./ui/button";
import { ProfileHeader } from "./profile-nav";
import { useSignOut } from "./shell";
import { Modal, More } from "./ui/common";

export function SettingsPage() {
  const client = useQueryClient(),
    router = useRouter(),
    signOut = useSignOut();
  const [confirmation, setConfirmation] = useState(""),
    [deleting, setDeleting] = useState(false);
  const profile = useQuery({
    queryKey: ["profile"],
    queryFn: () => api<{ data: Profile; gemini_available: boolean }>("/profile"),
  });
  const preference = useMutation({
    mutationFn: (enabled: boolean) =>
      api("/settings", { method: "PUT", body: JSON.stringify({ ai_enabled: enabled }) }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["profile"] }),
  });
  const q = useQuery({ queryKey: ["session"], queryFn: () => api<Auth>("/auth/me") });
  const update = useMutation({
    mutationFn: (data: Record<string, FormDataEntryValue>) =>
      api<{ login_required: boolean }>("/settings", { method: "PUT", body: JSON.stringify(data) }),
    onSuccess: (data) => {
      if (data.login_required) {
        client.clear();
        router.push("/login");
      } else client.invalidateQueries({ queryKey: ["session"] });
    },
  });
  const resend = useMutation({
    mutationFn: () =>
      api<{ message: string }>("/auth/resend-verification", { method: "POST", body: "{}" }),
  });
  const exportData = useMutation({
    mutationFn: () => api("/account/export"),
    onSuccess: (data) => downloadJson(data, "scholarai-account.json"),
  });
  const remove = useMutation({
    mutationFn: () => api("/account", { method: "DELETE" }),
    onSuccess: () => {
      client.clear();
      router.push("/");
    },
  });
  const user = q.data?.user;
  const saved = (field: string) => update.isSuccess && field in update.variables;
  const failed = (field: string) =>
    update.error &&
    update.variables &&
    field in update.variables && (
      <p className="error-message" role="alert">
        {update.error.message}
      </p>
    );
  const submit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    update.mutate(Object.fromEntries(new FormData(e.currentTarget)));
  };
  return (
    <>
      <ProfileHeader />
      <form className="form" onSubmit={submit}>
        <label>
          Name
          <input
            name="name"
            autoComplete="name"
            defaultValue={user?.name}
            key={user?.name}
            required
          />
        </label>
        <label>
          Email
          <input value={user?.email || ""} readOnly />
          {user?.email_verified && <span className="hint">Confirmed</span>}
        </label>
        {failed("name")}
        <div className="actions">
          <Button variant="outline" disabled={update.isPending}>
            Save name
          </Button>
          {saved("name") && (
            <span className="success-text" role="status">
              Saved
            </span>
          )}
        </div>
      </form>
      {user && !user.email_verified && (
        <div className="notice is-due">
          <p>Your email is not confirmed yet. Open the link we sent you, or ask for a new one.</p>
          {resend.isSuccess ? (
            <p role="status">{resend.data.message}</p>
          ) : (
            <button
              type="button"
              className="link-button"
              disabled={resend.isPending}
              onClick={() => resend.mutate()}
            >
              Send a new link
            </button>
          )}
          {resend.error && (
            <p className="tone-bad" role="alert">
              {resend.error.message}
            </p>
          )}
        </div>
      )}
      <div>
        <More title="Change password">
          <form className="form" onSubmit={submit}>
            <label>
              Current password
              <input
                name="current_password"
                type="password"
                autoComplete="current-password"
                required
              />
            </label>
            <label>
              New password
              <input
                name="new_password"
                type="password"
                autoComplete="new-password"
                minLength={12}
                required
              />
              <span className="hint">
                At least 12 characters. You will be signed out on every device.
              </span>
            </label>
            {failed("new_password")}
            <div>
              <Button variant="outline" disabled={update.isPending}>
                Change password
              </Button>
            </div>
          </form>
        </More>
        <More title="My data">
          <p>Download everything ScholarAI stores about you, or delete your account.</p>
          {exportData.error && (
            <p className="error-message" role="alert">
              {exportData.error.message}
            </p>
          )}
          <div className="actions">
            <Button
              variant="outline"
              disabled={exportData.isPending}
              onClick={() => exportData.mutate()}
            >
              {exportData.isPending ? "Preparing…" : "Download my data"}
            </Button>
            <Button variant="destructive" onClick={() => setDeleting(true)}>
              Delete my account
            </Button>
          </div>
          {profile.data?.gemini_available === true && (
            <>
              <label className="check">
                <input
                  type="checkbox"
                  checked={profile.data.data.ai_enabled === true}
                  disabled={preference.isPending}
                  onChange={(e) => preference.mutate(e.target.checked)}
                />
                Let Google Gemini help read my documents
              </label>
              <p className="hint">
                Off by default and never needed. When on, parts of your documents and profile are
                sent to Google, whose free service may use them to improve its products.
              </p>
              {preference.error && (
                <p className="error-message" role="alert">
                  {preference.error.message}
                </p>
              )}
            </>
          )}
        </More>
        <More title="Advanced">
          <ul>
            <li>
              <Link href="/lab">AI Lab</Link>: how the search and the language models were built and
              tested, with every setting.
            </li>
            <li>
              <Link href="/lab/assistant">Research assistant</Link>: compare the original and the
              fine-tuned model on the same question.
            </li>
            {user?.role === "admin" && (
              <li>
                <Link href="/admin">Review scholarship records</Link>
              </li>
            )}
          </ul>
        </More>
      </div>
      <div>
        <Button variant="outline" onClick={signOut}>
          Sign out
        </Button>
      </div>
      <Modal
        open={deleting}
        onOpenChange={setDeleting}
        title="Delete your account?"
        description="Your documents, results, applications and conversations are deleted for good. Download your data first if you want a copy."
      >
        <label className="field">
          Type DELETE to confirm
          <input
            value={confirmation}
            autoComplete="off"
            onChange={(e) => setConfirmation(e.target.value)}
          />
        </label>
        {remove.error && (
          <p className="error-message" role="alert">
            {remove.error.message}
          </p>
        )}
        <div className="actions">
          <Button
            variant="destructive"
            disabled={confirmation !== "DELETE" || remove.isPending}
            onClick={() => remove.mutate()}
          >
            {remove.isPending ? "Deleting…" : "Delete my account"}
          </Button>
          <Button variant="outline" onClick={() => setDeleting(false)}>
            Keep it
          </Button>
        </div>
      </Modal>
    </>
  );
}
