type Draw = (seconds: number) => void

const draws = new Set<Draw>()
let request = 0

function tick(ms: number): void {
  // Requested first, so that a draw that throws does not end the loop.
  request = requestAnimationFrame(tick)
  draws.forEach((draw) => draw(ms / 1000))
}

/** All previews share one animation frame loop. Returns the function that leaves it. */
export function joinPreviewLoop(draw: Draw): () => void {
  draws.add(draw)
  if (draws.size === 1) request = requestAnimationFrame(tick)
  return () => {
    draws.delete(draw)
    if (!draws.size) cancelAnimationFrame(request)
  }
}
