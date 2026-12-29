"use client";
import Link from "next/link";
import { cn } from "@/lib/utils";

const month = (d: Date) => d.toLocaleDateString("en-GB", { month: "short", year: "numeric" });
export function daysText(days: number) {
  return days === 0 ? "Last day" : days === 1 ? "1 day left" : `${days} days left`;
}
/** The date column that every list of scholarships hangs on. */
export function Due({
  deadline,
  daysLeft,
  status,
  opens,
  quiet = false,
}: {
  deadline: string | null;
  daysLeft: number | null;
  status: string;
  opens?: string | null;
  /** Nothing left to do before this date, so no countdown. */
  quiet?: boolean;
}) {
  if (!deadline)
    return (
      <div className="due due-none">
        {status === "Closed" ? "Closed" : status === "Open" ? "Open, no date given" : "No date yet"}
      </div>
    );
  const day = new Date(`${deadline.slice(0, 10)}T12:00:00`);
  const past = status === "Closed";
  const near = !past && !quiet && daysLeft !== null && daysLeft <= 14;
  return (
    <div className={cn("due", past && "is-past", near && "is-near")}>
      <time dateTime={deadline.slice(0, 10)}>
        <span className="sr-only">{past ? "Closed on" : "Deadline"} </span>
        <span className="due-day" style={{ display: "block" }}>
          {day.getDate()}
        </span>
        <span className="due-month">{month(day)}</span>
      </time>
      <span className="due-left">
        {past
          ? "Closed"
          : status === "Upcoming" && opens
            ? `Opens ${new Date(`${opens}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}`
            : daysLeft !== null && !quiet
              ? daysText(daysLeft)
              : ""}
      </span>
    </div>
  );
}

export function Entry({
  due,
  title,
  href,
  side,
  children,
  heading = "h3",
}: {
  due: React.ComponentProps<typeof Due>;
  title: string;
  href: string;
  side?: React.ReactNode;
  children?: React.ReactNode;
  heading?: "h2" | "h3";
}) {
  const H = heading;
  return (
    <li className="entry">
      <Due {...due} />
      <div className="entry-main">
        <H>
          <Link href={href}>{title}</Link>
        </H>
        {children}
      </div>
      {side && <div className="entry-side">{side}</div>}
    </li>
  );
}
