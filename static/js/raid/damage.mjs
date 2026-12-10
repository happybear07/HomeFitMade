// All internal values are hundredths of one HP; never accumulate rounding errors.
export function strike(total, small, target, count, weighted=true) {
  const n = Math.max(0, Math.min(target, Math.trunc(count)));
  // Every fifth rep is a weighted critical hit, inside the same total budget.
  return Math.min(total * 100, Math.floor(small * (n + (weighted ? Math.floor(n/5) : 0)) / Math.max(1, target + (weighted ? Math.floor(target/5) : 0))));
}
export function special(total, small) { return Math.max(0, total * 100 - small); }
