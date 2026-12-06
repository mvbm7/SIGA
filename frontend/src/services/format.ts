export const number = new Intl.NumberFormat('pt-BR')
const currency = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })

export function money(value: string | null) {
  if (value === null) return 'Não informado'
  const [integer, fraction = ''] = value.split('.')
  return currency.formatToParts(BigInt(integer)).map(part =>
    part.type === 'fraction' ? fraction.padEnd(2, '0') : part.value,
  ).join('')
}
