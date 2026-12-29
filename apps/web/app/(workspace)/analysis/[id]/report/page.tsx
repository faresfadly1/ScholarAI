import { Report } from "@/components/report";
export const metadata = { title: "Report" };
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Report id={id} />;
}
