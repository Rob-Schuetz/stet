import { ErrorNote } from '@/components/shared/ui'
import { useBackups } from '@/lib/queries'
import { shortDate } from '@/lib/utils'

/** Shows only when answers have gone without a backup for more than a day. */
export function BackupWarning() {
  const { data: backups } = useBackups()
  if (!backups?.overdue) return null
  return (
    <ErrorNote>
      <p>
        Your latest answers aren’t backed up.{' '}
        {backups.last ? `The last backup is from ${shortDate(backups.last)}.` : 'There’s no backup yet.'}
      </p>
      <p>
        To see why, run <code>docker compose logs backup</code> in the app’s folder.
      </p>
    </ErrorNote>
  )
}
