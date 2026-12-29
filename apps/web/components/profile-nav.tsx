"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { PageHeader } from "./ui/common";

const PARTS = [
  { href: "/profile", label: "About me" },
  { href: "/documents", label: "Documents" },
  { href: "/settings", label: "Account" },
];
export function ProfileHeader() {
  const path = usePathname();
  return (
    <>
      <PageHeader title="My profile" />
      <nav className="subnav" aria-label="My profile">
        {PARTS.map((p) => (
          <Link key={p.href} href={p.href} aria-current={path === p.href ? "page" : undefined}>
            {p.label}
          </Link>
        ))}
      </nav>
    </>
  );
}
