import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { get, send, sendFile } from './client'
import type {
  Account,
  Asset,
  BudgetItem,
  BuiltinPreview,
  ByMember,
  CashflowForecast,
  Observation,
  RebalancePlan,
  YearlyReport,
  Category,
  CategoryBucket,
  Drift,
  Forecast,
  ImportBatch,
  ImportPreview,
  InspectResult,
  LinkSuggestion,
  Loan,
  Merchant,
  MonthlyReport,
  NetWorth,
  RecurringSeries,
  Rule,
  SavingsAccount,
  SavingsDeposit,
  SavingsHistory,
  SavingsPlanSummary,
  Summary,
  Target,
  TrendPoint,
  TxnPage,
  VersionInfo,
} from './types'

// ----------------------------------------------------------------- läsning

export const useAccounts = () =>
  useQuery({ queryKey: ['accounts'], queryFn: () => get<Account[]>('/accounts') })

export const useCategories = () =>
  useQuery({ queryKey: ['categories'], queryFn: () => get<Category[]>('/categories') })

export const useTransactions = (params: Record<string, unknown>) =>
  useQuery({
    queryKey: ['transactions', params],
    queryFn: () => get<TxnPage>('/transactions', params),
    placeholderData: (prev) => prev,
  })

export const useSummary = (params: Record<string, unknown>) =>
  useQuery({ queryKey: ['summary', params], queryFn: () => get<Summary>('/insights/summary', params) })

export const useByCategory = (params: Record<string, unknown>) =>
  useQuery({
    queryKey: ['by-category', params],
    queryFn: () => get<CategoryBucket[]>('/insights/by-category', params),
  })

export const useTrend = (params: Record<string, unknown> = {}) =>
  useQuery({ queryKey: ['trend', params], queryFn: () => get<TrendPoint[]>('/insights/trend', params) })

export const useCashflow = (months = 12, includeRefunds = false) =>
  useQuery({
    queryKey: ['cashflow', months, includeRefunds],
    queryFn: () =>
      get<TrendPoint[]>('/insights/cashflow', { months, include_refunds: includeRefunds }),
  })

export const useTopMerchants = (params: Record<string, unknown>) =>
  useQuery({
    queryKey: ['top-merchants', params],
    queryFn: () => get<Merchant[]>('/insights/top-merchants', params),
  })

export const useRecurring = () =>
  useQuery({ queryKey: ['recurring'], queryFn: () => get<RecurringSeries[]>('/insights/recurring') })

export const useForecast = () =>
  useQuery({ queryKey: ['forecast'], queryFn: () => get<Forecast>('/insights/forecast') })

export const useRules = () => useQuery({ queryKey: ['rules'], queryFn: () => get<Rule[]>('/rules') })

export const useBuiltinRulesPreview = () =>
  useQuery({
    queryKey: ['rules', 'builtin-preview'],
    queryFn: () => get<BuiltinPreview>('/rules/builtin/preview'),
  })

export const useLinkSuggestions = () =>
  useQuery({ queryKey: ['links', 'suggestions'], queryFn: () => get<LinkSuggestion[]>('/links/suggestions') })

export const useConfirmedLinks = () =>
  useQuery({ queryKey: ['links', 'confirmed'], queryFn: () => get<LinkSuggestion[]>('/links/confirmed') })

export const useBatches = () =>
  useQuery({ queryKey: ['batches'], queryFn: () => get<ImportBatch[]>('/import/batches') })

export const useBudgets = (month: string) =>
  useQuery({
    queryKey: ['budgets', month],
    queryFn: () => get<{ month: string; items: BudgetItem[] }>('/budgets', { month }),
  })

export const useSavingsAccounts = () =>
  useQuery({ queryKey: ['savings', 'accounts'], queryFn: () => get<SavingsAccount[]>('/savings/accounts') })

export const useSavingsHistory = () =>
  useQuery({ queryKey: ['savings', 'history'], queryFn: () => get<SavingsHistory>('/savings/history') })

export const useDrift = () =>
  useQuery({ queryKey: ['savings', 'drift'], queryFn: () => get<Drift>('/savings/drift') })

export const useTargets = () =>
  useQuery({ queryKey: ['savings', 'targets'], queryFn: () => get<Target[]>('/savings/targets') })

export const useNetWorth = (months = 24) =>
  useQuery({
    queryKey: ['net-worth', months],
    queryFn: () => get<NetWorth>('/insights/net-worth', { months }),
  })

