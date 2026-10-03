export type ReadinessCheck = {
  id: string;
  label: string;
  weight: number;
  passed: boolean;
};

export type ReadinessInput = {
  tagline: string;
  description: string;
  tags: string[];
  manifest: unknown;
  demo: unknown;
  logoUrl: string | null;
  categoryId: string | null;
  repoUrl: string | null;
  installCommand: string;
};

export function scoreReadiness(input: ReadinessInput): {
  score: number;
  checks: ReadinessCheck[];
} {
  const manifest = (
    input.manifest && typeof input.manifest === "object" ? input.manifest : {}
  ) as {
    repository?: unknown;
    capabilities?: unknown;
    tools?: unknown;
  };
  const capabilities = Array.isArray(manifest.capabilities) ? manifest.capabilities : [];
  const tools = Array.isArray(manifest.tools) ? manifest.tools : [];
  const tagline = input.tagline.trim();

  const checks: ReadinessCheck[] = [
    {
      id: "tagline",
      label: "Tagline is 10–120 characters",
      weight: 10,
      passed: tagline.length >= 10 && tagline.length <= 120,
    },
    {
      id: "description",
      label: "Description is at least 200 characters",
      weight: 15,
      passed: input.description.trim().length >= 200,
    },
    {
      id: "tags",
      label: "At least 3 search tags",
      weight: 10,
      passed: input.tags.length >= 3,
    },
    {
      id: "manifest",
      label: "Manifest attached",
      weight: 10,
      passed: Object.keys(manifest).length > 0,
    },
    {
      id: "repository",
      label: "Repository or repo URL linked",
      weight: 10,
      passed: Boolean(manifest.repository || input.repoUrl),
    },
    {
      id: "install",
      label: "Install command present",
      weight: 10,
      passed: input.installCommand.trim().length > 0,
    },
    {
      id: "capabilities",
      label: "3+ declared capabilities",
      weight: 10,
      passed: capabilities.length >= 3,
    },
    {
      id: "tools",
      label: "At least one described tool",
      weight: 5,
      passed: tools.length >= 1,
    },
    {
      id: "demo",
      label: "Interactive demo attached",
      weight: 10,
      passed: input.demo != null,
    },
    {
      id: "logo",
      label: "Logo uploaded",
      weight: 5,
      passed: Boolean(input.logoUrl),
    },
    {
      id: "category",
      label: "Category selected",
      weight: 5,
      passed: Boolean(input.categoryId),
    },
  ];

  const score = checks.reduce((sum, check) => sum + (check.passed ? check.weight : 0), 0);
  return { score, checks };
}
