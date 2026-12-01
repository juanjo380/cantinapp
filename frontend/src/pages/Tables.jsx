import AddIcon from '@mui/icons-material/Add'
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlined'
import EditOutlinedIcon from '@mui/icons-material/EditOutlined'
import EventSeatOutlinedIcon from '@mui/icons-material/EventSeatOutlined'
import ReceiptLongOutlinedIcon from '@mui/icons-material/ReceiptLongOutlined'
import RemoveIcon from '@mui/icons-material/Remove'
import TableRestaurantOutlinedIcon from '@mui/icons-material/TableRestaurantOutlined'
import Alert from '@mui/material/Alert'
import Button from '@mui/material/Button'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import IconButton from '@mui/material/IconButton'
import Skeleton from '@mui/material/Skeleton'
import TextField from '@mui/material/TextField'
import CloseIcon from '@mui/icons-material/Close'
import { useEffect, useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { tablesApi } from '../api/helper'
import { useAuth } from '../auth/context'
import FormDialog from '../components/ui/FormDialog'
import LocationFilter from '../components/ui/LocationFilter'
import PageHeader from '../components/ui/PageHeader'
import ProductPickerField from '../components/ui/ProductPicker'
import { Stamp } from '../components/ui/Stamp'
import { Empty, ErrorView, Notice } from '../components/ui/States'
import { useApi } from '../hooks/useApi'
import { useLocationScope } from '../hooks/useLocationScope'
import { formatCOP, formatDateTime, formatTime, todayISO } from '../utils/format'

// Estado de la mesa (lo calcula el backend a partir de la comanda activa).
const TABLE_STATUS = {
  AVAILABLE: { tone: 'ok', label: 'Disponible' },
  OCCUPIED: { tone: 'warn', label: 'Ocupada' },
  BILLING: { tone: 'crit', label: 'Por cobrar' },
}
const ORDER_TO_TABLE = { OPEN: 'OCCUPIED', BILLING: 'BILLING' }
const REFRESH_MS = 20000 // varios meseros a la vez: la vista se actualiza sola

function TableStamp({ status }) {
  const s = TABLE_STATUS[status] ?? { tone: 'neutral', label: status }
  return <Stamp tone={s.tone}>{s.label}</Stamp>
}

export default function Tables() {
  const { isAdmin } = useAuth()
  const { locations, own } = useLocationScope()
  const [location, setLocation] = useState('')
  const [editing, setEditing] = useState(null) // null | 'new' | mesa
  const [active, setActive] = useState(null) // { table, orderId }
  const [notice, setNotice] = useState(null)
  const [opening, setOpening] = useState(null)
  const { data, loading, error, reload } = useApi(
    () => tablesApi.list({ location_id: location || undefined }),
    [location],
  )

  const busy = Boolean(editing || active)
  useEffect(() => {
    if (busy) return undefined
    const timer = setInterval(reload, REFRESH_MS)
    return () => clearInterval(timer)
  }, [busy, reload])

  async function onSelect(table) {
    setNotice(null)
    if (table.order_id) {
      setActive({ table, orderId: table.order_id })
      return
    }
    setOpening(table.id)
    try {
      const order = await tablesApi.openOrder(table.id)
      setActive({ table, orderId: order.id, order })
    } catch (err) {
      setNotice({ severity: 'error', text: err.message })
    } finally {
      setOpening(null)
      reload()
    }
  }

  const tables = data ?? []
  const count = (status) => tables.filter((t) => t.status === status).length
  const showLocation = locations.length > 0 && !own && !location

  return (
    <>
      <PageHeader title="Mesas" subtitle="Abre una cuenta por mesa, agrega lo que piden y ciérrala como venta.">
        {isAdmin && (
          <Button variant="contained" startIcon={<AddIcon />} onClick={() => setEditing('new')}>
            Nueva mesa
          </Button>
        )}
      </PageHeader>

      <div className="filter-row">
        <LocationFilter value={location} onChange={setLocation} />
        {tables.length > 0 && (
          <div className="flex flex-wrap items-center gap-2" aria-label="Resumen de mesas">
            {Object.keys(TABLE_STATUS).map((status) => (
              <Stamp key={status} tone={TABLE_STATUS[status].tone}>
                {count(status)} {TABLE_STATUS[status].label}
              </Stamp>
            ))}
          </div>
        )}
      </div>

      <Notice notice={notice} onClose={() => setNotice(null)} />

      {loading && !data ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4" aria-hidden="true">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} variant="rounded" height={132} />
          ))}
        </div>
      ) : error && !data ? (
        <ErrorView error={error} onRetry={reload} />
      ) : tables.length === 0 ? (
        <Empty
          icon={<TableRestaurantOutlinedIcon />}
          title="Todavía no hay mesas"
          action={
            isAdmin && (
              <Button variant="contained" startIcon={<AddIcon />} onClick={() => setEditing('new')}>
                Crear la primera mesa
              </Button>
            )
          }
        >
          {isAdmin
            ? 'Crea las mesas de tu local para tomar pedidos y cobrar desde aquí.'
            : 'Pide al dueño o a un administrador que cree las mesas del local.'}
        </Empty>
      ) : (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4" aria-label="Mesas">
          {tables.map((table) => (
            <li key={table.id} className="relative">
              <button
                type="button"
                onClick={() => onSelect(table)}
                disabled={opening === table.id}
                aria-label={`${table.name}: ${TABLE_STATUS[table.status]?.label}. ${
                  table.order_id ? 'Ver comanda' : 'Abrir cuenta'
                }`}
                className={`surface surface-lift flex h-full min-h-32 w-full cursor-pointer flex-col gap-2 p-4 text-left ${
                  table.status === 'AVAILABLE' ? '' : 'bg-brand-tint'
                }`}
              >
                <span className="pr-8 font-display text-lg font-bold text-ink">{table.name}</span>
                <TableStamp status={table.status} />
                {table.order_id ? (
                  <span className="mt-auto flex flex-col">
                    <span className="font-mono text-lg font-bold text-ink">{formatCOP(table.total)}</span>
                    <span className="text-xs text-ink-soft">
                      {table.items_count} u. · desde {formatTime(table.opened_at)}
                    </span>
                  </span>
                ) : (
                  <span className="mt-auto flex items-center gap-1 text-xs text-ink-soft">
                    {table.seats ? (
                      <>
                        <EventSeatOutlinedIcon sx={{ fontSize: '1rem' }} /> {table.seats} puestos
                      </>
                    ) : (
                      'Toca para abrir cuenta'
                    )}
                  </span>
                )}
                {showLocation && table.location_name && (
                  <span className="text-xs text-ink-soft">{table.location_name}</span>
                )}
              </button>
              {isAdmin && (
                <IconButton
                  size="small"
                  aria-label={`Editar ${table.name}`}
                  onClick={() => setEditing(table)}
                  sx={{ position: 'absolute', top: 8, right: 8 }}
                >
                  <EditOutlinedIcon fontSize="small" />
                </IconButton>
              )}
            </li>
          ))}
        </ul>
      )}

      {editing && (
        <TableDialog
          table={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={(text) => {
            setEditing(null)
            setNotice({ severity: 'success', text })
            reload()
          }}
        />
      )}
      {active && (
        <OrderDialog
          table={active.table}
          orderId={active.orderId}
          initial={active.order}
          onClose={() => {
            setActive(null)
            reload()
          }}
          onFinished={(text) => {
            setActive(null)
            setNotice({ severity: 'success', text })
            reload()
          }}
        />
      )}
    </>
  )
}

