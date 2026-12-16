/** 平台 Hub（M1）：只读消费 Arborist 的注册表与状态。
 *
 * 这一页刻意**不拥有任何东西**：
 *
 * - 不存应用列表、不存 PID、不记「谁启动的」——状态只有一个真相源（Arborist），
 *   这里每次都是新读到的一份快照。
 * - 不可达时只说「不可用」并说明连的是哪个地址，不自动重试、不猜端口、不降级成空列表。
 * - 关掉这一页（或整个 Hertz）不影响任何其他应用：Hub 是控制面，不是运行时。
 */

import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useState } from 'react'

import {
  hubApi,
  type HubApp,
  type HubLightState,
  type HubPairing,
  type HubResult,
  type HubSnapshot,
} from '../../api/hub'
import { Badge, Button, Card, EmptyState, Icon, QueryErrorState, SkeletonList, useToast } from '../../components/ui'

/** 轮询间隔：与 Arborist 自己的 poll_interval_ms（10s）同量级，比它密没有意义。 */
const POLL_MS = 10_000

/** 一行最多几个能力徽标。多出来的折成 `+N`——它是提示，不是清单。 */
const MAX_CAPABILITY_CHIPS = 2

const STATE_TONE: Record<HubLightState, 'success' | 'warning' | 'error' | 'neutral'> = {
  running: 'success',
  starting: 'warning',
  degraded: 'warning',
  stopping: 'warning',
  blocked: 'warning',
  error: 'error',
  stopped: 'neutral',
}

const STATE_DOT: Record<HubLightState, string> = {
  running: 'bg-success',
  starting: 'bg-warning animate-pulse',
  degraded: 'bg-warning',
  stopping: 'bg-warning animate-pulse',
  blocked: 'bg-warning',
  error: 'bg-error',
  stopped: 'bg-text-disabled',
}

/** reason 码 → 文案。查不到的码**原样显示**码本身，绝不渲染成空白。 */
function useReasonText() {
  const { t } = useTranslation()
  return (reason: string | undefined) =>
    reason ? t(`hub.reason.${reason}`, { defaultValue: reason }) : t('hub.reason.unknown')
}

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5 border border-border bg-surface-1 px-3 py-2">
      <span className="text-[11px] text-text-secondary">{label}</span>
      <span className="text-sm font-medium tabular-nums text-text-primary">{value}</span>
    </div>
  )
}

function AppRow({
  app,
  onOpen,
  opening,
}: {
  app: HubApp
  onOpen: (name: string) => void
  opening: boolean
}) {
  const { t } = useTranslation()
  return (
    <div
      data-testid={`hub-app-${app.name}`}
      className="flex items-center gap-3 border border-border bg-surface-1 px-3 py-2.5"
    >
      <span
        aria-hidden
        data-state={app.state}
        className={`h-2 w-2 shrink-0 rounded-full ${STATE_DOT[app.state]}`}
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-sm font-medium text-text-primary">{app.title}</span>
          <span className="font-mono text-[11px] text-text-disabled">{app.name}</span>
          {app.is_self && <Badge tone="primary">{t('hub.self')}</Badge>}
        </div>
        <p className="mt-0.5 truncate text-[11px] text-text-secondary">
          {app.line ?? t(`hub.state.${app.state}`)}
        </p>
      </div>
      <Badge tone="neutral">{t(`hub.type.${app.type}`)}</Badge>
      <Badge tone={STATE_TONE[app.state]}>{t(`hub.state.${app.state}`)}</Badge>
      {/* 能力徽标放在状态之后：状态是「它现在怎么样」，能力是「它声明了什么」——顺序即优先级 */}
      {app.capabilities.slice(0, MAX_CAPABILITY_CHIPS).map((capability) => (
        <Badge key={capability} tone="primary">
          <Icon name="link" size={10} />
          {t(`hub.capability.${capability}`, { defaultValue: capability })}
        </Badge>
      ))}
      {app.capabilities.length > MAX_CAPABILITY_CHIPS && (
        <span className="text-[11px] text-text-disabled">
          +{app.capabilities.length - MAX_CAPABILITY_CHIPS}
        </span>
      )}
      {!app.is_self && (
        <Button
          size="sm"
          variant="secondary"
          data-testid={`hub-open-${app.name}`}
          loading={opening}
          onClick={() => onOpen(app.name)}
        >
          {t('hub.open')}
        </Button>
      )}
    </div>
  )
}


