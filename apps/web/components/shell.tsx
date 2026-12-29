"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import {
  CalendarCheck2,
  GraduationCap,
  House,
  MessageCircleQuestion,
  Search,
  UserRound,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { Auth } from "@/types";
import { Button } from "./ui/button";
import { ErrorState, Loading } from "./ui/common";

/** The five places of the product, and the addresses that belong to each. */
const NAV = [
  { href: "/dashboard", label: "Home", icon: House, also: [] },
  { href: "/discover", label: "Discover", icon: Search, also: ["/scholarships/new"] },
  {
    href: "/applications",
    label: "My applications",
    short: "Applications",
    icon: CalendarCheck2,
    also: ["/scholarships", "/analysis", "/analyses", "/roadmap", "/compare", "/tracker"],
  },
  {
    href: "/assistant",
    label: "AI assistant",
    short: "Assistant",
    icon: MessageCircleQuestion,
    also: [],
  },
  {
    href: "/profile",
    label: "My profile",
    short: "Profile",
    icon: UserRound,
    also: ["/documents", "/settings", "/onboarding", "/lab", "/admin"],
  },
] as const;
const within = (path: string, base: string) => path === base || path.startsWith(`${base}/`);
export function activeSection(path: string) {
  const all = NAV.flatMap((n) => [n.href, ...n.also].map((base) => ({ base, href: n.href })));
  return all.filter((x) => within(path, x.base)).sort((a, b) => b.base.length - a.base.length)[0]
    ?.href;
}

export function Logo() {
  return (
    <span className="logo">
      <GraduationCap size={26} strokeWidth={2.2} aria-hidden />
      ScholarAI
    </span>
  );
}

export function useSignOut() {
  const client = useQueryClient(),
    router = useRouter();
  return async () => {
    await api("/auth/logout", { method: "POST" });
    client.clear();
    router.push("/login");
  };
}

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname(),
    router = useRouter(),
    signOut = useSignOut();
  const session = useQuery({
    queryKey: ["session"],
    queryFn: () => api<Auth>("/auth/me"),
    retry: false,
    staleTime: 60_000,
  });
  const signedOut = session.error instanceof ApiError && session.error.status === 401;
  useEffect(() => {
    if (signedOut) router.replace("/login");
  }, [signedOut, router]);
  const active = activeSection(path);
  return (
    <div className="app">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <header className="topbar">
        <div className="topbar-in">
          <Link href="/dashboard" className="logo-link" aria-label="ScholarAI, home">
            <Logo />
          </Link>
          <nav className="topnav" aria-label="Main">
            {NAV.map((n) => (
              <Link
                key={n.href}
                href={n.href}
                aria-current={active === n.href ? "page" : undefined}
              >
                {n.label}
              </Link>
            ))}
          </nav>
          <Button variant="ghost" size="sm" className="sign-out" onClick={signOut}>
            Sign out
          </Button>
        </div>
      </header>
      {session.data ? (
        <main id="main-content" tabIndex={-1} className={active === "/assistant" ? "" : "page"}>
          {children}
        </main>
      ) : (
        <main id="main-content" tabIndex={-1} className="page">
          {session.error && !signedOut ? (
            <ErrorState error={session.error} retry={() => session.refetch()} />
          ) : (
            <Loading />
          )}
        </main>
      )}
      <nav className="tabbar" aria-label="Main">
        {NAV.map((n) => (
          <Link key={n.href} href={n.href} aria-current={active === n.href ? "page" : undefined}>
            <n.icon size={22} aria-hidden />
            {"short" in n ? n.short : n.label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
