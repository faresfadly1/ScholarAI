import { ListingPage } from "@/components/scholarship-page";
export const metadata = { title: "Scholarship" };
export default async function Page({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <ListingPage slug={slug} />;
}