/** M4：写动作需要与执行应用配对（随机凭据，存在各自用户配置目录）。 */
function PairingBar({
  item,
  busy,
  onPair,
  onUnpair,
}: {
  item: HubPairing
  busy: boolean
  onPair: () => void
  onUnpair: () => void
}) {
  const { t } = useTranslation()
  return (
    <div
      data-testid="hub-pairing"
      className="flex items-center justify-between gap-3 border border-border bg-surface-1 px-3 py-2"
    >
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-xs font-medium text-text-primary">{t('hub.pairing.title')}</span>
          <Badge tone={item.paired ? 'success' : 'warning'}>
            {item.paired ? t('hub.pairing.paired') : t('hub.pairing.unpaired')}
          </Badge>
          <span className="font-mono text-[11px] text-text-disabled">{item.app}</span>
        </div>
        <p className="mt-0.5 text-[11px] text-text-secondary">{t('hub.pairing.hint')}</p>
      </div>
      {item.paired ? (
        <Button size="sm" variant="secondary" data-testid="hub-unpair" loading={busy} onClick={onUnpair}>
          {t('hub.pairing.unpair')}
        </Button>
      ) : (
        <Button size="sm" data-testid="hub-pair" loading={busy} onClick={onPair}>
          {t('hub.pairing.pair')}
        </Button>
      )}
    </div>
  )
}

function UnavailableState({
  result,
}: {
  result: Extract<HubResult<HubSnapshot>, { status: 'unavailable' | 'error' }>
}) {
  const { t } = useTranslation()
  const reason = useReasonText()
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <Icon name="alert" size={16} className="text-warning" />
        <span className="text-sm font-medium text-text-primary">{t('hub.unavailableTitle')}</span>
      </div>
      <p className="text-xs leading-relaxed text-text-secondary">
        {reason(result.reason)}
        {result.detail ? ` · ${result.detail}` : ''}
      </p>
      <p className="text-xs leading-relaxed text-text-secondary">{t('hub.unavailableHint')}</p>
      <p className="font-mono text-[11px] text-text-disabled">{t('hub.sourceUnavailable')}</p>
    </Card>
  )
}

