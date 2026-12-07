import { onIonViewWillEnter, onIonViewWillLeave } from '@ionic/vue'
import { onUnmounted } from 'vue'
import { useStrips } from '../state/strips'

// Ionic keeps a left page mounted, so the view events start and stop the polling.
export function useViewPolling(onOpen: () => void): void {
  let stop: (() => void) | null = null
  const end = () => {
    stop?.()
    stop = null
  }
  onIonViewWillEnter(() => {
    end()
    onOpen()
    stop = useStrips().startPolling()
  })
  onIonViewWillLeave(end)
  onUnmounted(end)
}
