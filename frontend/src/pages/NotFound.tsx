import { Link } from "react-router-dom";
import { ArrowLeft } from "@phosphor-icons/react";

export default function NotFound() {
  return (
    <div className="panel mx-auto max-w-xl p-8 text-center">
      <div className="eyebrow">404 · Off target</div>
      <h1 className="display mt-3 text-4xl">This page is outside the post.</h1>
      <p className="mt-3 text-sm text-muted">The route you asked for does not exist in LineProof.</p>
      <Link to="/" className="btn btn-primary mt-6">
        <ArrowLeft size={16} /> Back to overview
      </Link>
    </div>
  );
}
