import Link from "next/link";

import { PageHead } from "@/components/ui";

export default function NotFound() {
  return (
    <PageHead eyebrow="404" title="No such page." accent="Nothing to read.">
      <p>The address may be mistyped, or the page has moved.</p>
      <Link href="/" className="btn">
        Back to the start <span aria-hidden>›</span>
      </Link>
    </PageHead>
  );
}
