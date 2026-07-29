import type { EChartsOption } from 'echarts'
import { useMemo, useState } from 'react'

import { api, useAccounts, useApiMutation, useLoans, useNetWorth } from '../api/hooks'
import type { Loan, NetWorth } from '../api/types'
import { EChart } from '../components/EChart'
import { EmptyState } from '../components/EmptyState'
import { Modal } from '../components/Modal'
import { formatMonth, formatOre, parseKr } from '../lib/format'
import { chartTokens, useTheme } from '../lib/theme'

const LOAN_TYPE_LABELS: Record<Loan['loan_type'], string> = {
  mortgage: 'Bolån',
  student: 'Studielån',
  car: 'Billån',
  other: 'Övrigt lån',
}

export function NetWorthPage() {
  const { data: netWorth } = useNetWorth(24)
  const { data: loans = [] } = useLoans()
  const { mode } = useTheme()
  const tokens = useMemo(() => chartTokens(), [mode]) // eslint-disable-line react-hooks/exhaustive-deps

  const [loanDialog, setLoanDialog] = useState<Loan | 'new' | null>(null)
  const [balanceLoan, setBalanceLoan] = useState<Loan | null>(null)
  const [registerBalances, setRegisterBalances] = useState(false)

  const deleteLoan = useApiMutation((id: number) => api.send('DELETE', `/loans/${id}`))

  const hasData =
    netWorth &&
    (netWorth.bank_accounts.length > 0 || netWorth.loans.length > 0 || netWorth.current.savings_ore > 0)

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Förmögenhet</h1>
        <div className="flex gap-2">
          <button
            onClick={() => setRegisterBalances(true)}
            className="rounded-lg border border-baseline px-3 py-1.5 text-sm hover:bg-grid"
          >
            Registrera saldo
          </button>
          <button
            onClick={() => setLoanDialog('new')}
            className="rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-white hover:opacity-90"
          >
            + Nytt lån
          </button>
        </div>
      </div>

      {netWorth && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Tile label="Tillgångar" value={netWorth.current.bank_ore + netWorth.current.savings_ore} />
          <Tile label="Skulder" value={-netWorth.current.loans_ore} tone={netWorth.current.loans_ore > 0 ? 'bad' : undefined} />
          <Tile label="Nettoförmögenhet" value={netWorth.current.net_ore} strong />
          <div className="card px-4 py-3">
            <div className="text-xs font-medium text-muted">Lånekostnad/mån</div>
            <div className="mt-1 text-2xl font-semibold tabular">
              {formatOre(netWorth.current.monthly_interest_ore + netWorth.current.monthly_amortization_ore)}
            </div>
            <div className="mt-0.5 text-xs text-ink-2">
              varav ränta {formatOre(netWorth.current.monthly_interest_ore)}
            </div>
          </div>
        </div>
      )}

      {!hasData ? (
        <EmptyState icon="◆" title="Ingen förmögenhetsdata ännu">
          Importera kontoutdrag med saldokolumn, registrera ett saldo manuellt eller lägg upp
          sparande och lån — så byggs bilden av din nettoförmögenhet upp här.
        </EmptyState>
      ) : (
        <div className="card p-4">
          <h2 className="mb-1 font-semibold">Utveckling, 24 månader</h2>
          <p className="mb-2 text-xs text-muted">
            Bankkonton och sparande som tillgångar, lån som skulder — linjen är netto.
          </p>
          <EChart height={360} option={netWorthOption(netWorth!, tokens)} />
        </div>
      )}

      <div className="card p-4">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="font-semibold">Lån</h2>
          {netWorth && netWorth.current.loans_ore > 0 && (
            <span className="text-xs text-ink-2">
              Vid +{String(netWorth.sensitivity.rate_delta_pct).replace('.', ',')} % ränta:{' '}
              <strong>{formatOre(netWorth.sensitivity.monthly_interest_ore)}/mån</strong> (
              {formatOre(netWorth.sensitivity.monthly_interest_ore - netWorth.current.monthly_interest_ore)}{' '}
              mer)
            </span>
          )}
        </div>
        {loans.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted">
            Inga lån upplagda. Lägg till bolånet för att få med skuldsidan i förmögenhetsbilden.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-bord text-left text-xs text-muted">
                  <th className="px-3 py-2">Namn</th>
                  <th className="px-3 py-2">Typ</th>
                  <th className="px-3 py-2 text-right">Ränta</th>
                  <th className="px-3 py-2 text-right">Amortering/mån</th>
                  <th className="px-3 py-2 text-right">Aktuell skuld</th>
                  <th className="px-3 py-2 text-right">Ränta/mån</th>
                  <th className="px-3 py-2">Bunden till</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {loans.map((l) => (
                  <tr key={l.id} className="border-b border-bord/50 last:border-0 hover:bg-grid/40">
                    <td className="px-3 py-2 font-medium">{l.name}</td>
                    <td className="px-3 py-2 text-xs text-ink-2">{LOAN_TYPE_LABELS[l.loan_type]}</td>
                    <td className="px-3 py-2 text-right tabular">
                      {String(l.interest_rate_pct).replace('.', ',')} %
                    </td>
                    <td className="px-3 py-2 text-right tabular">{formatOre(l.monthly_amortization_ore)}</td>
                    <td className="px-3 py-2 text-right tabular">{formatOre(l.balance_ore)}</td>
                    <td className="px-3 py-2 text-right tabular">{formatOre(l.monthly_interest_ore)}</td>
                    <td className="px-3 py-2 text-xs text-ink-2">{l.rate_fixed_until ?? 'rörlig'}</td>
                    <td className="whitespace-nowrap px-3 py-2 text-right text-xs">
                      <button onClick={() => setBalanceLoan(l)} className="text-accent hover:underline">
                        uppdatera skuld
                      </button>
                      <button onClick={() => setLoanDialog(l)} className="ml-3 text-accent hover:underline">
                        ändra
                      </button>
                      <button onClick={() => deleteLoan.mutate(l.id)} className="ml-3 text-bad hover:underline">
                        ta bort
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {netWorth && netWorth.bank_accounts.length > 0 && (
        <div className="card p-4">
          <h2 className="mb-2 font-semibold">Kontosaldon</h2>
          <table className="w-full text-sm">
            <tbody>
              {netWorth.bank_accounts.map((a) => (
                <tr key={a.account_id} className="border-b border-bord/50 last:border-0">
                  <td className="py-2 font-medium">{a.name}</td>
                  <td className="py-2 text-xs text-ink-2">
                    {a.source === 'derived' ? 'från import' : a.source === 'manual' ? 'manuellt' : 'import + manuellt'}
                  </td>
                  <td className="py-2 text-right tabular">{formatOre(a.current_ore)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-muted">
            Saldon hämtas ur importerade kontoutdrag när exporten har en saldokolumn. Saknas
            kolumnen kan du registrera saldot manuellt.
          </p>
        </div>
      )}

      {loanDialog && (
        <LoanDialog loan={loanDialog === 'new' ? null : loanDialog} onClose={() => setLoanDialog(null)} />
      )}
      {balanceLoan && <LoanBalanceDialog loan={balanceLoan} onClose={() => setBalanceLoan(null)} />}
      {registerBalances && <AccountBalancesDialog onClose={() => setRegisterBalances(false)} />}
    </div>
  )
}

function Tile({
  label,
  value,
  strong = false,
  tone,
}: {
  label: string
  value: number | undefined
  strong?: boolean
  tone?: 'bad'
}) {
  return (
    <div className="card px-4 py-3">
      <div className="text-xs font-medium text-muted">{label}</div>
      <div
        className={`mt-1 text-2xl font-semibold tabular ${tone === 'bad' ? 'text-bad' : ''} ${
          strong && value != null && value >= 0 ? 'text-good' : ''
        }`}
      >
        {value != null ? formatOre(value) : '–'}
      </div>
    </div>
  )
}

function LoanDialog({ loan, onClose }: { loan: Loan | null; onClose: () => void }) {
  const [name, setName] = useState(loan?.name ?? '')
  const [loanType, setLoanType] = useState<Loan['loan_type']>(loan?.loan_type ?? 'mortgage')
  const [rateText, setRateText] = useState(loan ? String(loan.interest_rate_pct).replace('.', ',') : '')
  const [amortText, setAmortText] = useState(loan ? String(loan.monthly_amortization_ore / 100) : '')
  const [balanceText, setBalanceText] = useState('')
  const [fixedUntil, setFixedUntil] = useState(loan?.rate_fixed_until ?? '')

  const rate = Number(rateText.replace(/\s/g, '').replace(',', '.'))
  const amortOre = parseKr(amortText) ?? 0
  const balanceOre = parseKr(balanceText)
  const valid = name.trim() !== '' && Number.isFinite(rate) && rate >= 0 && rate <= 30 && amortOre >= 0

  const save = useApiMutation(
    () =>
      loan
        ? api.send('PATCH', `/loans/${loan.id}`, {
            name,
            loan_type: loanType,
            interest_rate_pct: rate,
            monthly_amortization_ore: amortOre,
            ...(fixedUntil ? { rate_fixed_until: fixedUntil } : { clear_rate_fixed_until: true }),
          })
        : api.send('POST', '/loans', {
            name,
            loan_type: loanType,
            interest_rate_pct: rate,
            monthly_amortization_ore: amortOre,
            ...(fixedUntil ? { rate_fixed_until: fixedUntil } : {}),
            ...(balanceOre != null ? { initial_balance_ore: balanceOre } : {}),
          }),
    onClose,
  )

  return (
    <Modal title={loan ? 'Ändra lån' : 'Nytt lån'} onClose={onClose}>
      <div className="flex flex-col gap-3 text-sm">
        <label className="flex flex-col gap-1">
          <span className="font-medium">Namn</span>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="t.ex. Bolån Storgatan" autoFocus />
        </label>
        <label className="flex flex-col gap-1">
          <span className="font-medium">Lånetyp</span>
          <select value={loanType} onChange={(e) => setLoanType(e.target.value as Loan['loan_type'])}>
            {Object.entries(LOAN_TYPE_LABELS).map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1">
            <span className="font-medium">Ränta (% per år)</span>
            <input value={rateText} onChange={(e) => setRateText(e.target.value)} placeholder="3,5" inputMode="decimal" />
          </label>
          <label className="flex flex-col gap-1">
            <span className="font-medium">Amortering per månad (kr)</span>
            <input value={amortText} onChange={(e) => setAmortText(e.target.value)} placeholder="3 000" inputMode="decimal" />
          </label>
        </div>
        {!loan && (
          <label className="flex flex-col gap-1">
            <span className="font-medium">Aktuell skuld (kr)</span>
            <input value={balanceText} onChange={(e) => setBalanceText(e.target.value)} placeholder="2 000 000" inputMode="decimal" />
          </label>
        )}
        <label className="flex flex-col gap-1">
          <span className="font-medium">Räntan bunden till (valfritt)</span>
          <input type="date" value={fixedUntil} onChange={(e) => setFixedUntil(e.target.value)} />
        </label>
        {save.isError && <span className="text-bad">{(save.error as Error).message}</span>}
        <div className="mt-2 flex justify-end gap-3">
          <button onClick={onClose} className="rounded-lg border border-baseline px-4 py-2 hover:bg-grid">
            Avbryt
          </button>
          <button
            disabled={!valid || save.isPending}
            onClick={() => save.mutate(undefined)}
            className="rounded-lg bg-accent px-4 py-2 font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            Spara
          </button>
        </div>
      </div>
    </Modal>
  )
}

function LoanBalanceDialog({ loan, onClose }: { loan: Loan; onClose: () => void }) {
  const today = new Date().toISOString().slice(0, 10)
  const [dateText, setDateText] = useState(today)
  const [balanceText, setBalanceText] = useState(loan.balance_ore != null ? String(loan.balance_ore / 100) : '')
  const balanceOre = parseKr(balanceText)

  const save = useApiMutation(
    () =>
      api.send('POST', `/loans/${loan.id}/balances`, {
        balance_date: dateText,
        balance_ore: balanceOre,
      }),
    onClose,
  )

  return (
    <Modal title={`Uppdatera skuldsaldo — ${loan.name}`} onClose={onClose}>
      <div className="flex flex-col gap-3 text-sm">
        <p className="text-xs text-muted">
          Ange kvarvarande skuld per ett datum. En extraamortering registreras genom att ange det
          nya, lägre saldot.
        </p>
        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1">
            <span className="font-medium">Datum</span>
            <input type="date" value={dateText} onChange={(e) => setDateText(e.target.value)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="font-medium">Skuld (kr)</span>
            <input value={balanceText} onChange={(e) => setBalanceText(e.target.value)} inputMode="decimal" autoFocus />
          </label>
        </div>
        {save.isError && <span className="text-bad">{(save.error as Error).message}</span>}
        <div className="mt-2 flex justify-end gap-3">
          <button onClick={onClose} className="rounded-lg border border-baseline px-4 py-2 hover:bg-grid">
            Avbryt
          </button>
          <button
            disabled={balanceOre == null || balanceOre < 0 || save.isPending}
            onClick={() => save.mutate(undefined)}
            className="rounded-lg bg-accent px-4 py-2 font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            Spara
          </button>
        </div>
      </div>
    </Modal>
  )
}

function AccountBalancesDialog({ onClose }: { onClose: () => void }) {
  const { data: accounts = [] } = useAccounts()
  const today = new Date().toISOString().slice(0, 10)
  const [dateText, setDateText] = useState(today)
  const [values, setValues] = useState<Record<number, string>>({})
  const eligible = accounts.filter((a) => a.is_active && a.kind !== 'credit_card')

  const save = useApiMutation(
    () =>
      api.send('POST', '/accounts/balances', {
        balance_date: dateText,
        values: eligible
          .filter((a) => parseKr(values[a.id] ?? '') != null)
          .map((a) => ({ account_id: a.id, balance_ore: parseKr(values[a.id])! })),
      }),
    onClose,
  )
  const anyValue = eligible.some((a) => parseKr(values[a.id] ?? '') != null)

  return (
    <Modal title="Registrera kontosaldo" onClose={onClose}>
      <div className="flex flex-col gap-3 text-sm">
        <p className="text-xs text-muted">
          För konton vars export saknar saldokolumn — fyll bara i de konton du vill uppdatera.
        </p>
        <label className="flex flex-col gap-1">
          <span className="font-medium">Datum</span>
          <input type="date" value={dateText} onChange={(e) => setDateText(e.target.value)} />
        </label>
        {eligible.map((a) => (
          <label key={a.id} className="flex items-center justify-between gap-3">
            <span>{a.name}</span>
            <input
              value={values[a.id] ?? ''}
              onChange={(e) => setValues({ ...values, [a.id]: e.target.value })}
              placeholder="kr"
              inputMode="decimal"
              className="w-36 text-right"
            />
          </label>
        ))}
        {eligible.length === 0 && (
          <p className="text-center text-muted">Inga aktiva transaktionskonton ännu.</p>
        )}
        {save.isError && <span className="text-bad">{(save.error as Error).message}</span>}
        <div className="mt-2 flex justify-end gap-3">
          <button onClick={onClose} className="rounded-lg border border-baseline px-4 py-2 hover:bg-grid">
            Avbryt
          </button>
          <button
            disabled={!anyValue || save.isPending}
            onClick={() => save.mutate(undefined)}
            className="rounded-lg bg-accent px-4 py-2 font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            Spara
          </button>
        </div>
      </div>
    </Modal>
  )
}

type Tokens = ReturnType<typeof chartTokens>

function netWorthOption(nw: NetWorth, t: Tokens): EChartsOption {
  return {
    textStyle: { color: t.ink2 },
    legend: {
      data: ['Bankkonton', 'Sparande', 'Lån', 'Netto'],
      textStyle: { color: t.ink2, fontSize: 11 },
      top: 0,
      itemWidth: 14,
      itemHeight: 8,
    },
    grid: { left: 8, right: 8, top: 32, bottom: 4, containLabel: true },
    tooltip: {
      trigger: 'axis',
      backgroundColor: t.surface,
      borderColor: t.grid,
      textStyle: { color: t.ink, fontSize: 12 },
      valueFormatter: (v) => (v == null ? '–' : formatOre(Number(v))),
    },
    xAxis: {
      type: 'category',
      data: nw.months.map((m) => formatMonth(m)),
      axisLine: { lineStyle: { color: t.baseline } },
      axisTick: { show: false },
      axisLabel: { color: t.muted, fontSize: 10 },
    },
    yAxis: {
      type: 'value',
      axisLabel: { color: t.muted, fontSize: 10, formatter: (v: number) => formatOre(v) },
      splitLine: { lineStyle: { color: t.grid } },
    },
    series: [
      {
        name: 'Bankkonton',
        type: 'line',
        stack: 'tillgångar',
        data: nw.bank_ore.map((v) => v ?? null),
        areaStyle: { opacity: 0.25, color: t.series[4] },
        lineStyle: { color: t.series[4], width: 1 },
        itemStyle: { color: t.series[4] },
        symbol: 'none',
      },
      {
        name: 'Sparande',
        type: 'line',
        stack: 'tillgångar',
        data: nw.savings_ore.map((v) => v ?? null),
        areaStyle: { opacity: 0.25, color: t.series[1] },
        lineStyle: { color: t.series[1], width: 1 },
        itemStyle: { color: t.series[1] },
        symbol: 'none',
      },
      {
        name: 'Lån',
        type: 'line',
        data: nw.loans_ore.map((v) => (v == null ? null : -v)),
        areaStyle: { opacity: 0.2, color: t.series[0] },
        lineStyle: { color: t.series[0], width: 1 },
        itemStyle: { color: t.series[0] },
        symbol: 'none',
      },
      {
        name: 'Netto',
        type: 'line',
        data: nw.net_ore.map((v) => v ?? null),
        lineStyle: { color: t.ink, width: 2 },
        itemStyle: { color: t.ink },
        symbol: 'circle',
        symbolSize: 5,
      },
    ],
  }
}
