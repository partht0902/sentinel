import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL = process.env.SENTINEL_API_BASE_URL || "http://127.0.0.1:8000";
const API_AUTH_TOKEN = process.env.SENTINEL_API_AUTH_TOKEN || "";
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ id: string }> }
) {
  if (!API_AUTH_TOKEN) {
    return NextResponse.json(
      { detail: "Server API authentication is not configured" },
      { status: 503 }
    );
  }

  const { id } = await context.params;
  if (!UUID_RE.test(id)) {
    return NextResponse.json({ detail: "Invalid run_id format" }, { status: 400 });
  }

  const res = await fetch(`${BACKEND_URL}/runs/${id}`, {
    headers: {
      Authorization: `Bearer ${API_AUTH_TOKEN}`,
    },
    cache: "no-store",
  });

  const data = await res.json().catch(() => ({ detail: res.statusText }));
  return NextResponse.json(data, { status: res.status });
}
