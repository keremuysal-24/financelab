import { Suspense } from "react";
import TearSheet from "./TearSheet";

export const metadata = { title: "Tear sheet · finlab" };

// The ticker comes from the URL (?ticker=MSFT), read on the client, so the page shell can be static.
export default function TearSheetPage() {
  return (
    <Suspense fallback={<p className="meta">Loading…</p>}>
      <TearSheet />
    </Suspense>
  );
}
