import { ScholarshipDetail } from "@/components/discover";
export default async function Page({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <ScholarshipDetail slug={slug} />;
}
