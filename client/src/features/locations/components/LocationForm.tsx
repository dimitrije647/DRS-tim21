import { useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { ApiRequestError, getErrorMessage, getFieldErrors } from '../../../services/apiClient'
import type { ValidationErrorDetails } from '../../../types/api'
import {
  DIFFICULTIES, SEASONS, TIMES_OF_DAY, WATER_TYPES,
  type FishingLocationInput, type FishSpecies,
} from '../../../types/location'
import { emptyLocation, validateLocation, type LocationDraft } from '../locationForm'

interface Props {
  species: FishSpecies[]
  initialValues?: LocationDraft
  cancelTo: string
  submitLabel: string
  onSubmit: (input: FishingLocationInput) => Promise<void>
}

function submissionMessage(error: unknown) {
  if (error instanceof ApiRequestError) {
    switch (error.status) {
      case null: return 'We could not confirm the result. Check the locations list before submitting again to avoid duplicates.'
      case 400: return getErrorMessage(error)
      case 409: return 'The submitted information conflicts with current data. Review your entries.'
      case 503: return 'The service is temporarily unavailable. Please try again later.'
      case 500: return 'The server encountered an error. Check the locations list before retrying.'
    }
  }
  return 'Could not save the location. Please try again later.'
}

export function LocationForm({ species, initialValues = emptyLocation, cancelTo, submitLabel, onSubmit }: Props) {
  const [draft, setDraft] = useState(initialValues)
  const [errors, setErrors] = useState<ValidationErrorDetails>({})
  const [summary, setSummary] = useState('')
  const [saving, setSaving] = useState(false)
  const pending = useRef(false)
  const form = useRef<HTMLFormElement>(null)
  const focusError = useRef(false)

  useLayoutEffect(() => {
    if (!focusError.current || saving) return
    focusError.current = false
    form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
  }, [errors, saving])

  function change<K extends keyof LocationDraft>(key: K, value: LocationDraft[K]) {
    setDraft(previous => ({ ...previous, [key]: value }))
    if (errors[key]) {
      const updated = { ...errors }
      delete updated[key]
      setErrors(updated)
    }
    setSummary('')
  }

  function report(fields: ValidationErrorDetails, fallback: string) {
    focusError.current = true
    setErrors(fields)
    const unknown = Object.entries(fields).filter(([key]) => !Object.hasOwn(emptyLocation, key))
    setSummary([fallback, ...unknown.flatMap(([key, messages]) => messages.map(m => `${key}: ${m}`))].join(' '))
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (pending.current) return
    const result = validateLocation(draft, species, initialValues)
    if ('errors' in result) {
      report(result.errors, 'Check the highlighted fields.')
      return
    }
    pending.current = true
    setSaving(true)
    setSummary('')
    setErrors({})
    try {
      await onSubmit(result.input)
    } catch (error) {
      if (form.current) report(getFieldErrors(error), submissionMessage(error))
    } finally {
      pending.current = false
      if (form.current) setSaving(false)
    }
  }

  function feedback(key: keyof LocationDraft) {
    return errors[key] && <span className="location-form__error" id={`${key}-error`}>{errors[key].join(' ')}</span>
  }

  function accessibility(key: keyof LocationDraft) {
    return {
      'aria-invalid': !!errors[key],
      'aria-describedby': errors[key] ? `${key}-error` : undefined,
    }
  }

  function field(key: Exclude<keyof LocationDraft, 'fish_species_ids'>, label: string,
                 kind: 'text' | 'textarea' | 'decimal' | 'numeric' | 'url' | readonly string[] = 'text',
                 required = true) {
    const props = {
      id: key, name: key, value: draft[key], required, ...accessibility(key),
      onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
        change(key, event.target.value),
    }
    return (
      <div className="location-form__field">
        <label htmlFor={key}>{label}{required && ' *'}</label>
        {typeof kind !== 'string' ? (
          <select {...props}>
            <option value="">Select an option</option>
            {kind.map(value => <option key={value} value={value}>
              {value[0] + value.slice(1).toLowerCase().replaceAll('_', ' ')}
            </option>)}
          </select>
        ) : kind === 'url' ? (
          <textarea {...props} rows={1} inputMode="url" />
        ) : kind === 'textarea' ? <textarea {...props} rows={3} /> : (
          <input {...props} type="text" inputMode={kind} />
        )}
        {feedback(key)}
      </div>
    )
  }

  return (
    <form ref={form} className="location-form" noValidate onSubmit={handleSubmit} aria-busy={saving}>
      <p>* Required fields</p>
      <fieldset disabled={saving}>
        <legend>Basic information</legend>
        {field('name', 'Location name')}
        {field('description', 'Description', 'textarea', false)}
      </fieldset>
      <fieldset disabled={saving}>
        <legend>Coordinates and water type</legend>
        <p>Use up to six decimal places for coordinates.</p>
        <div className="location-form__grid">
          {/* Some mobile decimal keyboards omit the minus sign. */}
          {field('latitude', 'Latitude (−90 to 90)')}
          {field('longitude', 'Longitude (−180 to 180)')}
        </div>
        {field('water_type', 'Water type', WATER_TYPES)}
      </fieldset>
      <fieldset disabled={saving}>
        <legend>Target fish species *</legend>
        <p>Select at least one species.</p>
        <div className="location-form__species">
          {species.map(({ id, name }) => (
            <label key={id}>
              <input type="checkbox" name="fish_species_ids" value={id}
                checked={draft.fish_species_ids.includes(id)} {...accessibility('fish_species_ids')}
                onChange={event => change('fish_species_ids', event.target.checked
                  ? [...draft.fish_species_ids, id]
                  : draft.fish_species_ids.filter(value => value !== id))} />
              {name}
            </label>
          ))}
        </div>
        {feedback('fish_species_ids')}
      </fieldset>
      <fieldset disabled={saving}>
        <legend>Fishing recommendations</legend>
        <div className="location-form__grid">
          {field('recommended_season', 'Season', SEASONS)}
          {field('recommended_time_of_day', 'Time of day', TIMES_OF_DAY)}
          {field('recommended_duration_hours', 'Duration (0.1–720 hours, one decimal place)', 'decimal')}
          {field('recommended_anglers', 'Number of anglers (1–50)', 'numeric')}
          {field('difficulty', 'Difficulty', DIFFICULTIES)}
        </div>
        {field('equipment_and_bait', 'Equipment and bait', 'textarea', false)}
        {field('fishing_technique', 'Fishing technique (up to 200 characters)', 'text', false)}
      </fieldset>
      <fieldset disabled={saving}>
        <legend>Additional information</legend>
        {field('image_url', 'Image URL (HTTP or HTTPS, up to 500 characters)', 'url', false)}
        {field('tags', 'Tags (one per line, up to 10 lines of 40 characters each)', 'textarea', false)}
      </fieldset>
      {summary && <p className="location-form__error" role="alert">{summary}</p>}
      <div className="location-form__actions">
        <Link to={cancelTo}>Cancel</Link>
        <button className="location-create-action" type="submit" disabled={saving}>
          {saving ? 'Saving…' : submitLabel}
        </button>
      </div>
    </form>
  )
}
