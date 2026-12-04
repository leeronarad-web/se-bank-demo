// Mirrors the Cognito personas (Terraform var.personas) and bank.employees.
export interface Persona {
  id: string;
  name: string;
  title: string;
  region: string;
  blurb: string;
}

export const personas: Persona[] = [
  { id: "alice_admin", name: "Alice Admin", title: "Platform administrator", region: "US",
    blurb: "Every region, every action, all customer data." },
  { id: "bob_manager", name: "Bob Manager", title: "Branch manager, Finance", region: "US",
    blurb: "US customers including private banking. Approves payments up to $10,000." },
  { id: "carol_analyst_eu", name: "Carol Analyst", title: "Financial analyst", region: "EU",
    blurb: "EU retail and business data with personal details masked. Reports." },
  { id: "dave_support", name: "Dave Support", title: "Customer service", region: "US",
    blurb: "US retail customers. Sees contact details, not tax IDs or birth dates." },
  { id: "erin_auditor", name: "Erin Auditor", title: "Compliance auditor", region: "EU",
    blurb: "Read-only across all regions, PII masked, plus the audit log." },
  { id: "frank_no_role", name: "Frank NoRole", title: "Marketing", region: "APAC",
    blurb: "Can sign in, but no banking role." },
];

export const personaById = (id?: string) => personas.find((p) => p.id === id);
