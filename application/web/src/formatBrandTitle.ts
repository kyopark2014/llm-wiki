export function formatBrandTitle(projectName: string, userId?: string | null): string {
  const raw = projectName.trim();
  let base: string;
  if (!raw) {
    base = "Agent";
  } else if (/^llm-?wiki$/i.test(raw)) {
    base = "LLM Wiki";
  } else {
    const cleaned = raw.replace(/-/g, " ").trim();
    base = cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
  }
  const id = userId?.trim();
  return id ? `${base} (${id})` : base;
}
