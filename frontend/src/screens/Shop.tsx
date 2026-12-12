import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, shopStore } from '../api/client'
import { Button } from '../components/Button'
import { ScreenHeader } from '../components/Surfaces'
import styles from './Shop.module.css'

export function Shop() {
  const navigate = useNavigate()
  const existing = shopStore.get()
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!name.trim()) {
      setError('Type your shop name to continue.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const shop = await api.createShop(name.trim())
      shopStore.set(shop.id)
      navigate('/')
    } catch {
      setError('The shop could not be saved. Check the connection and try again.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <ScreenHeader title={existing ? 'Your shop' : 'Set up your shop'} hindi="आपकी दुकान" />
      <form className={styles.form} onSubmit={submit} noValidate>
        <label className={styles.label} htmlFor="shop-name">
          Shop name
        </label>
        <input
          id="shop-name"
          className={styles.input}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Ramesh Kirana"
          autoComplete="organization"
          aria-invalid={error !== null}
          aria-describedby={error ? 'shop-error' : undefined}
        />
        {error && (
          <p id="shop-error" className={styles.error} role="alert">
            {error}
          </p>
        )}
        <Button type="submit" wide disabled={saving}>
          {saving ? 'Saving' : existing ? 'Start a new shop' : 'Save shop'}
        </Button>
      </form>
    </>
  )
}
