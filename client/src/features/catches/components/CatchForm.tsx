import { useState, type FormEvent } from 'react'
import type { CatchRecord } from '../../../types/catch'
import type {
  FishingLocation,
  FishSpecies,
} from '../../../types/location'

import {
  getErrorMessage,
  getFieldErrors,
} from '../../../services/apiClient'

import { createCatch, updateCatch } from '../api'


interface CatchFormProps {
  locations: FishingLocation[]
  species: FishSpecies[]
  initialCatch?: CatchRecord
  onSaved: () => void
  onCancel: () => void
}


function toLocalDateTime(value: string) {
  const date = new Date(value)

  date.setMinutes(
    date.getMinutes() - date.getTimezoneOffset(),
  )

  return date.toISOString().slice(0, 16)
}


export function CatchForm({
  locations,
  species,
  initialCatch,
  onSaved,
  onCancel,
}: CatchFormProps) {

  const [form, setForm] = useState({
    locationId: initialCatch?.location?.id.toString() ?? '',
    speciesId: initialCatch?.fish_species.id.toString() ?? '',
    weight: initialCatch?.weight_kg.toString() ?? '',
    length: initialCatch?.length_cm?.toString() ?? '',
    caughtAt: toLocalDateTime(
      initialCatch?.caught_at ?? new Date().toISOString(),
    ),
    notes: initialCatch?.notes ?? '',
    imageUrl: initialCatch?.image_url ?? '',
  })

  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  function changeField(
    field: keyof typeof form,
    value: string,
  ) {
    setForm((previous) => ({
      ...previous,
      [field]: value,
    }))
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()

    setSaving(true)
    setError('')

    try {
      const imageUrl = form.imageUrl.trim()

      if (imageUrl) {
        const url = new URL(imageUrl)

        if (!['http:', 'https:'].includes(url.protocol)) {
          throw new Error('Enter a valid HTTP or HTTPS image URL.')
        }
      }

      const input = {
        location_id: form.locationId
          ? Number(form.locationId)
          : null,

        fish_species_id: Number(form.speciesId),
        weight_kg: Number(form.weight),

        length_cm: form.length
          ? Number(form.length)
          : null,

        caught_at: new Date(form.caughtAt).toISOString(),
        notes: form.notes.trim() || null,
        image_url: imageUrl || null,
      }

      if (initialCatch) {
        await updateCatch(initialCatch.id, input)
      } else {
        await createCatch(input)
      }

      onSaved()

    } catch (error) {
      const fields = getFieldErrors(error)

      const details = Object.entries(fields)
        .map(([field, messages]) => (
          `${field}: ${messages.join(', ')}`
        ))
        .join(' · ')

      setError(details || getErrorMessage(error))

    } finally {
      setSaving(false)
    }
  }


  return (
    <form className="catch-form" onSubmit={handleSubmit}>

      <h2>{initialCatch ? 'Edit catch' : 'Record a catch'}</h2>

      <div className="catch-form__grid">

        <label>
          Fishing location

          <select
            required={!initialCatch}
            value={form.locationId}
            onChange={(event) =>
              changeField('locationId', event.target.value)
            }
          >
            <option value="">Select location</option>

            {locations.map((location) => (
              <option key={location.id} value={location.id}>
                {location.name}
              </option>
            ))}
          </select>
        </label>

        <label>
          Fish species

          <select
            required
            value={form.speciesId}
            onChange={(event) =>
              changeField('speciesId', event.target.value)
            }
          >
            <option value="">Select species</option>

            {species.map((fish) => (
              <option key={fish.id} value={fish.id}>
                {fish.name}
              </option>
            ))}
          </select>
        </label>

        <label>
          Weight (kg)

          <input
            required
            type="number"
            min="0.001"
            max="999.999"
            step="0.001"
            value={form.weight}
            onChange={(event) =>
              changeField('weight', event.target.value)
            }
          />
        </label>

        <label>
          Length (cm)

          <input
            required={!initialCatch}
            type="number"
            min="0.1"
            max="9999.9"
            step="0.1"
            value={form.length}
            onChange={(event) =>
              changeField('length', event.target.value)
            }
          />
        </label>

        <label>
          Date and time

          <input
            required
            type="datetime-local"
            max={toLocalDateTime(new Date().toISOString())}
            value={form.caughtAt}
            onChange={(event) =>
              changeField('caughtAt', event.target.value)
            }
          />
        </label>

        <label>
          Image URL (optional)

          <input
            type="url"
            maxLength={500}
            value={form.imageUrl}
            onChange={(event) =>
              changeField('imageUrl', event.target.value)
            }
          />
        </label>

      </div>

      <label>
        Private notes (optional)

        <textarea
          rows={4}
          maxLength={2000}
          value={form.notes}
          onChange={(event) =>
            changeField('notes', event.target.value)
          }
        />
      </label>

      {error && (
        <p className="catch-error" role="alert">
          {error}
        </p>
      )}

      <div className="catch-actions">

        <button
          type="submit"
          className="catch-button catch-button--primary"
          disabled={saving}
        >
          {saving ? 'Saving…' : 'Save catch'}
        </button>

        <button
          type="button"
          className="catch-button"
          onClick={onCancel}
          disabled={saving}
        >
          Cancel
        </button>

      </div>

    </form>
  )
}