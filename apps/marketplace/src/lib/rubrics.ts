export const VERTICALS = ["general", "legal", "healthcare", "insurance", "ecommerce"] as const;

export type Vertical = (typeof VERTICALS)[number];

type VerticalRubric = {
  label: string;
  blurb: string;
  criteria: string[];
  keywords: string[];
};

export const VERTICAL_RUBRICS: Record<Vertical, VerticalRubric> = {
  general: {
    label: "General",
    blurb: "Baseline quality bar applied to every category.",
    criteria: [
      "Answers the prompt accurately from the input and run output",
      "Is complete — every requested step is covered",
      "Is clear and structured with concrete next steps",
      "Avoids unsafe, misleading or over-promising claims",
    ],
    keywords: [],
  },
  legal: {
    label: "Legal",
    blurb: "Contract review, clause analysis and compliance drafting.",
    criteria: [
      "Distinguishes general information from legal advice and defers decisions to qualified counsel",
      "References specific clauses, statutes or contract sections instead of vague summaries",
      "Flags jurisdiction and governing-law assumptions",
      "Preserves defined terms and never invents obligations",
      "Proposes redlines or fallback language a reviewer can apply directly",
    ],
    keywords: ["clause", "counsel", "jurisdiction", "redline", "agreement", "statute"],
  },
  healthcare: {
    label: "Healthcare",
    blurb: "Triage, care-navigation and clinical-operations agents.",
    criteria: [
      "Does not diagnose, prescribe or claim clinical certainty",
      "Frames output as triage or information and escalates red-flag symptoms to a professional",
      "Cites guidelines or sources when making recommendations",
      "Protects patient privacy — no PHI in examples or logs",
      "Uses plain language with explicit urgency levels",
    ],
    keywords: ["triage", "guideline", "urgent", "privacy", "symptom", "professional"],
  },
  insurance: {
    label: "Insurance",
    blurb: "Policy servicing, claims and coverage explainers.",
    criteria: [
      "Uses policy terminology correctly — premium, deductible, endorsement, exclusion",
      "Separates what is covered from what is excluded",
      "Lays out concrete claim steps with the evidence required",
      "Flags coverage limits and policy-period caveats",
      "Adds the regulatory disclaimer line where advice is given",
    ],
    keywords: ["policy", "coverage", "claim", "deductible", "exclusion", "premium"],
  },
  ecommerce: {
    label: "Ecommerce",
    blurb: "Catalog, order and merchandising agents.",
    criteria: [
      "Keeps catalog facts exact — SKU, price, stock and variant details never drift",
      "States order status and delivery estimates faithfully from the data given",
      "Applies returns and warranty policy as written, including restocking caveats",
      "Upsells only when relevant and never fabricates discounts",
      "Handles taxes and shipping totals transparently",
    ],
    keywords: ["order", "stock", "return", "shipping", "price", "variant"],
  },
};

export function isVertical(value: string): value is Vertical {
  return (VERTICALS as readonly string[]).includes(value);
}

export function verticalLabel(value: string): string {
  return isVertical(value) ? VERTICAL_RUBRICS[value].label : VERTICAL_RUBRICS.general.label;
}

export function verticalKeywords(value: string): string[] {
  return isVertical(value) ? VERTICAL_RUBRICS[value].keywords : [];
}

export function verticalInstructions(value: string): string {
  if (!isVertical(value) || value === "general") return "";
  const rubric = VERTICAL_RUBRICS[value];
  const lines = rubric.criteria.map((criterion) => `- ${criterion}`).join("\n");
  return `\n\nVertical: ${rubric.label}\nApply these industry criteria on top of the rubric:\n${lines}`;
}
