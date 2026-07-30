import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api, useAccounts, useApiMutation, useIncludeRefunds, useVersion } from '../api/hooks'
import type { ImportProfile } from '../api/types'
import { Modal } from '../components/Modal'
import { RUNNING_BUILD, stalenessMessage, versionLabel } from '../components/VersionBadge'
import { setTheme, useTheme } from '../lib/theme'

type BackupInfo = {
  db_path: string | null
  db_size_bytes: number | null
  last_backup_at: string | null
  last_backup_path: string | null
  last_backup_kind: 'manual' | 'import' | 'download' | null
  backup_directory: string | null
  backup_after_import: boolean
}

function formatBytes(n: number | null | undefined): string {
  if (n == null) return '–'
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} kB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

function BackupSection() {
  const { data: info } = useQuery({
    queryKey: ['backup-info'],
    queryFn: () => api.get<BackupInfo>('/backup/info'),
  })
  const [dirInput, setDirInput] = useState<string | null>(null)
  const dir = dirInput ?? info?.backup_directory ?? ''
  const backup = useApiMutation((directory: string) =>
    api.send<{ path: string; backed_up_at: string }>('POST', '/backup', { directory }),
  )
  const setAuto = useApiMutation((enabled: boolean) =>
    api.send('PUT', '/backup/after-import', { enabled }),
  )
  const hasDirectory = Boolean(info?.backup_directory)

  return (
    <section className="card p-5">
      <h2 className="font-semibold">Säkerhetskopiering</h2>
      <p className="mt-1 text-xs text-muted">
        Hela databasen ({formatBytes(info?.db_size_bytes)}) kopieras som en fristående fil.
        Vid återställning: ersätt <code>kassaboken.db</code> med kopian.
        {info?.last_backup_at && (
          <>
            {' '}Senaste kopia: {info.last_backup_at}
            {info.last_backup_path && <> ({info.last_backup_path})</>}
            {info.last_backup_kind === 'import' && <> – automatiskt efter import</>}.
          </>
        )}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <input
          value={dir}
          onChange={(e) => setDirInput(e.target.value)}
          placeholder={'Mapp att spara i, t.ex. D:\\Backup eller ~/Dropbox/kassaboken'}
          className="min-w-64 flex-1 text-sm"
        />
        <button
          onClick={() => backup.mutate(dir)}
          disabled={!dir.trim() || backup.isPending}
          className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50"
        >
          {backup.isPending ? 'Kopierar …' : 'Säkerhetskopiera nu'}
        </button>
        <a
          href="/api/backup/download"
          className="rounded-lg border border-baseline px-4 py-2 text-sm hover:bg-grid"
        >
          Ladda ner kopia …
        </a>
      </div>
      <p className="mt-2 text-xs text-muted">
        Välj en molnsynkad mapp (Dropbox, OneDrive …) eller extern disk — eller använd
        nedladdning och välj plats i webbläsarens spara-dialog.
      </p>
      <label className="mt-3 flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={info?.backup_after_import ?? true}
          disabled={!hasDirectory || setAuto.isPending}
          onChange={(e) => setAuto.mutate(e.target.checked)}
          className="mt-0.5 h-4 w-4"
        />
        <span>
          Säkerhetskopiera automatiskt efter varje import
          <span className="block text-xs text-muted">
            {hasDirectory
              ? 'En ny kopia sparas i mappen ovan så fort en import bekräftas. Misslyckas den stoppas inte importen — du får en varning i stället.'
              : 'Kör en första säkerhetskopiering ovan så aktiveras automatiken för den mappen.'}
          </span>
        </span>
      </label>
      {backup.isSuccess && (
        <p className="mt-2 text-xs text-good">Säkerhetskopian sparades: {backup.data.path}</p>
      )}
      {backup.isError && (
        <p className="mt-2 text-xs text-bad">{(backup.error as Error).message}</p>
      )}
    </section>
  )
}

function ExportSection() {
  return (
    <section className="card p-5">
      <h2 className="font-semibold">Exportera till annan tjänst</h2>
      <p className="mt-1 text-xs text-muted">
        Alla transaktioner i Monarch-format (Date, Merchant, Category, Account, Original
        Statement, Notes, Amount, Tags) — känns igen automatiskt av t.ex. Era Context och
        Monarch Money vid import. Datum som ÅÅÅÅ-MM-DD, punktdecimal, utgifter negativa,
        hushållsmedlem i Tags-kolumnen.
      </p>
      <div className="mt-3 flex gap-2">
        <a
          href="/api/transactions/export-era.csv"
          className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white hover:opacity-90"
        >
          Exportera CSV
        </a>
        <a
          href="/api/transactions/export-era.xlsx"
          className="rounded-lg border border-baseline px-4 py-2 text-sm hover:bg-grid"
        >
          Exportera Excel
        </a>
      </div>
    </section>
  )
}

