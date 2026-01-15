export const formatKcal = (value: number | null | undefined) => {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "--";
  }
  return value.toFixed(1);
};

export const percentage = (numerator: number, denominator: number) => {
  if (!denominator || denominator <= 0) {
    return null;
  }
  return Math.round((numerator / denominator) * 100);
};

export const toNumber = (value: string) => {
  const trimmed = value.trim();
  if (!trimmed) {
    return null;
  }
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
};
