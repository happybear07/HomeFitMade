// Pure ghost timing helpers; no video/landmark data are retained.
export function countAt(trace, elapsedMs) {
  let lo = 0, hi = trace.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (trace[mid] <= elapsedMs) lo = mid + 1; else hi = mid;
  }
  return lo;
}
export function capture(trace, good, elapsedMs) {
  const t = Math.max(1, Math.min(30000, Math.round(elapsedMs)));
  while (trace.length < good && trace.length < 300) trace.push(t);
}
