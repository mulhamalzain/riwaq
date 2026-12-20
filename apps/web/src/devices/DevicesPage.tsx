import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, ApiError } from '../lib/api';
import { useSession } from '../lib/session';

type DeviceKind =
  | 'receipt_printer'
  | 'kitchen_printer'
  | 'label_printer'
  | 'cash_drawer'
  | 'scale';

type ConnectionType = 'fake' | 'bridge_network' | 'bridge_usb' | 'bridge_serial';

interface DeviceRow {
  id: string;
  branch_id: string | null;
  name: string;
  kind: DeviceKind;
  connection_type: ConnectionType;
  address: string;
  paper_width_mm: 58 | 80;
  pairing_code: string;
  is_default: boolean;
  status: 'connected' | 'disconnected';
}

const KINDS: readonly DeviceKind[] = [
  'receipt_printer',
  'kitchen_printer',
  'label_printer',
  'cash_drawer',
  'scale',
];

const CONNECTIONS: readonly ConnectionType[] = [
  'fake',
  'bridge_network',
  'bridge_usb',
  'bridge_serial',
];

const WIDTHS: readonly (80 | 58)[] = [80, 58];

export function DevicesPage() {
  const { t } = useTranslation();
  const canEdit = useSession((s) => s.me?.permissions.includes('settings.edit') ?? false);
  const [items, setItems] = useState<DeviceRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [previewPng, setPreviewPng] = useState('');

  const [name, setName] = useState('');
  const [kind, setKind] = useState<DeviceKind>('receipt_printer');
  const [conn, setConn] = useState<ConnectionType>('fake');
  const [address, setAddress] = useState('fake://printer-1');
  const [paperWidth, setPaperWidth] = useState<80 | 58>(80);
  const [isDefault, setIsDefault] = useState(true);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!canEdit) {
      return;
    }
    let active = true;
    api<{ items: DeviceRow[] }>('/devices')
      .then((res) => {
        if (active) {
          setItems(res.items ?? []);
          setError('');
        }
      })
      .catch((e) => {
        if (active) setError(e instanceof ApiError ? e.message : t('devices.loadError'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [canEdit, tick, t]);

  if (!canEdit) {
    return (
      <main className="mx-auto max-w-4xl p-4 sm:p-6">
        <div className="rounded-card border border-border bg-surface p-6 text-sm text-danger">
          {t('devices.noPermission')}
        </div>
      </main>
    );
  }

  async function addDevice(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setError('');
    setNotice('');
    try {
      await api('/devices', {
        method: 'POST',
        body: {
          name: name.trim(),
          kind,
          connection_type: conn,
          address: address.trim() || 'fake://device',
          paper_width_mm: paperWidth,
          is_default: isDefault,
        },
      });
      setName('');
      setNotice(t('devices.added'));
      setTick((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('devices.loadError'));
    }
  }

  async function testPrint(id: string) {
    setError('');
    setNotice('');
    setPreviewPng('');
    try {
      const res = await api<{ ok: boolean; bytes_sent: number; preview_png_b64: string }>(
        `/devices/${id}/test-print`,
        { method: 'POST' },
      );
      setPreviewPng(`data:image/png;base64,${res.preview_png_b64}`);
      setNotice(t('devices.testPrintOk'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('devices.loadError'));
    }
  }

  async function testDrawer(id: string) {
    setError('');
    setNotice('');
    try {
      await api('/devices/open-drawer', {
        method: 'POST',
        body: { device_id: id, reason: t('devices.testDrawerReason') },
      });
      setNotice(t('devices.drawerOk'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('devices.loadError'));
    }
  }

  async function testScale(id: string) {
    setError('');
    setNotice('');
    try {
      const res = await api<{ weight_grams: number }>('/devices/scale/read', {
        method: 'POST',
        body: { device_id: id, unit_price_halalas: 1000 },
      });
      setNotice(t('devices.scaleOk', { kg: (res.weight_grams / 1000).toFixed(3) }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('devices.loadError'));
    }
  }

  async function regenCode(id: string) {
    setError('');
    await api(`/devices/${id}/pairing-code`, { method: 'POST' });
    setTick((n) => n + 1);
  }

  async function removeDevice(id: string) {
    setError('');
    await api(`/devices/${id}`, { method: 'DELETE' });
    setTick((n) => n + 1);
  }

  const connectedCount = items.filter((d) => d.status === 'connected').length;

  return (
    <main className="mx-auto max-w-5xl space-y-6 p-4 sm:p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-semibold text-text">{t('devices.title')}</h1>
          <p className="mt-1 text-sm text-text-muted">{t('devices.subtitle')}</p>
        </div>
        <span
          className={`rounded-chip px-3 py-1 text-xs font-semibold ${
            connectedCount > 0 ? 'bg-primary-tint text-primary' : 'bg-surface-2 text-text-muted'
          }`}
        >
          {connectedCount > 0 ? t('devices.bridgeConnected') : t('devices.bridgeDisconnected')}
        </span>
      </header>

      {error ? (
        <div role="alert" className="rounded-card border border-danger bg-surface p-3 text-sm text-danger">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div role="status" className="rounded-card border border-primary bg-primary-tint p-3 text-sm text-primary">
          {notice}
        </div>
      ) : null}

      <section className="rounded-card border border-border bg-surface p-5 space-y-2">
        <h2 className="text-base font-semibold text-text">{t('devices.setupTitle')}</h2>
        <ol className="list-decimal space-y-1 ps-5 text-sm text-text-muted">
          <li>{t('devices.setupStep1')}</li>
          <li>{t('devices.setupStep2')}</li>
          <li>{t('devices.setupStep3')}</li>
        </ol>
      </section>

      <section className="rounded-card border border-border bg-surface p-5">
        <h2 className="mb-4 text-lg font-semibold text-text">{t('devices.addTitle')}</h2>
        <form onSubmit={(e) => void addDevice(e)} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label htmlFor="dev-name" className="block text-xs text-text-muted">
              {t('devices.nameLabel')}
            </label>
            <input
              id="dev-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t('devices.namePlaceholder')}
              required
              className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
            />
          </div>
          <div>
            <label htmlFor="dev-kind" className="block text-xs text-text-muted">
              {t('devices.kindLabel')}
            </label>
            <select
              id="dev-kind"
              value={kind}
              onChange={(e) => setKind(e.target.value as DeviceKind)}
              className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
            >
              {KINDS.map((k) => (
                <option key={k} value={k}>
                  {t(`devices.kinds.${k}`)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="dev-conn" className="block text-xs text-text-muted">
              {t('devices.connLabel')}
            </label>
            <select
              id="dev-conn"
              value={conn}
              onChange={(e) => setConn(e.target.value as ConnectionType)}
              className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
            >
              {CONNECTIONS.map((c) => (
                <option key={c} value={c}>
                  {t(`devices.connections.${c}`)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="dev-addr" className="block text-xs text-text-muted">
              {t('devices.addressLabel')}
            </label>
            <input
              id="dev-addr"
              dir="ltr"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
            />
          </div>
          <div>
            <label htmlFor="dev-width" className="block text-xs text-text-muted">
              {t('devices.widthLabel')}
            </label>
            <select
              id="dev-width"
              value={paperWidth}
              onChange={(e) => setPaperWidth(Number(e.target.value) as 80 | 58)}
              className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
            >
              {WIDTHS.map((w) => (
                <option key={w} value={w}>
                  {t(`devices.widths.${w}`)}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end gap-3">
            <label className="flex min-h-11 items-center gap-2 text-sm text-text">
              <input
                type="checkbox"
                checked={isDefault}
                onChange={(e) => setIsDefault(e.target.checked)}
              />
              {t('devices.defaultLabel')}
            </label>
            <button
              type="submit"
              className="min-h-11 rounded-button bg-primary px-5 text-sm font-semibold text-on-primary"
            >
              {t('devices.addButton')}
            </button>
          </div>
        </form>
      </section>

      {previewPng ? (
        <section className="rounded-card border border-border bg-surface p-5 space-y-3">
          <h2 className="text-base font-semibold text-text">{t('devices.previewTitle')}</h2>
          <img
            src={previewPng}
            alt={t('devices.previewTitle')}
            className="mx-auto max-w-xs border border-border bg-surface p-2"
          />
        </section>
      ) : null}

      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-text">{t('devices.listTitle')}</h2>
        {loading ? (
          <div className="rounded-card border border-border bg-surface p-6 text-sm text-text-muted">
            {t('devices.loading')}
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-card border border-border bg-surface p-6 text-sm text-text-muted">
            {t('devices.empty')}
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {items.map((d) => (
              <article
                key={d.id}
                className="rounded-card border border-border bg-surface p-5 space-y-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="font-semibold text-text">{d.name}</h3>
                    <p className="text-xs text-text-muted">
                      {t(`devices.kinds.${d.kind}`)} · {t(`devices.connections.${d.connection_type}`)} ·{' '}
                      {t(`devices.widths.${d.paper_width_mm}`)}
                    </p>
                  </div>
                  <span
                    className={`rounded-chip px-2.5 py-0.5 text-xs font-medium ${
                      d.status === 'connected'
                        ? 'bg-primary-tint text-primary'
                        : 'bg-surface-2 text-text-muted'
                    }`}
                  >
                    {d.status === 'connected'
                      ? t('devices.bridgeConnected')
                      : t('devices.bridgeDisconnected')}
                  </span>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-muted">
                  <span>
                    {t('devices.pairingLabel')}: <strong className="text-text tabular-nums">{d.pairing_code}</strong>
                  </span>
                  <button
                    type="button"
                    onClick={() => void regenCode(d.id)}
                    className="min-h-11 rounded-button border border-border-input px-3 text-xs font-medium text-text"
                  >
                    {t('devices.regenCode')}
                  </button>
                </div>

                <div className="flex flex-wrap gap-2">
                  {(d.kind === 'receipt_printer' ||
                    d.kind === 'kitchen_printer' ||
                    d.kind === 'label_printer') ? (
                    <button
                      type="button"
                      onClick={() => void testPrint(d.id)}
                      className="min-h-11 rounded-button bg-primary px-4 text-xs font-semibold text-on-primary"
                    >
                      {t('devices.testPrint')}
                    </button>
                  ) : null}
                  {(d.kind === 'cash_drawer' || d.kind === 'receipt_printer') ? (
                    <button
                      type="button"
                      onClick={() => void testDrawer(d.id)}
                      className="min-h-11 rounded-button border border-border-input bg-surface px-4 text-xs font-medium text-text"
                    >
                      {t('devices.testDrawer')}
                    </button>
                  ) : null}
                  {d.kind === 'scale' ? (
                    <button
                      type="button"
                      onClick={() => void testScale(d.id)}
                      className="min-h-11 rounded-button border border-border-input bg-surface px-4 text-xs font-medium text-text"
                    >
                      {t('devices.testScale')}
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => void removeDevice(d.id)}
                    className="min-h-11 rounded-button border border-danger px-4 text-xs font-medium text-danger"
                  >
                    {t('actions.delete')}
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
