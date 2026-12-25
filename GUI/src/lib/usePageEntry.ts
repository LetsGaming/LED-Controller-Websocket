import { onIonViewDidEnter, onIonViewWillLeave } from '@ionic/vue'
import { toValue, watch, type MaybeRefOrGetter } from 'vue'
import { strings } from '../strings'

// The first page of a visit keeps the focus where the browser put it.
let navigated = false

/** Names the page in the document title and moves the focus to its heading after a navigation. */
export function usePageEntry(title: MaybeRefOrGetter<string>, focusHeading: () => void): void {
  // Ionic keeps a left page mounted, so only the shown page may set the title.
  let shown = false
  const name = () => {
    document.title = strings.pageTitle(toValue(title))
  }

  onIonViewDidEnter(() => {
    shown = true
    name()
    if (navigated) focusHeading()
    navigated = true
  })
  onIonViewWillLeave(() => {
    shown = false
  })
  watch(
    () => toValue(title),
    () => shown && name(),
  )
}
