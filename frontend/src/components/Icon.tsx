const paths = {
  home: <path d="M4 11l8-7 8 7v9H4z" />,
  list: <path d="M4 6h16M4 12h16M4 18h10" />,
  camera: (
    <>
      <path d="M4 8h3l2-3h6l2 3h3v11H4z" />
      <circle cx="12" cy="13" r="3.5" />
    </>
  ),
  receipt: <path d="M6 4h12v16l-3-2-3 2-3-2-3 2z" />,
  shop: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 20c1.5-4 14.5-4 16 0" />
    </>
  ),
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  question: (
    <>
      <path d="M9 9.5a3 3 0 1 1 4.2 2.8c-.8.3-1.2 1-1.2 1.8v.6" />
      <path d="M12 18h.01" />
    </>
  ),
  cross: <path d="M6 6l12 12M18 6L6 18" />,
  back: <path d="M15 5l-7 7 7 7" />,
  forward: <path d="M9 5l7 7-7 7" />,
  whatsapp: <path d="M4 20l1.6-4.4A8 8 0 1 1 9 19z" />,
}

export type IconName = keyof typeof paths

interface IconProps {
  name: IconName
  size?: number
  strokeWidth?: number
}

/** Stroke icons, drawn inline so they take the text colour. Always decorative:
 *  the control that holds one carries the accessible name. */
export function Icon({ name, size = 24, strokeWidth = 2.4 }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {paths[name]}
    </svg>
  )
}