function TableDialog({ table, onClose, onSaved }) {
  const { main } = useLocationScope()
  const [name, setName] = useState(table?.name ?? '')
  const [seats, setSeats] = useState(table?.seats ? String(table.seats) : '')
  const [location, setLocation] = useState(table ? (table.location_id ?? '') : null) // null = sede principal
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)

  async function onSave() {
    const problem = !name.trim()
      ? 'Escribe el nombre de la mesa.'
      : seats !== '' && !(Number.isInteger(Number(seats)) && Number(seats) >= 1)
        ? 'Los puestos deben ser un número entero mayor que 0.'
        : null
    setError(problem)
    if (problem) return
    setSaving(true)
    const body = {
      name: name.trim(),
      seats: seats === '' ? null : Number(seats),
      location_id: (location ?? main) || null,
    }
    try {
      if (table) await tablesApi.update(table.id, body)
      else await tablesApi.create(body)
      onSaved(`Mesa «${body.name}» guardada.`)
    } catch (err) {
      setError(err.message)
      setSaving(false)
    }
  }

  async function onRemove() {
    setSaving(true)
    try {
      await tablesApi.remove(table.id)
      onSaved(`Mesa «${table.name}» eliminada.`)
    } catch (err) {
      setError(err.message)
      setSaving(false)
    }
  }

  return (
    <FormDialog
      title={table ? `Editar ${table.name}` : 'Nueva mesa'}
      icon={<TableRestaurantOutlinedIcon />}
      onClose={onClose}
      onSubmit={onSave}
      submitting={saving}
      error={error}
    >
      <TextField label="Nombre (p. ej. Mesa 1, Barra)" value={name} onChange={(e) => setName(e.target.value)} autoFocus fullWidth />
      <TextField
        label="Puestos (opcional)"
        type="number"
        value={seats}
        onChange={(e) => setSeats(e.target.value)}
        slotProps={{ htmlInput: { min: 1, step: 1 } }}
        fullWidth
      />
      <LocationFilter size="medium" value={location ?? main} onChange={setLocation} allLabel="Sin sede" fullWidth />
      {table && (
        <Button color="error" startIcon={<DeleteOutlineIcon />} onClick={onRemove} disabled={saving} className="self-start">
          Eliminar mesa
        </Button>
      )}
    </FormDialog>
  )
}

