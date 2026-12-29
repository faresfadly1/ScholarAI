import { redirect } from "next/navigation";
/** Kept for old bookmarks: everything saved is now in one list. */
export default function Page() {
  redirect("/applications");
}
