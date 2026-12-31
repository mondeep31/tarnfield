"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSWRConfig } from "swr";
import { SendFiles } from "@/components/send";
import { useUser } from "@/components/shell";
import { markStarted } from "@/lib/draft";
import { EXAMPLES, fetchExample } from "@/lib/examples";

export default function NewSubmission() {
  const user = useUser(), router = useRouter(), { mutate } = useSWRConfig();
  if (user.role !== "Underwriting assistant") return <div className="page record"><h1>New submission</h1><p className="after">An underwriting assistant adds new submissions. <Link href="/">Go back to submissions</Link></p></div>;
  return (
    <div className="page record">
      <nav className="top" aria-label="File"><Link href="/">Submissions</Link></nav>
      <h1>New submission</h1>
      <p className="title-note">Add everything the broker sent. Use invented data, not a real customer’s: Claude reads the files, and they are deleted after 7 days. The record of what was read and decided is kept.</p>
      <SendFiles label="Prepare submission" examples={EXAMPLES} load={fetchExample} done={async (s) => {
        markStarted(s.id);
        await mutate(`/submissions/${encodeURIComponent(s.id)}`, s, { revalidate: false }); mutate("/submissions");
        router.push(`/submissions/${s.id}`);
      }} />
    </div>
  );
}
