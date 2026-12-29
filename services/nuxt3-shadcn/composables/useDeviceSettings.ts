/**
 * State and actions behind the Settings page's External Devices card and its
 * three dialogs (add/edit, the one-time token, delete).
 *
 * Every request goes through `useDevices`; the batch names for the assignment
 * selects come from `useBatches`. The helpers that build labels and the
 * request body are pure, in `deviceSettings.ts`.
 */
import { ref } from 'vue'
import { useBatches } from '@/composables/useBatches'
import { useDevices, type Device } from '@/composables/useDevices'
import {
  deviceBatchLabel,
  deviceChangesFrom,
  deviceFormFor,
  devicePayloadFrom,
  emptyDeviceForm,
} from '@/composables/deviceSettings'
import { errorMessage } from '@/lib/errors'
import { useToast } from '@/composables/useToast'
import { askFirst } from '@/lib/askFirst'
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

export const useDeviceSettings = () => {
  const {
    getAllDevices,
    createDevice,
    regenerateToken,
    updateDevice,
    assignToBatch,
    deleteDevice,
    toggleDeviceStatus,
    ingestUrlInfo,
    applyCalibration,
  } = useDevices()

  const { batches, fetchAll: fetchBatches } = useBatches()

  const devices = ref<Device[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const showAddDevice = ref(false)
  const showEditDevice = ref(false)
  const showDeleteConfirm = ref(false)
  const editingDevice = ref<Device | null>(null)
  const deviceToDelete = ref<Device | null>(null)
  // The plaintext token, held only long enough to show it once.
  const issuedToken = ref<string | null>(null)
  const issuedTokenDevice = ref('')
  // Computed once on mount rather than per render: window.location does not
  // change under a client-only SPA, and this is read inside a dialog template.
  // Each token response replaces it, so a server-configured device address
  // (`ingest_url`, from DEVICE_INGEST_BASE_URL) is what the sheet shows.
  const urlInfo = ref(ingestUrlInfo())

  const deviceForm = ref(emptyDeviceForm())
  // Why the last Create/Update was refused, shown inside the dialog, and
  // whether one is in flight (the button is disabled meanwhile).
  const deviceFormError = ref<string | null>(null)
  const savingDevice = ref(false)
  // The same pair for the Delete dialog: why the delete was refused, shown
  // in the dialog, and whether one is in flight.
  const deleteDeviceError = ref<string | null>(null)
  const deletingDevice = ref(false)

  const batchLabel = (batchId?: number | null) =>
    deviceBatchLabel(batches.value, batchId)

  const loadDevices = async () => {
    loading.value = true
    error.value = null
    try {
      const response = await getAllDevices()
      if (response.error.value) {
        error.value = response.error.value
      } else {
        devices.value = response.data.value || []
      }
    } catch (e) {
      error.value = tx('Failed to load devices')
    } finally {
      loading.value = false
    }
  }

  const resetForm = () => {
    deviceForm.value = emptyDeviceForm()
    editingDevice.value = null
    deviceFormError.value = null
  }

  const openAddDevice = () => {
    resetForm()
    showAddDevice.value = true
  }

  /**
   * Hide the dialog (Cancel, Escape, a click outside). Deliberately does NOT
   * reset the form: it is reset when the Add dialog opens and after a
   * successful save, so nothing stale is ever shown, and a form that is never
   * emptied behind the brewer's back cannot be sent empty.
   */
  const closeDialog = () => {
    showAddDevice.value = false
    showEditDevice.value = false
    deviceFormError.value = null
  }

  const editDevice = (device: Device) => {
    editingDevice.value = device
    deviceForm.value = deviceFormFor(device)
    deviceFormError.value = null
    showEditDevice.value = true
  }

  /**
   * Create or update, and close the dialog only once the API has said yes
   * (#568). The button is a plain button, not a dialog-close primitive, so a
   * refusal leaves the dialog open with everything typed still in it and the
   * server's sentence (`errorMessageFrom`, via `useApi`) above the buttons.
   */
  const saveDevice = async () => {
    if (savingDevice.value) return
    deviceFormError.value = null
    savingDevice.value = true
    const quiet = { toastOnError: false }
    let corrected: Device | null = null
    try {
      if (editingDevice.value) {
        const changes = deviceChangesFrom(deviceForm.value, editingDevice.value)
        const response = await updateDevice(
          editingDevice.value.id,
          changes,
          quiet
        )
        if (response.error.value) {
          deviceFormError.value = response.error.value
          return
        }
        if (changes.configuration && editingDevice.value.last_seen_at) corrected = editingDevice.value
      } else {
        const response = await createDevice(devicePayloadFrom(deviceForm.value), quiet)
        if (response.error.value) {
          deviceFormError.value = response.error.value
          return
        }
        // The only moment this token exists outside the device: show it now.
        issuedToken.value = response.data.value?.token || null
        issuedTokenDevice.value = response.data.value?.name || tx('the device')
        urlInfo.value = ingestUrlInfo(response.data.value?.ingest_url)
      }
      closeDialog()
      resetForm()
      await loadDevices()
    } catch {
      deviceFormError.value = tx('The device was not saved.')
    } finally {
      savingDevice.value = false
    }
    if (corrected) await offerUnitForStored(corrected)
  }

  /** A corrected unit holds for new readings; the stored ones on request (#335). */
  const offerUnitForStored = async (device: Device) => {
    const yes = await askFirst({
      title: tx('Work out the stored readings in this unit too?'),
      description: tx(
        'The gravities "{0}" sent before were stored in the unit you just changed. If that unit was wrong, they are wrong too. Readings you corrected by hand stay as they are.',
        [device.name]
      ),
      confirmLabel: tx('Work them out again'),
      cancelLabel: tx('Leave them'),
      destructive: false,
    })
    if (!yes) return
    try {
      const result = await applyCalibration(device.id, { only_unit: true })
      useToast().success(tx('Recalculated {0}.', [plural(result.updated, 'reading')]))
    } catch (err) {
      useToast().error(errorMessage(err, tx('Could not recalculate the readings.')))
    }
  }

  // New token, assign and toggle are buttons on the device card, with no
  // dialog to hold a message: a refusal is the toast `useApi` raises with the
  // server's own sentence (`errorMessageFrom`). They used to alert() it as
  // well, on top of that toast (#568).
  const newToken = async (device: Device) => {
    // The old token cannot be had back (#464).
    const sure = await askFirst({
      title: tx('Make a new token for {0}?', [device.name]),
      description: tx('The old one stops working at once. No reading of this device is taken until the new token is set on it.'),
      confirmLabel: tx('Make new token'),
    })
    if (!sure) return
    const response = await regenerateToken(device.id)
    if (response.error.value) return
    issuedToken.value = response.data.value?.token || null
    issuedTokenDevice.value = device.name
    urlInfo.value = ingestUrlInfo(response.data.value?.ingest_url)
    await loadDevices()
  }

  const dismissToken = () => {
    issuedToken.value = null
    issuedTokenDevice.value = ''
  }

  const assignDevice = async (device: Device, value: unknown) => {
    const batchId = value === 'none' || value == null ? null : Number(value)
    if (batchId === (device.batch_id ?? null)) return
    const response = await assignToBatch(device.id, batchId)
    if (response.error.value) return
    await loadDevices()
  }

  const toggleStatus = async (device: Device) => {
    const response = await toggleDeviceStatus(device.id, !device.is_active)
    if (response.error.value) return
    await loadDevices()
  }

  const confirmDelete = (device: Device) => {
    deviceToDelete.value = device
    deleteDeviceError.value = null
    showDeleteConfirm.value = true
  }

  const closeDeleteDialog = () => {
    showDeleteConfirm.value = false
    deleteDeviceError.value = null
  }

  /**
   * Delete, and close the dialog only once the API has said yes, as
   * `saveDevice` does (#568): a refusal stays in the dialog with the server's
   * sentence instead of an alert().
   */
  const deleteDeviceConfirmed = async () => {
    if (!deviceToDelete.value || deletingDevice.value) return
    deleteDeviceError.value = null
    deletingDevice.value = true
    try {
      const response = await deleteDevice(deviceToDelete.value.id, {
        toastOnError: false,
      })
      if (response.error.value) {
        deleteDeviceError.value = response.error.value
        return
      }
      closeDeleteDialog()
      deviceToDelete.value = null
      await loadDevices()
    } catch {
      deleteDeviceError.value = tx('The device was not deleted.')
    } finally {
      deletingDevice.value = false
    }
  }

  return {
    batches,
    fetchBatches,
    devices,
    loading,
    error,
    showAddDevice,
    showEditDevice,
    showDeleteConfirm,
    editingDevice,
    deviceToDelete,
    issuedToken,
    issuedTokenDevice,
    urlInfo,
    deviceForm,
    deviceFormError,
    savingDevice,
    deleteDeviceError,
    deletingDevice,
    batchLabel,
    loadDevices,
    openAddDevice,
    closeDialog,
    editDevice,
    saveDevice,
    newToken,
    dismissToken,
    assignDevice,
    toggleStatus,
    confirmDelete,
    closeDeleteDialog,
    deleteDeviceConfirmed,
  }
}