function SnapshotBody({ snapshot, onOpen, opening }: {
  snapshot: HubSnapshot
  onOpen: (name: string) => void
  opening: string | null
}) {
  const { t } = useTranslation()
  return (
    <>
      <div className="flex flex-wrap gap-2">
        <StatCard label={t('hub.statApps')} value={String(snapshot.totals.apps)} />
        <StatCard label={t('hub.statRunning')} value={String(snapshot.totals.running)} />
        <StatCard label={t('hub.statUnregistered')} value={String(snapshot.unregistered_count)} />
        <StatCard label={t('hub.statContract')} value={`v${snapshot.contract}`} />
      </div>

      {snapshot.manifest_errors.length > 0 && (
        <div
          data-testid="hub-manifest-errors"
          className="border border-warning/40 bg-warning/5 px-3 py-2 text-xs text-text-secondary"
        >
          <p className="mb-1 font-medium text-text-primary">
            {t('hub.manifestErrors', { count: snapshot.manifest_errors.length })}
          </p>
          <ul className="space-y-0.5">
            {snapshot.manifest_errors.map((e, i) => (
              // 目录同名可能重复（不同 root 下的同名成员），键里带上序号
              <li key={`${e.app}-${i}`} className="font-mono text-[11px]">
                {e.app} · {e.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {snapshot.apps.length === 0 ? (
        <EmptyState icon="layers" title={t('hub.emptyTitle')} description={t('hub.emptyHint')} />
      ) : (
        <div className="flex flex-col gap-1.5">
          {snapshot.apps.map((app) => (
            <AppRow
              key={app.name}
              app={app}
              onOpen={onOpen}
              opening={opening === app.name}
            />
          ))}
        </div>
      )}

      <p className="font-mono text-[11px] text-text-disabled">
        {t('hub.source', { url: snapshot.source.base_url })}
      </p>
    </>
  )
}

export function HubPage() {
  const { t } = useTranslation()
  const toast = useToast()
  const reason = useReasonText()
  const [opening, setOpening] = useState<string | null>(null)
  const [pairBusy, setPairBusy] = useState(false)

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ['hub-apps'],
    queryFn: hubApi.apps,
    refetchInterval: POLL_MS,
  })
  const {
    data: pairingsData,
    refetch: refetchPairings,
  } = useQuery({
    queryKey: ['hub-pairings'],
    queryFn: hubApi.pairings,
    refetchInterval: POLL_MS,
  })
  const pairingItems =
    pairingsData && (pairingsData.status === 'ok' || pairingsData.status === 'degraded')
      ? pairingsData.value.items
      : null
  const pairingItem = pairingItems?.find((it) => it.app === 'arborist')

  const handleOpen = async (name: string) => {
    setOpening(name)
    try {
      const result = await hubApi.open(name)
      if (result.status === 'ok') return
      // 派发失败要说清是哪一类：不可达 / 未声明动作 / 成员不存在 / 未配对，处置完全不同。
      toast(reason(result.reason), 'error')
    } catch (e) {
      // M4 鉴权失败走 HTTP 401/403（body.detail = reason 码），api 层把它抛成 ApiError。
      toast(reason(e instanceof Error ? e.message : String(e)), 'error')
    } finally {
      setOpening(null)
    }
  }

  const handlePairing = async (kind: 'pair' | 'unpair') => {
    setPairBusy(true)
    try {
      const result =
        kind === 'pair' ? await hubApi.pair('arborist') : await hubApi.unpair('arborist')
      if (result.status !== 'ok') {
        toast(reason(result.reason), 'error')
        return
      }
      toast(
        t(kind === 'pair' ? 'hub.pairing.pairedToast' : 'hub.pairing.unpairedToast'),
        'success',
      )
      await Promise.all([refetchPairings(), refetch()])
    } catch (e) {
      toast(reason(e instanceof Error ? e.message : String(e)), 'error')
    } finally {
      setPairBusy(false)
    }
  }

  // 三态先算清，再决定渲染什么：`ok/degraded` 才有列表，其余一律走「不可用」。
  // 这里刻意不用 `data?.value` 之类的半截判断——判据要求「读不到 ≠ 空列表」。
  const failure =
    data && (data.status === 'unavailable' || data.status === 'error') ? data : null
  const snapshot = data && (data.status === 'ok' || data.status === 'degraded') ? data.value : null
  const degradedReason = data?.status === 'degraded' ? data.reason : null

  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-6">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-base font-medium text-text-primary">{t('hub.title')}</h2>
          <p className="mt-1 max-w-2xl text-xs leading-relaxed text-text-secondary">
            {t('hub.subtitle')}
          </p>
        </div>
        <Button
          size="sm"
          variant="ghost"
          data-testid="hub-refresh"
          loading={isFetching}
          onClick={() => void refetch()}
        >
          <Icon name="refresh" size={14} />
          {t('hub.refresh')}
        </Button>
      </header>

      {pairingItem && (
        <PairingBar
          item={pairingItem}
          busy={pairBusy}
          onPair={() => void handlePairing('pair')}
          onUnpair={() => void handlePairing('unpair')}
        />
      )}

      {isLoading ? (
        <SkeletonList rows={4} />
      ) : isError ? (
        <QueryErrorState
          message={error instanceof Error ? error.message : undefined}
          onRetry={() => void refetch()}
        />
      ) : snapshot ? (
        <>
          {degradedReason && (
            <p data-testid="hub-degraded" className="text-xs text-warning">
              {reason(degradedReason)}
            </p>
          )}
          <SnapshotBody snapshot={snapshot} onOpen={handleOpen} opening={opening} />
        </>
      ) : (
        <UnavailableState
          result={failure ?? { status: 'error', reason: 'unknown' }}
        />
      )}
    </div>
  )
}
