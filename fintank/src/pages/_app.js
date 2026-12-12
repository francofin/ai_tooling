import React, { useMemo } from 'react'
import Layout from '@componentsLegacy/Layout'
import { DjangoAuthProvider } from '@context/authContext'
import { PersistBootstrappedContext } from '@context/persistContext'
// import { AccountContextProvider } from "@context/accountContext";
import { Provider } from 'react-redux'
import { persistStore } from 'redux-persist'
import { wrapper } from '@/store'
import { PersistGate } from 'redux-persist/integration/react'
import 'swiper/css/bundle'
// swiper core styles
import 'swiper/css'

// modules styles
import 'swiper/css/pagination'
import 'swiper/css/navigation'

import '@fortawesome/fontawesome-svg-core/styles.css'
import '../scss/style.default.scss'

const App = ({ Component, pageProps, ...rest }) => {
  const { store, props } = wrapper.useWrappedStore(rest)

  // The persistor MUST be built from this exact store. It used to be created
  // in store.js from a separate makeStore() call, so it persisted a store no
  // component rendered from -- see the note there.
  const persistor = useMemo(() => persistStore(store), [store])

  return (
    <Provider store={store}>
      {/*
        A function child makes PersistGate render the page straight away, on the
        server too, instead of rendering nothing until the saved state has been
        restored from localStorage (which the server never has). With
        `loading={null}` every page reached crawlers and link previews as an
        empty body with no <title>. The few readers of restored state wait on
        PersistBootstrappedContext instead.
      */}
      <PersistGate persistor={persistor}>
        {(bootstrapped) => (
          <PersistBootstrappedContext.Provider value={bootstrapped}>
            <DjangoAuthProvider>
              <Layout {...pageProps}>
                <Component {...pageProps} />
              </Layout>
            </DjangoAuthProvider>
          </PersistBootstrappedContext.Provider>
        )}
      </PersistGate>
    </Provider>
  )
}

// export default wrapper.withRedux(App);
export default App
