const moneyFormatters = new Map<string, Intl.NumberFormat>();

export function money(amount: number | string | null | undefined, currency = "USD", opts: { compact?: boolean } = {}) {
  if (amount === null || amount === undefined || amount === "") return "–";
  const key = `${currency}:${opts.compact ? "c" : "f"}`;
  let f = moneyFormatters.get(key);
  if (!f) {
    f = new Intl.NumberFormat("en-US", {
      style: "currency", currency,
      notation: opts.compact ? "compact" : "standard",
      maximumFractionDigits: opts.compact ? 1 : 2,
    });
    moneyFormatters.set(key, f);
  }
  return f.format(Number(amount));
}

export const number = (n: number) => new Intl.NumberFormat("en-US").format(n);

export function date(v: string | null | undefined, withTime = false) {
  if (!v) return "–";
  const d = new Date(v);
  return d.toLocaleDateString("en-US", {
    month: "short", day: "numeric", year: "numeric",
    ...(withTime ? { hour: "numeric", minute: "2-digit" } : {}),
  });
}

export function relative(v: string) {
  const diff = (Date.now() - new Date(v).getTime()) / 1000;
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.round(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.round(diff / 3600)} h ago`;
  return `${Math.round(diff / 86400)} d ago`;
}

export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export const fieldLabel: Record<string, string> = {
  tax_id: "Tax ID", date_of_birth: "Date of birth", email: "Email", phone: "Phone", address: "Address",
};
