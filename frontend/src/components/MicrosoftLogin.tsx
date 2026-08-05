import { getMicrosoftLoginUrl } from '../lib/api'

interface MicrosoftLoginProps {
  loading: boolean
  message: string | null
}

export function MicrosoftLogin({ loading, message }: MicrosoftLoginProps) {
  return (
    <main className="grid min-h-screen place-items-center bg-canvas px-4 py-10">
      <section className="w-full max-w-md rounded-3xl border border-white/80 bg-white p-8 shadow-xl shadow-stone-900/10">
        <div className="mb-6 flex h-12 w-12 items-center justify-center rounded-2xl bg-forest-900 font-bold text-white">
          NF
        </div>
        <p className="text-sm font-semibold uppercase tracking-[0.18em] text-forest-700">
          Northstar Facilities B.V.
        </p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-stone-950">
          Invoice Review
        </h1>
        {loading ? (
          <p className="mt-4 text-stone-600" role="status">
            Checking your secure session…
          </p>
        ) : (
          <>
            <p className="mt-4 leading-7 text-stone-600">
              Sign in with an approved personal Microsoft account to review financial documents.
            </p>
            {message !== null && (
              <p
                className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
                role="alert"
              >
                {message}
              </p>
            )}
            <button
              type="button"
              onClick={() => window.location.assign(getMicrosoftLoginUrl())}
              className="mt-6 w-full rounded-xl bg-forest-900 px-4 py-3 font-semibold text-white transition hover:bg-forest-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-forest-700"
            >
              Sign in with Microsoft
            </button>
          </>
        )}
      </section>
    </main>
  )
}
