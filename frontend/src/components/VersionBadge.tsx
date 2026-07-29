import { useVersion } from '../api/hooks'

/** Versionen som är inbakad i den bundle webbläsaren just nu kör. */
export const RUNNING_BUILD = __BUILD_INFO__

export function versionLabel(info = RUNNING_BUILD): string {
  const build = info.build ? ` · bygge ${info.build}` : ''
  return `v${info.version}${build}${info.dirty ? '*' : ''}`
}

type Staleness = { text: string; hint: string } | null

/** Vad är fel — och vad ska användaren göra åt det? Ett svar i taget, i tur och ordning. */
export function stalenessMessage(
  version: ReturnType<typeof useVersion>['data'],
  running = RUNNING_BUILD,
): Staleness {
  if (!version) return null
  if (version.frontend_stale)
    return {
      text: 'Ny kod är inte byggd',
      hint: `Källkoden ändrades ${version.frontend_source_changed_at ?? 'nyligen'}. Kör "python update.py" för att bygga om och starta om.`,
    }
  if (version.backend_stale)
    return {
      text: 'Backend behöver startas om',
      hint: `Serverkoden ändrades ${version.backend_source_changed_at ?? 'nyligen'} men processen startade ${version.backend_started_at ?? 'tidigare'}. Kör "python update.py".`,
    }
  if (version.frontend && version.frontend.built_at !== running.built_at)
    return {
      text: 'Sidan visar en cachad version',
      hint: `Webbläsaren kör bygge ${running.build} men servern har bygge ${version.frontend.build}. Ladda om sidan med Ctrl+F5.`,
    }
  return null
}

export function VersionBadge() {
  const { data: version } = useVersion()
  const stale = stalenessMessage(version)

  return (
    <div className="px-3">
      {stale && (
        <button
          onClick={() => location.reload()}
          title={stale.hint}
          className="mb-1.5 w-full rounded-lg bg-warn/15 px-2 py-1.5 text-left text-xs text-warn"
        >
          ⚠ {stale.text}
        </button>
      )}
      <span
        className="block text-xs text-muted"
        title={`Byggd ${new Date(RUNNING_BUILD.built_at).toLocaleString('sv-SE')} · commit ${
          RUNNING_BUILD.commit
        }${RUNNING_BUILD.dirty ? ' (med lokala ändringar)' : ''}`}
      >
        {versionLabel()}
      </span>
    </div>
  )
}
