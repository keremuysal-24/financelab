import Link from "next/link";

// The link under each tool to the Guide section that explains it; `to` is that section's id on /guide.
export default function GuideLink({ to }: { to: string }) {
  return <p className="tool-foot"><Link href={`/guide#${to}`}>How this works: read the Guide →</Link></p>;
}
