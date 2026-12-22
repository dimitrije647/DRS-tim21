import { useState } from 'react'

interface LocationImageProps {
  imageUrl: string | null
  locationName: string
  className: string
  fallbackClassName: string
}

function ImageFallback({ locationName, className }: { locationName: string; className: string }) {
  return (
    <div className={className} role="img" aria-label={`No image available for ${locationName}`}>
      <span aria-hidden="true">⌁</span>
      <span>Fishing spot</span>
    </div>
  )
}

function ImageRequest({
  imageUrl,
  locationName,
  className,
  fallbackClassName,
}: LocationImageProps & { imageUrl: string }) {
  const [failed, setFailed] = useState(false)

  if (failed) {
    return <ImageFallback locationName={locationName} className={fallbackClassName} />
  }

  return (
    <img
      className={className}
      src={imageUrl}
      alt={`Fishing location: ${locationName}`}
      loading="lazy"
      onError={() => setFailed(true)}
    />
  )
}

export function LocationImage(props: LocationImageProps) {
  const { imageUrl, locationName, className, fallbackClassName } = props

  if (!imageUrl) {
    return <ImageFallback locationName={locationName} className={fallbackClassName} />
  }

  return (
    <ImageRequest
      key={imageUrl}
      imageUrl={imageUrl}
      locationName={locationName}
      className={className}
      fallbackClassName={fallbackClassName}
    />
  )
}
