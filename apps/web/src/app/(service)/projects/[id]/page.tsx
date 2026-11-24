import { redirect } from "next/navigation";

export default async function ProjectPage({ params }: PageProps<"/projects/[id]">) {
  redirect(`/projects/${(await params).id}/diagnosis`);
}
