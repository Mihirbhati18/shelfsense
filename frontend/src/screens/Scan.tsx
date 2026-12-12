import { useCallback, useEffect, useRef, useState, type ChangeEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, shopStore } from '../api/client'
import { advice, assess, measure, ReadyStreak, type Assessment } from '../camera/quality'
import { Icon } from '../components/Icon'
import { Glass } from '../components/Surfaces'
import styles from './Scan.module.css'

type CameraState = 'starting' | 'live' | 'unavailable'
type Stage = { kind: 'aiming' } | { kind: 'uploading' } | { kind: 'failed'; message: string }

const ANALYSE_EVERY_MS = 250
const ANALYSE_WIDTH = 160

function beep() {
  navigator.vibrate?.(60)
  try {
    const audio = new AudioContext()
    const tone = audio.createOscillator()
    const gain = audio.createGain()
    tone.frequency.value = 880
    gain.gain.value = 0.15
    tone.connect(gain).connect(audio.destination)
    tone.start()
    tone.stop(audio.currentTime + 0.12)
  } catch {
    /* no audio: the vibration and the screen change are enough */
  }
}

/** Browsers only offer the camera on secure pages (https or localhost). */
function cameraSupported(): boolean {
  const devices = (navigator as { mediaDevices?: MediaDevices }).mediaDevices
  return typeof devices?.getUserMedia === 'function'
}

function CheckChip({ label, ok }: { label: string; ok: boolean }) {
  return (
    <span className={ok ? styles.chip : `${styles.chip} ${styles.chipWarn}`}>
      {ok && <Icon name="check" size={16} strokeWidth={3} />}
      {label}
    </span>
  )
}

export function Scan() {
  const navigate = useNavigate()
  const shopId = shopStore.get()
  const videoRef = useRef<HTMLVideoElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const [camera, setCamera] = useState<CameraState>(cameraSupported() ? 'starting' : 'unavailable')
  const [check, setCheck] = useState<Assessment | null>(null)
  const [auto, setAuto] = useState(true)
  const [stage, setStage] = useState<Stage>({ kind: 'aiming' })

  const upload = useCallback(
    async (photo: Blob) => {
      if (shopId === null) return
      setStage({ kind: 'uploading' })
      try {
        const scan = await api.createScan(shopId, photo)
        navigate(`/review/${scan.id}`, { state: { photoUrl: URL.createObjectURL(photo) } })
      } catch {
        setStage({
          kind: 'failed',
          message: 'The photo could not be checked. Check the connection and try again.',
        })
      }
    },
    [navigate, shopId],
  )

  const capture = useCallback(() => {
    const video = videoRef.current
    if (!video || !video.videoWidth) return
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    canvas.getContext('2d')?.drawImage(video, 0, 0)
    canvas.toBlob((blob) => blob && upload(blob), 'image/jpeg', 0.9)
  }, [upload])

  // Start the rear camera.
  useEffect(() => {
    if (camera !== 'starting') return
    let stream: MediaStream | null = null
    let cancelled = false
    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: 'environment', width: { ideal: 1920 } }, audio: false })
      .then((s) => {
        if (cancelled) {
          s.getTracks().forEach((t) => t.stop())
          return
        }
        stream = s
        if (videoRef.current) videoRef.current.srcObject = s
        setCamera('live')
      })
      .catch(() => setCamera('unavailable'))
    return () => {
      cancelled = true
      stream?.getTracks().forEach((t) => t.stop())
    }
  }, [camera])

  // Check small frames a few times a second; capture after a steady streak.
  useEffect(() => {
    if (camera !== 'live' || stage.kind !== 'aiming') return
    const canvas = document.createElement('canvas')
    const context = canvas.getContext('2d', { willReadFrequently: true })
    const streak = new ReadyStreak()
    let previous: Float32Array | null = null
    const timer = window.setInterval(() => {
      const video = videoRef.current
      if (!video || !context || !video.videoWidth) return
      canvas.width = ANALYSE_WIDTH
      canvas.height = Math.round((video.videoHeight / video.videoWidth) * ANALYSE_WIDTH)
      context.drawImage(video, 0, 0, canvas.width, canvas.height)
      const { grey, measures } = measure(context.getImageData(0, 0, canvas.width, canvas.height), previous)
      previous = grey
      const result = assess(measures)
      setCheck(result)
      if (streak.push(result.ready) && auto) {
        window.clearInterval(timer)
        beep()
        capture()
      }
    }, ANALYSE_EVERY_MS)
    return () => window.clearInterval(timer)
  }, [auto, camera, capture, stage.kind])

  function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (file) void upload(file)
  }

  if (shopId === null) {
    return (
      <div className={styles.plain}>
        <p>Set up your shop before scanning.</p>
        <Link to="/shop">Set up shop</Link>
      </div>
    )
  }

  const filePicker = (
    <input
      ref={fileRef}
      className="visually-hidden"
      type="file"
      accept="image/*"
      capture="environment"
      aria-label="Choose a shelf photo"
      onChange={choose}
    />
  )

  return (
    <div className={styles.screen}>
      {/* One video element for the whole life of the screen, so the stream stays attached. */}
      <video
        ref={videoRef}
        className={styles.video}
        hidden={camera !== 'live'}
        autoPlay
        playsInline
        muted
        aria-label="Camera view"
      />
      {camera !== 'live' && (
        <div className={styles.noCamera}>
          <p>
            {camera === 'starting'
              ? 'Starting the camera'
              : 'The camera is not available here. Choose a photo of the shelf instead.'}
          </p>
        </div>
      )}

      <Glass className={styles.top}>
        <Link to="/" className={styles.close} aria-label="Close camera">
          <Icon name="cross" size={22} strokeWidth={2.6} />
        </Link>
        <div className={styles.topText}>
          <strong>Photograph one shelf</strong>
          <span>Fit the whole shelf in the frame</span>
        </div>
      </Glass>

      {camera === 'live' && check && stage.kind === 'aiming' && (
        <div className={styles.chips} role="status" aria-live="polite">
          <CheckChip label="Light" ok={check.light === 'ok'} />
          <CheckChip label="Focus" ok={check.focus === 'ok'} />
          <CheckChip label={check.ready ? 'Steady' : advice(check)} ok={check.ready} />
        </div>
      )}

      <Glass className={styles.bottom}>
        {stage.kind === 'uploading' ? (
          <p className={styles.working} role="status">
            Finding every packet on the shelf
          </p>
        ) : (
          <>
            <div className={styles.bottomText}>
              {stage.kind === 'failed' ? (
                <span role="alert" className={styles.failed}>
                  {stage.message}
                </span>
              ) : camera === 'live' ? (
                <label className={styles.auto}>
                  <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
                  Take the photo when steady
                </label>
              ) : (
                <span>Use a photo from the gallery or the phone camera</span>
              )}
            </div>
            {camera === 'live' ? (
              <button type="button" className={styles.shutter} onClick={capture} aria-label="Take photo now">
                <span />
              </button>
            ) : (
              <button type="button" className={styles.choose} onClick={() => fileRef.current?.click()}>
                Choose a photo
              </button>
            )}
          </>
        )}
      </Glass>
      {filePicker}
    </div>
  )
}