const emptyLine = () => ({ product: null, quantity: '1', notes: '' })

function OrderDialog({ table, orderId, initial, onClose, onFinished }) {
  const { isAdmin } = useAuth()
  // `initial`: la comanda recién abierta, para no esperar la primera carga.
  const { data: loaded, loading, error: loadError, reload } = useApi(() => tablesApi.order(orderId), [orderId])
  const [order, setOrder] = useState(null)
  const [line, setLine] = useState(emptyLine)
  const [error, setError] = useState(null)
  const [working, setWorking] = useState(false)
  const [closing, setClosing] = useState(false) // paso de confirmación del cierre
  const [saleDate, setSaleDate] = useState(todayISO())

  const current = order ?? loaded ?? initial
  const editable = current?.status === 'OPEN'

  // Ejecuta una acción que devuelve la comanda actualizada.
  async function run(action) {
    setWorking(true)
    setError(null)
    try {
      const next = await action()
      setOrder(next)
      return next
    } catch (err) {
      setError(err.status === 422 ? `${err.message}. Revisa el stock en Inventario.` : err.message)
      if (err.status === 409) {
        setOrder(null) // otra persona la cambió: muestra el estado real
        reload()
      }
      return null
    } finally {
      setWorking(false)
    }
  }

  async function onAdd() {
    const quantity = Number(line.quantity)
    if (!line.product) return setError('Elige un producto.')
    if (!(Number.isInteger(quantity) && quantity >= 1)) return setError('La cantidad debe ser un entero mayor que 0.')
    const next = await run(() =>
      tablesApi.addItem(current.id, { product_id: line.product.id, quantity, notes: line.notes.trim() || undefined }),
    )
    if (next) setLine(emptyLine())
  }

  async function onConfirmClose() {
    const closed = await run(() => tablesApi.close(current.id, saleDate))
    if (closed) {
      onFinished(
        `Cuenta de ${closed.table_name} cerrada: ${closed.sales_count} ${
          closed.sales_count === 1 ? 'venta registrada' : 'ventas registradas'
        } por ${formatCOP(closed.total)}. El inventario se actualizó.`,
      )
    } else {
      setClosing(false)
    }
  }

  async function onCancel() {
    const cancelled = await run(() => tablesApi.cancel(current.id))
    if (cancelled) onFinished(`Cuenta de ${cancelled.table_name} cancelada. No se registraron ventas.`)
  }

  const tableStatus = ORDER_TO_TABLE[current?.status] ?? 'AVAILABLE'

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle className="relative flex flex-wrap items-center gap-2 pr-12">
        <span className="flex text-brand" aria-hidden="true">
          <ReceiptLongOutlinedIcon />
        </span>
        {table.name}
        {current && <TableStamp status={tableStatus} />}
        <IconButton aria-label="Cerrar" onClick={onClose} size="small" sx={{ position: 'absolute', right: 12, top: 14 }}>
          <CloseIcon fontSize="small" />
        </IconButton>
      </DialogTitle>
      <DialogContent className="flex flex-col gap-4 pt-2">
        {loading && !current ? (
          <Skeleton variant="rounded" height={160} />
        ) : loadError && !current ? (
          <ErrorView error={loadError} onRetry={reload} />
        ) : (
          <>
            {error && <Alert severity="error" onClose={() => setError(null)}>{error}</Alert>}
            {current.status === 'BILLING' && !closing && (
              <Alert severity="info">Cuenta pedida. Para agregar o cambiar productos, reábrela.</Alert>
            )}

            {editable && !closing && (
              <div className="surface-inset flex flex-col gap-3 p-3.5 sm:flex-row sm:items-start">
                <ProductPickerField
                  value={line.product}
                  onChange={(product) => setLine((l) => ({ ...l, product }))}
                  helperText={line.product ? `${formatCOP(line.product.price)} · stock ${line.product.stock_quantity}` : ' '}
                  className="sm:flex-1"
                  size="small"
                />
                <TextField
                  label="Cant."
                  type="number"
                  size="small"
                  value={line.quantity}
                  onChange={(e) => setLine((l) => ({ ...l, quantity: e.target.value }))}
                  slotProps={{ htmlInput: { min: 1, step: 1 } }}
                  className="sm:w-24"
                />
                <TextField
                  label="Nota (opcional)"
                  size="small"
                  value={line.notes}
                  onChange={(e) => setLine((l) => ({ ...l, notes: e.target.value }))}
                  slotProps={{ htmlInput: { maxLength: 200 } }}
                  className="sm:w-48"
                />
                <Button variant="contained" startIcon={<AddIcon />} onClick={onAdd} disabled={working}>
                  Agregar
                </Button>
              </div>
            )}

            <OrderLines order={current} editable={editable && !closing} working={working} run={run} />

            <div className="flex items-end justify-between gap-4 border-t-2 border-edge pt-3">
              <span className="text-sm text-ink-soft">
                Abierta {formatDateTime(current.opened_at)} · {current.items_count} u.
              </span>
              <span className="text-right">
                <span className="block text-stamp font-bold tracking-stamp uppercase text-ink-soft">Total</span>
                <span className="font-mono text-2xl font-bold text-brand-ink">{formatCOP(current.total)}</span>
              </span>
            </div>

            {closing && (
              <div className="surface-inset flex flex-col gap-3 p-3.5">
                <p className="text-sm text-ink">
                  Se registrará {current.items.length === 1 ? 'una venta' : `${current.items.length} ventas`} por{' '}
                  <strong>{formatCOP(current.total)}</strong> (origen «Mesa») y se descontará el inventario. Las verás
                  en <RouterLink to="/ventas" className="sketch-link">Ventas</RouterLink>.
                </p>
                <TextField
                  type="date"
                  label="Fecha de la venta"
                  size="small"
                  value={saleDate}
                  onChange={(e) => setSaleDate(e.target.value)}
                  slotProps={{ inputLabel: { shrink: true } }}
                  className="self-start"
                />
              </div>
            )}
          </>
        )}
      </DialogContent>
      {current && (
        <DialogActions className="flex-wrap gap-1">
          {closing ? (
            <>
              <Button onClick={() => setClosing(false)} disabled={working}>
                Volver
              </Button>
              <Button variant="contained" onClick={onConfirmClose} disabled={working || !saleDate}>
                {working ? 'Cerrando…' : `Confirmar cobro de ${formatCOP(current.total)}`}
              </Button>
            </>
          ) : (
            <>
              {(isAdmin || current.items.length === 0) && (
                <Button color="error" onClick={onCancel} disabled={working} className="mr-auto">
                  Cancelar cuenta
                </Button>
              )}
              {current.status === 'OPEN' && (
                <Button
                  variant="outlined"
                  onClick={() => run(() => tablesApi.requestBill(current.id))}
                  disabled={working || current.items.length === 0}
                >
                  Pedir cuenta
                </Button>
              )}
              {current.status === 'BILLING' && (
                <Button variant="outlined" onClick={() => run(() => tablesApi.reopen(current.id))} disabled={working}>
                  Reabrir
                </Button>
              )}
              <Button
                variant="contained"
                onClick={() => {
                  setSaleDate(todayISO())
                  setClosing(true)
                }}
                disabled={working || current.items.length === 0}
              >
                Cerrar y cobrar
              </Button>
            </>
          )}
        </DialogActions>
      )}
    </Dialog>
  )
}