function VersionCard() {
  const { data: version } = useVersion()
  const stale = stalenessMessage(version)
  const running = RUNNING_BUILD

  return (
    <section className="card p-5">
      <h2 className="font-semibold">Version</h2>
      <p className="mt-1 text-xs text-muted">
        Byggnumret räknas upp automatiskt vid varje ny version. Stämmer inte sidan med koden
        på disken syns en varning här och i sidopanelen.
      </p>
      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
        <dt className="text-muted">Sidan du ser</dt>
        <dd>
          {versionLabel()} · byggd {new Date(running.built_at).toLocaleString('sv-SE')} · commit{' '}
          {running.commit}
          {running.dirty && ' (med lokala ändringar)'}
        </dd>
        <dt className="text-muted">Koden på disken</dt>
        <dd>
          {version?.source.build ? `bygge ${version.source.build}` : 'okänt'}
          {version?.source.commit && ` · commit ${version.source.commit}`}
          {version?.source.dirty && ' (med lokala ändringar)'}
        </dd>
        <dt className="text-muted">Servern startades</dt>
        <dd>{version?.backend_started_at ?? '–'}</dd>
      </dl>
      {stale ? (
        <div className="mt-3 rounded-lg bg-warn/15 p-3 text-sm text-warn">
          <strong>⚠ {stale.text}.</strong> {stale.hint}
        </div>
      ) : (
        <p className="mt-3 text-sm text-good">✓ Du kör senaste byggda versionen.</p>
      )}
    </section>
  )
}

function MembersSection() {
  const { data: settings } = useQuery({
    queryKey: ['settings'],
    queryFn: () => api.get<Record<string, string | null>>('/settings'),
  })
  const members: string[] = (() => {
    try {
      return settings?.members ? JSON.parse(settings.members) : []
    } catch {
      return []
    }
  })()
  const [newName, setNewName] = useState('')
  const save = useApiMutation((list: string[]) =>
    api.send('PUT', '/settings', { members: JSON.stringify(list) }),
  )

  return (
    <section className="card p-5">
      <h2 className="font-semibold">Hushållsmedlemmar</h2>
      <p className="mt-1 text-xs text-muted">
        Namn som föreslås när du sätter medlem på transaktioner. Kortexporter med ägarkolumn
        lägger till namn automatiskt vid import.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {members.map((m) => (
          <span key={m} className="flex items-center gap-1.5 rounded-full bg-series-7/15 px-3 py-1 text-sm">
            {m}
            <button
              onClick={() => save.mutate(members.filter((x) => x !== m))}
              className="text-muted hover:text-bad"
              aria-label={`Ta bort ${m}`}
            >
              ✕
            </button>
          </span>
        ))}
        <input
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && newName.trim() && !members.includes(newName.trim())) {
              save.mutate([...members, newName.trim()])
              setNewName('')
            }
          }}
          placeholder="+ Lägg till namn (Enter)"
          className="w-44 text-sm"
        />
      </div>
    </section>
  )
}

function StatisticsSection() {
  const { value, setValue, isPending } = useIncludeRefunds()
  return (
    <section className="card p-5">
      <h2 className="font-semibold">Statistik</h2>
      <label className="mt-3 flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={value}
          disabled={isPending}
          onChange={(e) => setValue(e.target.checked)}
          className="mt-0.5 h-4 w-4"
        />
        <span>
          Räkna med återbetalningar i statistiken
          <span className="block text-xs text-muted">
            Normalt döljs båda benen i bekräftade återbetalningspar (köpet och pengarna
            tillbaka). Slå på för att räkna med dem i inkomster och utgifter.
          </span>
        </span>
      </label>
    </section>
  )
}

