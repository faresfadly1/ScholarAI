import { OwnScholarship } from "@/components/scholarships";
export const metadata = { title: "Scholarship" };
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <OwnScholarship id={id} />;
}