function OrderLines({ order, editable, working, run }) {
  if (!order.items.length) {
    return (
      <Empty icon={<ReceiptLongOutlinedIcon />} title="Comanda vacía">
        {editable ? 'Agrega lo que pide la mesa.' : 'No hay productos en esta cuenta.'}
      </Empty>
    )
  }
  const setQuantity = (item, quantity) =>
    run(() =>
      quantity < 1
        ? tablesApi.removeItem(order.id, item.id)
        : tablesApi.updateItem(order.id, item.id, { quantity }),
    )

  return (
    <ul className="surface divide-y-2 divide-dashed divide-line" aria-label="Detalle de la comanda">
      {order.items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-center gap-3 px-4 py-2.5">
          <span className="flex min-w-40 flex-1 flex-col">
            <span className="font-medium text-ink">{item.product_name}</span>
            <span className="text-xs text-ink-soft">
              {formatCOP(item.unit_price)} c/u{item.notes ? ` · ${item.notes}` : ''}
            </span>
          </span>
          <span className="flex items-center gap-1">
            {editable && (
              <IconButton
                size="small"
                aria-label={`Quitar una unidad de ${item.product_name}`}
                onClick={() => setQuantity(item, item.quantity - 1)}
                disabled={working}
              >
                <RemoveIcon fontSize="small" />
              </IconButton>
            )}
            <span className="min-w-8 text-center font-mono font-bold" aria-label="Cantidad">
              {item.quantity}
            </span>
            {editable && (
              <IconButton
                size="small"
                aria-label={`Agregar una unidad de ${item.product_name}`}
                onClick={() => setQuantity(item, item.quantity + 1)}
                disabled={working}
              >
                <AddIcon fontSize="small" />
              </IconButton>
            )}
          </span>
          <span className="w-28 text-right font-mono font-bold text-ink">{formatCOP(item.subtotal)}</span>
          {editable && (
            <IconButton
              size="small"
              color="error"
              aria-label={`Quitar ${item.product_name} de la comanda`}
              onClick={() => run(() => tablesApi.removeItem(order.id, item.id))}
              disabled={working}
            >
              <DeleteOutlineIcon fontSize="small" />
            </IconButton>
          )}
        </li>
      ))}
    </ul>
  )
}
