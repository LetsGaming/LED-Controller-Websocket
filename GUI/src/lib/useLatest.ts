/** Numbers the commands of each key, so that an answer can tell whether a newer command exists. */
export function useLatest<Key extends string>() {
  const newest = new Map<Key, number>()
  return (key: Key) => {
    const seq = (newest.get(key) ?? 0) + 1
    newest.set(key, seq)
    return { seq, isLatest: () => newest.get(key) === seq }
  }
}
