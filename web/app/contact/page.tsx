import type { Metadata } from "next";

export const metadata: Metadata = { title: "Contact us", description: "Report a problem or ask a question about Crossfire." };

const REPO = "https://github.com/HEMANT-PANDE/crossfire";
const FIELD = "mt-2 block w-full rounded-md border border-muted bg-surface p-3";

export default function ContactPage() {
  return (
    <div className="grid gap-10 lg:grid-cols-2 lg:gap-16">
      <div>
        <h1 className="font-serif text-4xl font-semibold text-balance">Contact us</h1>
        <p className="mt-4 max-w-2xl text-lg">
          Found a wrong quotation, a weak argument or a bug? Tell us. Questions and ideas are welcome too.
        </p>
        <h2 className="mt-8 font-semibold">What helps us most</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>What you did, and what you expected</li>
          <li>The judgment and the quotation, if one looks wrong</li>
          <li>Your browser, if the page looks broken</li>
        </ul>
        <p className="mt-8">
          You can also read <a className="text-accent underline underline-offset-2" href={`${REPO}/issues`}>messages others have sent</a>.
        </p>
      </div>

      {/* ponytail: a plain GET form that opens a filled-in GitHub issue. Needs a mail service to go private. */}
      <form action={`${REPO}/issues/new`} method="get" target="_blank" rel="noopener" className="space-y-5 rounded-lg border border-line bg-surface p-5 sm:p-8">
        <label className="block font-semibold">
          Subject
          <input name="title" required maxLength={120} className={`${FIELD} font-normal`} />
        </label>
        <label className="block font-semibold">
          Message
          <textarea name="body" required maxLength={3000} rows={7} className={`${FIELD} font-normal`} />
        </label>
        <p className="rounded-md border border-warn bg-warn-soft p-3 text-sm text-warn">
          Messages are public. Do not include client names or case details.
        </p>
        <button className="btn-primary">Continue on GitHub</button>
        <p className="text-sm text-muted">This opens GitHub with your message filled in. You need a GitHub account to send it.</p>
      </form>
    </div>
  );
}