export function SettingsPage() {
  const { pref } = useTheme()
  const { data: accounts = [] } = useAccounts()
  const { data: profiles = [] } = useQuery({
    queryKey: ['profiles'],
    queryFn: () => api.get<ImportProfile[]>('/import/profiles'),
  })
  const [renamingAccount, setRenamingAccount] = useState<{ id: number; name: string } | null>(null)

  const patchAccount = useApiMutation(({ id, body }: { id: number; body: object }) =>
    api.send('PATCH', `/accounts/${id}`, body),
  )
  const deleteAccount = useApiMutation((id: number) => api.send('DELETE', `/accounts/${id}`))
  const deleteProfile = useApiMutation((id: number) => api.send('DELETE', `/import/profiles/${id}`))

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <h1 className="text-2xl font-bold">Inställningar</h1>

      <section className="card p-5">
        <h2 className="font-semibold">Utseende</h2>
        <div className="mt-3 flex gap-2">
          {(
            [
              ['light', '☀ Ljust'],
              ['dark', '☾ Mörkt'],
              ['system', '⚙ Följ systemet'],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              onClick={() => setTheme(value)}
              className={`rounded-lg border px-3 py-1.5 text-sm ${
                pref === value
                  ? 'border-accent bg-accent/10 font-medium text-accent'
                  : 'border-baseline hover:bg-grid'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </section>

      <section className="card p-5">
        <h2 className="font-semibold">Konton</h2>
        <p className="mt-1 text-xs text-muted">
          Transaktionskonton skapas vid import. Konton med transaktioner kan inaktiveras men inte
          tas bort.
        </p>
        <table className="mt-3 w-full text-sm">
          <tbody>
            {accounts.map((a) => (
              <tr key={a.id} className="border-b border-bord/50 last:border-0">
                <td className={`py-2 ${a.is_active ? '' : 'opacity-50'}`}>
                  <span className="font-medium">{a.name}</span>
                  <span className="ml-2 text-xs text-muted">{a.transaction_count} transaktioner</span>
                </td>
                <td className="py-2 text-right text-xs">
                  <button
                    onClick={() => setRenamingAccount({ id: a.id, name: a.name })}
                    className="text-accent hover:underline"
                  >
                    byt namn
                  </button>
                  {a.transaction_count === 0 ? (
                    <button
                      onClick={() => deleteAccount.mutate(a.id)}
                      className="ml-3 text-bad hover:underline"
                    >
                      ta bort
                    </button>
                  ) : (
                    <button
                      onClick={() => patchAccount.mutate({ id: a.id, body: { is_active: !a.is_active } })}
                      className="ml-3 text-ink-2 hover:underline"
                    >
                      {a.is_active ? 'inaktivera' : 'aktivera'}
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {accounts.length === 0 && (
              <tr>
                <td className="py-4 text-center text-muted">Inga konton ännu.</td>
              </tr>
            )}
          </tbody>
        </table>
      </section>

      <section className="card p-5">
        <h2 className="font-semibold">Importprofiler</h2>
        <p className="mt-1 text-xs text-muted">
          Sparade filformat — en per bankexportlayout. Ta bort en profil för att köra
          mappningsguiden på nytt vid nästa import.
        </p>
        <table className="mt-3 w-full text-sm">
          <tbody>
            {profiles.map((p) => (
              <tr key={p.id} className="border-b border-bord/50 last:border-0">
                <td className="py-2">
                  <span className="font-medium">{p.name}</span>
                  <span className="ml-2 text-xs text-muted">
                    {p.file_type.toUpperCase()}
                    {p.invert_sign && ' · omvänt tecken'}
                  </span>
                </td>
                <td className="py-2 text-right text-xs">
                  <button
                    onClick={() => deleteProfile.mutate(p.id)}
                    className="text-bad hover:underline"
                  >
                    ta bort
                  </button>
                </td>
              </tr>
            ))}
            {profiles.length === 0 && (
              <tr>
                <td className="py-4 text-center text-muted">
                  Inga profiler ännu — de skapas vid första importen av varje format.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        {deleteProfile.isError && (
          <p className="mt-2 text-xs text-bad">{(deleteProfile.error as Error).message}</p>
        )}
      </section>

      <MembersSection />

      <StatisticsSection />

      <BackupSection />

      <ExportSection />

      <VersionCard />

      <section className="card p-5">
        <h2 className="font-semibold">Om Kassaboken</h2>
        <p className="mt-2 text-sm text-ink-2">
          All data lagras lokalt på din dator i en SQLite-databas — ingenting lämnar din maskin.
          Öppen källkod, byggd för att ersätta trötta Excelark.
        </p>
      </section>

      {renamingAccount && (
        <Modal title="Byt namn på konto" onClose={() => setRenamingAccount(null)}>
          <div className="flex flex-col gap-3 text-sm">
            <input
              value={renamingAccount.name}
              onChange={(e) => setRenamingAccount({ ...renamingAccount, name: e.target.value })}
              autoFocus
            />
            <div className="flex justify-end gap-3">
              <button
                onClick={() => setRenamingAccount(null)}
                className="rounded-lg border border-baseline px-4 py-2 hover:bg-grid"
              >
                Avbryt
              </button>
              <button
                onClick={() => {
                  patchAccount.mutate({
                    id: renamingAccount.id,
                    body: { name: renamingAccount.name.trim() },
                  })
                  setRenamingAccount(null)
                }}
                disabled={!renamingAccount.name.trim()}
                className="rounded-lg bg-accent px-4 py-2 font-medium text-white hover:opacity-90 disabled:opacity-50"
              >
                Spara
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}
