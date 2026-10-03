import { buildAgentsJson } from "@/lib/discovery";

export async function GET() {
  return new Response(buildAgentsJson(), {
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "public, max-age=3600",
      "Access-Control-Allow-Origin": "*",
    },
  });
}
