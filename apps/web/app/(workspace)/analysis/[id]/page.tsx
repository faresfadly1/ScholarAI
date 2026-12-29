import { AnalysisPage } from "@/components/analysis-view";
export const metadata = { title: "Eligibility result" };
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AnalysisPage id={id} />;
}
