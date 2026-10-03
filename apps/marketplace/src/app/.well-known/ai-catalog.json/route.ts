import { buildAiCatalog } from "@/lib/discovery";

export async function GET() {
  return new Response(buildAiCatalog(), {
    headers: {
      "Content-Type": "application/ai-catalog+json; charset=utf-8",
      "Cache-Control": "public, max-age=3600",
      "Access-Control-Allow-Origin": "*",
    },
  });
}
