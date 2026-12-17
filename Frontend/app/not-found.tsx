import Link from "next/link";

export default function NotFound() {
  return (
    <main className="not-found">
      <span className="not-found-code">404</span>
      <h1>Page not found</h1>
      <p>The page you’re looking for isn’t available in this demo.</p>
      <Link href="/">Return to CounselBot</Link>
    </main>
  );
}
