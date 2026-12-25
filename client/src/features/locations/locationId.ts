export function parseLocationId(value: string | undefined): number | null {
  if (!value || !/^\d+$/.test(value)) return null
  const id = Number(value)
  return Number.isSafeInteger(id) && id >= 1 && id <= 2_147_483_647 ? id : null
}