export const useLoans = () =>
  useQuery({ queryKey: ['loans'], queryFn: () => get<Loan[]>('/loans') })

export const useAssets = () =>
  useQuery({ queryKey: ['assets'], queryFn: () => get<Asset[]>('/assets') })

export const useSettings = () =>
  useQuery({
    queryKey: ['settings'],
    queryFn: () => get<Record<string, string | null>>('/settings'),
  })

export const useDeposits = (accountId: number | undefined) =>
  useQuery({
    queryKey: ['savings', 'deposits', accountId],
    queryFn: () => get<SavingsDeposit[]>(`/savings/accounts/${accountId}/deposits`),
    enabled: accountId != null,
  })

export const useSavingsPlanSummary = (rates: number[], goalOre?: number | null) =>
  useQuery({
    queryKey: ['savings', 'plan-summary', rates.join(','), goalOre ?? null],
    queryFn: () =>
      get<SavingsPlanSummary>('/savings/plan-summary', {
        rates: rates.join(','),
        ...(goalOre != null ? { goal_ore: goalOre } : {}),
      }),
    enabled: rates.length > 0,
    // behåll föregående svar medan nya procentsatser hämtas — annars avmonteras
    // prognoskortet mitt i en blur och inställningarna hinner aldrig sparas
    placeholderData: (prev) => prev,
  })

export const useMonthlyReport = (month: string, includeRefunds = false) =>
  useQuery({
    queryKey: ['report', month, includeRefunds],
    queryFn: () =>
      get<MonthlyReport>('/reports/monthly', { month, include_refunds: includeRefunds }),
  })

export const useObservations = (month: string) =>
  useQuery({
    queryKey: ['observations', month],
    queryFn: () => get<Observation[]>('/insights/observations', { month }),
  })

export const useCashflowForecast = (days = 60) =>
  useQuery({
    queryKey: ['cashflow-forecast', days],
    queryFn: () => get<CashflowForecast>('/insights/cashflow-forecast', { days }),
  })

export const useByMember = (params: Record<string, unknown>) =>
  useQuery({
    queryKey: ['by-member', params],
    queryFn: () => get<ByMember>('/insights/by-member', params),
  })

export const useMembers = () =>
  useQuery({ queryKey: ['members'], queryFn: () => get<string[]>('/transactions/members') })

export const useRebalance = (contributionOre: number, accountId?: number) =>
  useQuery({
    queryKey: ['rebalance', contributionOre, accountId ?? null],
    queryFn: () =>
      get<RebalancePlan>('/savings/rebalance', {
        contribution_ore: contributionOre,
        ...(accountId != null ? { account_id: accountId } : {}),
      }),
  })

/** Versionsläget hos servern — pollas så att varningen försvinner efter ombyggnad. */
export const useVersion = () =>
  useQuery({
    queryKey: ['version'],
    queryFn: () => get<VersionInfo>('/version'),
    refetchInterval: 60_000,
    retry: false,
  })

export const useYearlyReport = (year: number, includeRefunds = false) =>
  useQuery({
    queryKey: ['yearly-report', year, includeRefunds],
    queryFn: () =>
      get<YearlyReport>('/reports/yearly', { year, include_refunds: includeRefunds }),
  })

// --------------------------------------------------------------- mutationer

/** Invalidera allt transaktionsberoende efter skrivningar. */
export function useInvalidate() {
  const qc = useQueryClient()
  return () => qc.invalidateQueries()
}

export const useApiMutation = <TArgs, TResult = unknown>(
  fn: (args: TArgs) => Promise<TResult>,
  onSuccess?: (result: TResult) => void,
) => {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: fn,
    onSuccess: (result) => {
      invalidate()
      onSuccess?.(result)
    },
  })
}

/**
 * Inställningen include_refunds som boolean + setter (sparas via /settings).
 * useApiMutation invaliderar allt, så all statistik hämtas om när värdet ändras.
 */
export function useIncludeRefunds() {
  const { data: settings } = useSettings()
  const value = settings?.include_refunds === '1'
  const save = useApiMutation((v: boolean) =>
    send('PUT', '/settings', { include_refunds: v ? '1' : '0' }),
  )
  return { value, setValue: (v: boolean) => save.mutate(v), isPending: save.isPending }
}

export const api = { get, send, sendFile }

export type { ImportPreview, InspectResult }
