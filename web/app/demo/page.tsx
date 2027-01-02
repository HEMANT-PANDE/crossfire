import type { Metadata } from "next";
import { Walkthrough } from "./walkthrough";

export const metadata: Metadata = {
  title: "Demo",
  description: "Follow one case through Crossfire, from the PDF to the checked brief.",
};

export default function DemoPage() {
  return (
    <>
      <h1 className="font-serif text-4xl font-semibold text-balance">Follow one case through Crossfire</h1>
      <p className="mt-3 max-w-3xl text-lg">
        This is a saved run, so it is instant and free. The parties are invented. The judgments and
        the quotations are real.
      </p>
      <Walkthrough />
    </>
  );
}
