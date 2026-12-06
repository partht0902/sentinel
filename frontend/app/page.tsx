import Link from "next/link";

export default function Home() {
  return (
    <div className="flex flex-col items-center justify-center min-h-screen p-8 sm:p-20 font-[family-name:var(--font-geist-sans)] bg-slate-50 text-slate-900">
      <main className="flex flex-col gap-8 items-center max-w-2xl text-center">
        <h1 className="text-4xl font-extrabold tracking-tight sm:text-5xl">
          Sentinel
        </h1>
        <p className="text-lg text-slate-600">
          The autonomous CI failure investigator.
        </p>
        <Link 
          href="/analyze"
          className="rounded-full bg-slate-900 text-white px-8 py-3 text-sm font-semibold transition-colors hover:bg-slate-700"
        >
          Start Analysis
        </Link>
      </main>
    </div>
  );
}
