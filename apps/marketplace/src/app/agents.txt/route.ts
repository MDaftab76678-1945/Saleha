import { buildAgentsTxt } from "@/lib/discovery";

export async function GET() {
  return new Response(buildAgentsTxt(), {
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "public, max-age=3600",
      "Access-Control-Allow-Origin": "*",
    },
  });
}
