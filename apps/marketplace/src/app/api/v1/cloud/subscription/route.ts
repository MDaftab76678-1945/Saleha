import { NextResponse, type NextRequest } from "next/server";
import {
  getX402Config,
  verifyAndSettlePayment,
  paymentRequiredResponse,
  type ChallengeInput,
} from "@/lib/x402";
import { issueCloudKey } from "@/lib/cloud-keys";

const SUBSCRIPTION_CENTS = 1000; // $10.00 / mo

export async function GET(request: NextRequest) {
  return handleSubscriptionRequest(request);
}

export async function POST(request: NextRequest) {
  return handleSubscriptionRequest(request);
}

async function handleSubscriptionRequest(request: NextRequest) {
  const resourceUrl = `${request.nextUrl.origin}/api/v1/cloud/subscription`;
  const paymentRaw =
    request.headers.get("payment-signature") ?? request.headers.get("x-payment");
  const config = getX402Config();

  // If x402 is configured and no payment is attached, challenge with 402 Payment Required
  if (config && !paymentRaw) {
    const authHeader = request.headers.get("authorization") || "";
    const adminKey = process.env.SALEHA_CLOUD_ADMIN_KEY?.trim();
    // Allow internal admin key bypass
    if (adminKey && authHeader.toLowerCase() === `bearer ${adminKey.toLowerCase()}`) {
      const issued = await issueCloudKey({ label: "admin-subscription" });
      return NextResponse.json({ ok: true, ...issued });
    }

    return paymentRequiredResponse({
      config,
      amountCents: SUBSCRIPTION_CENTS,
      resourceUrl,
      description: "Saleha Cloud Subscription (Monthly)",
      serviceName: "Saleha Cloud",
    });
  }

  // If x402 payment is provided, verify and settle
  if (config && paymentRaw) {
    const challenge: ChallengeInput = {
      config,
      amountCents: SUBSCRIPTION_CENTS,
      resourceUrl,
      description: "Saleha Cloud Subscription (Monthly)",
      serviceName: "Saleha Cloud",
    };

    const settlement = await verifyAndSettlePayment({
      config,
      raw: paymentRaw,
      input: challenge,
    });

    if (!settlement.ok) {
      return NextResponse.json(
        { ok: false, error: settlement.reason },
        { status: 402 }
      );
    }

    const payer = settlement.payment.payer;
    const issued = await issueCloudKey({
      label: `x402:${payer}`,
    });

    return NextResponse.json({
      ok: true,
      key: issued.key,
      hashPrefix: issued.hashPrefix,
      callsPerDay: issued.callsPerDay,
      tokensPerDay: issued.tokensPerDay,
      payer,
      txHash: settlement.payment.txHash,
      network: settlement.payment.network,
    });
  }

  // Standalone dev/test mode without x402: issue directly
  let label = "marketplace-subscription";
  try {
    const body = await request.json();
    if (body && typeof body.label === "string" && body.label.trim()) {
      label = body.label.trim();
    }
  } catch {
    // query or default
  }

  const issued = await issueCloudKey({ label });
  return NextResponse.json({ ok: true, ...issued });
}
