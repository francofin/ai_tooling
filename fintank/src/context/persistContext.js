import { createContext, useContext } from 'react'

// True once redux-persist has restored the saved Redux state in the browser.
// Always false on the server and on the browser's first (hydrating) render, so
// both render the same HTML. Only code that must not act on the empty initial
// state needs it: /rankings/<slug> is built entirely from the restored store.
export const PersistBootstrappedContext = createContext(false)

export const usePersistBootstrapped = () => useContext(PersistBootstrappedContext)
