import { NextRequest } from "next/server";
import { PDFDocument, StandardFonts, rgb } from "pdf-lib";
import { prisma } from "@/lib/db";
import { getCurrentUser } from "@/lib/auth";

export const dynamic = "force-dynamic";

const PAGE_W = 595;
const PAGE_H = 842;
const MARGIN = 50;
const ROW_H = 16;

export async function GET(request: NextRequest) {
  const session = await getCurrentUser();
  if (!session) return new Response("Unauthorized", { status: 401 });

  const monthParam = request.nextUrl.searchParams.get("month") ?? "";
  const match = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(monthParam);
  if (!match) {
    return new Response("Bad month; expected YYYY-MM", { status: 400 });
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const start = new Date(Date.UTC(year, month - 1, 1));
  const end = new Date(Date.UTC(year, month, 1));

  const [account, purchases, usage] = await Promise.all([
    prisma.user.findUnique({
      where: { id: session.sub },
      select: { name: true, email: true },
    }),
    prisma.purchase.findMany({
      where: {
        agent: { sellerId: session.sub },
        status: "COMPLETED",
        createdAt: { gte: start, lt: end },
      },
      orderBy: { createdAt: "asc" },
      select: {
        amountCents: true,
        commissionCents: true,
        createdAt: true,
        agent: { select: { name: true } },
      },
    }),
    prisma.usageRecord.aggregate({
      where: { agent: { sellerId: session.sub }, createdAt: { gte: start, lt: end } },
      _sum: { amountCents: true, quantity: true, inputTokens: true, outputTokens: true },
    }),
  ]);

  const gross = purchases.reduce((s, p) => s + p.amountCents, 0);
  const fee = purchases.reduce((s, p) => s + p.commissionCents, 0);
  const net = gross - fee;
  const usageGross = usage._sum.amountCents ?? 0;
  const usageNet = Math.round(usageGross * 0.85);

  const pdf = await PDFDocument.create();
  pdf.setTitle(`Saleha payout statement ${monthParam}`);
  pdf.setCreator("Saleha Marketplace");

  const regular = await pdf.embedFont(StandardFonts.Helvetica);
  const bold = await pdf.embedFont(StandardFonts.HelveticaBold);

  const ink = rgb(0.1, 0.1, 0.12);
  const gray = rgb(0.45, 0.45, 0.5);
  const brand = rgb(0.18, 0.4, 0.85);

  let page = pdf.addPage([PAGE_W, PAGE_H]);
  let y = PAGE_H - MARGIN;

  function ensureSpace(needed: number): void {
    if (y - needed < MARGIN + 20) {
      page = pdf.addPage([PAGE_W, PAGE_H]);
      y = PAGE_H - MARGIN;
    }
  }

  page.drawText("Saleha Marketplace", { x: MARGIN, y, size: 11, font: bold, color: gray });
  y -= 26;
  page.drawText("Payout statement", { x: MARGIN, y, size: 20, font: bold, color: ink });
  y -= 20;
  page.drawText(`Period: ${monthParam}`, { x: MARGIN, y, size: 11, font: regular, color: brand });
  y -= 15;
  page.drawText(`Seller: ${account?.name ?? "Seller"} <${account?.email ?? "-"}>`, {
    x: MARGIN,
    y,
    size: 10,
    font: regular,
    color: gray,
  });
  y -= 15;
  page.drawText(`Generated: ${new Date().toISOString().slice(0, 10)} UTC`, {
    x: MARGIN,
    y,
    size: 10,
    font: regular,
    color: gray,
  });
  y -= 30;

  const cols = { date: MARGIN, agent: MARGIN + 80, gross: MARGIN + 300, fee: MARGIN + 375, net: MARGIN + 450 };

  function drawTableHeader(): void {
    ensureSpace(ROW_H + 4);
    page.drawText("Date", { x: cols.date, y, size: 8, font: bold, color: gray });
    page.drawText("Agent", { x: cols.agent, y, size: 8, font: bold, color: gray });
    page.drawText("Gross", { x: cols.gross, y, size: 8, font: bold, color: gray });
    page.drawText("Fee (15%)", { x: cols.fee, y, size: 8, font: bold, color: gray });
    page.drawText("Net", { x: cols.net, y, size: 8, font: bold, color: gray });
    y -= ROW_H;
  }

  drawTableHeader();

  const money = (cents: number) => `$${(cents / 100).toFixed(2)}`;

  const limit = Math.min(purchases.length, 200);
  for (let i = 0; i < limit; i++) {
    const purchase = purchases[i];
    ensureSpace(ROW_H);
    const date = purchase.createdAt.toISOString().slice(0, 10);
    const agentName = purchase.agent.name.slice(0, 28);
    page.drawText(date, { x: cols.date, y, size: 9, font: regular, color: ink });
    page.drawText(agentName, { x: cols.agent, y, size: 9, font: regular, color: ink });
    page.drawText(money(purchase.amountCents), { x: cols.gross, y, size: 9, font: regular, color: ink });
    page.drawText(`-${money(purchase.commissionCents)}`, { x: cols.fee, y, size: 9, font: regular, color: gray });
    page.drawText(money(purchase.amountCents - purchase.commissionCents), {
      x: cols.net,
      y,
      size: 9,
      font: bold,
      color: ink,
    });
    y -= ROW_H;
  }
  if (purchases.length > limit) {
    ensureSpace(ROW_H);
    page.drawText(`… ${purchases.length - limit} more rows`, {
      x: cols.date,
      y,
      size: 9,
      font: regular,
      color: gray,
    });
    y -= ROW_H;
  }
  if (purchases.length === 0) {
    page.drawText("No license sales in this period.", {
      x: cols.date,
      y,
      size: 9,
      font: regular,
      color: gray,
    });
    y -= ROW_H;
  }

  y -= 10;
  page.drawLine({
    start: { x: MARGIN, y: y + 6 },
    end: { x: PAGE_W - MARGIN, y: y + 6 },
    thickness: 0.75,
    color: gray,
  });
  y -= 14;

  ensureSpace(ROW_H * 5);
  const lines: Array<[string, string, boolean]> = [
    [`License sales (${purchases.length})`, `gross ${money(gross)} · fee -${money(fee)}`, false],
    ["License net payout", money(net), true],
    [`API usage revenue (gross ${money(usageGross)}, 85% share)`, money(usageNet), false],
    ["Estimated total for period", money(net + usageNet), true],
  ];
  for (const [label, value, strong] of lines) {
    page.drawText(label, { x: MARGIN, y, size: 10, font: strong ? bold : regular, color: strong ? brand : ink });
    const width = (strong ? bold : regular).widthOfTextAtSize(value, 10);
    page.drawText(value, { x: PAGE_W - MARGIN - width, y, size: 10, font: strong ? bold : regular, color: strong ? brand : ink });
    y -= ROW_H + 2;
  }

  y -= 10;
  page.drawText(
    "Statement is informational; Stripe Connect transfers are the source of truth.",
    { x: MARGIN, y, size: 8, font: regular, color: gray }
  );

  const bytes = await pdf.save();
  return new Response(new Uint8Array(bytes), {
    headers: {
      "content-type": "application/pdf",
      "content-disposition": `attachment; filename="saleha-statement-${monthParam}.pdf"`,
      "cache-control": "no-store",
    },
  });
}
