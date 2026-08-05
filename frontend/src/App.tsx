import { useEffect, useRef, useState } from 'react'

import { AppHeader } from './components/AppHeader'
import { HistoryScreen } from './components/HistoryScreen'
import { MicrosoftLogin } from './components/MicrosoftLogin'
import { ProcessingStatus } from './components/ProcessingStatus'
import { ReviewScreen } from './components/ReviewScreen'
import { WelcomeUploadScreen } from './components/WelcomeUploadScreen'
import {
  ApiError,
  approveReview,
  configureAuthentication,
  deleteReview,
  draftCorrectionEmail,
  getReview,
  getSession,
  listGlAccounts,
  listReviews,
  logout,
  processReview,
  rejectReview,
  updateReview,
  uploadReview,
} from './lib/api'
import type {
  AuthSession,
  CorrectionEmailDraft,
  GlAccount,
  Review,
  ReviewSummary,
  ReviewUpdateInput,
} from './lib/types'

type AppView = 'welcome' | 'processing' | 'review' | 'history'
type WelcomePhase = 'idle' | 'selected' | 'uploading' | 'error'

interface WorkflowError {
  message: string
  status: number | null
}

function App() {
  const [authSession, setAuthSession] = useState<AuthSession | null>(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [loginMessage, setLoginMessage] = useState<string | null>(() => callbackMessage())
  const [signOutBusy, setSignOutBusy] = useState(false)
  const [signOutError, setSignOutError] = useState<string | null>(null)

  useEffect(() => {
    if (window.location.search !== '') {
      window.history.replaceState({}, document.title, window.location.pathname)
    }
    let active = true
    void getSession()
      .then((session) => {
        if (!active) return
        setAuthSession(session)
        setLoginMessage(null)
      })
      .catch((reason: unknown) => {
        if (!active) return
        const error = workflowError(reason)
        if (error.status === 403) {
          setLoginMessage('This Microsoft account is no longer allowed to use Invoice Review.')
        } else if (error.status !== 401) {
          setLoginMessage(error.message)
        }
      })
      .finally(() => {
        if (active) setAuthLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (authSession === null) {
      configureAuthentication(null, null)
      return
    }
    configureAuthentication(authSession.csrfToken, () => {
      configureAuthentication(null, null)
      setAuthSession(null)
      setLoginMessage('Your secure session expired. Sign in again to continue.')
    })
    return () => configureAuthentication(null, null)
  }, [authSession])

  async function signOut() {
    if (signOutBusy) return
    setSignOutBusy(true)
    setSignOutError(null)
    try {
      await logout()
      configureAuthentication(null, null)
      setAuthSession(null)
      setLoginMessage('You have signed out securely.')
    } catch (reason: unknown) {
      setSignOutError(errorMessage(reason))
    } finally {
      setSignOutBusy(false)
    }
  }

  if (authLoading) return <MicrosoftLogin loading message={null} />
  if (authSession === null) return <MicrosoftLogin loading={false} message={loginMessage} />

  return (
    <ReviewWorkspace
      session={authSession}
      signOutBusy={signOutBusy}
      signOutError={signOutError}
      onSignOut={() => void signOut()}
    />
  )
}

function ReviewWorkspace({
  session,
  signOutBusy,
  signOutError,
  onSignOut,
}: {
  session: AuthSession
  signOutBusy: boolean
  signOutError: string | null
  onSignOut: () => void
}) {
  const [view, setView] = useState<AppView>('welcome')
  const [welcomePhase, setWelcomePhase] = useState<WelcomePhase>('idle')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const previewUrlRef = useRef<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [welcomeError, setWelcomeError] = useState<WorkflowError | null>(null)

  const [currentReview, setCurrentReview] = useState<Review | null>(null)
  const [processingRunning, setProcessingRunning] = useState(false)
  const [processingStage, setProcessingStage] = useState(0)
  const [processingError, setProcessingError] = useState<WorkflowError | null>(null)
  const processingTimers = useRef<number[]>([])

  const [requestBusy, setRequestBusy] = useState(false)
  const requestInFlight = useRef(false)
  const [actionError, setActionError] = useState<string | null>(null)

  const [glAccounts, setGlAccounts] = useState<GlAccount[]>([])
  const [glLoading, setGlLoading] = useState(false)
  const [glError, setGlError] = useState<string | null>(null)

  const [historyItems, setHistoryItems] = useState<ReviewSummary[]>([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [openingHistoryId, setOpeningHistoryId] = useState<string | null>(null)

  useEffect(
    () => () => {
      releaseObjectUrl(previewUrlRef)
      clearProcessingTimers(processingTimers)
    },
    [],
  )

  function selectFile(file: File) {
    releasePreview()
    const nextPreviewUrl = URL.createObjectURL(file)
    previewUrlRef.current = nextPreviewUrl
    setPreviewUrl(nextPreviewUrl)
    setSelectedFile(file)
    setWelcomePhase('selected')
    setWelcomeError(null)
    setNotice(null)
  }

  function releasePreview() {
    releaseObjectUrl(previewUrlRef)
    setPreviewUrl(null)
  }

  function newReview(nextNotice: string | null = null) {
    if (requestInFlight.current) return
    releasePreview()
    clearProcessingTimers(processingTimers)
    setSelectedFile(null)
    setWelcomePhase('idle')
    setWelcomeError(null)
    setProcessingError(null)
    setCurrentReview(null)
    setActionError(null)
    setNotice(nextNotice)
    setView('welcome')
  }

  async function uploadAndProcess() {
    if (selectedFile === null || requestInFlight.current) return
    requestInFlight.current = true
    setRequestBusy(true)
    setWelcomePhase('uploading')
    setWelcomeError(null)

    try {
      const uploaded = await uploadReview(selectedFile)
      releasePreview()
      setSelectedFile(null)
      setCurrentReview(uploaded)
      setView('processing')
      await performProcessing(uploaded)
    } catch (reason: unknown) {
      setWelcomeError(workflowError(reason))
      setWelcomePhase('error')
      setView('welcome')
    } finally {
      requestInFlight.current = false
      setRequestBusy(false)
    }
  }

  async function startExistingProcess() {
    if (currentReview === null || requestInFlight.current) return
    requestInFlight.current = true
    setRequestBusy(true)
    try {
      await performProcessing(currentReview)
    } finally {
      requestInFlight.current = false
      setRequestBusy(false)
    }
  }

  async function performProcessing(review: Review) {
    setCurrentReview(review)
    setView('processing')
    setProcessingRunning(true)
    setProcessingError(null)
    beginEstimatedProgress(processingTimers, setProcessingStage)

    try {
      const processed = await processReview(review.id)
      clearProcessingTimers(processingTimers)
      setProcessingStage(4)
      setCurrentReview(processed)
      if (
        (processed.status === 'ready' ||
          processed.status === 'approved' ||
          processed.status === 'rejected') &&
        processed.extraction !== null
      ) {
        setActionError(null)
        setView('review')
        void loadGlCatalog()
      } else {
        setProcessingError({
          status: null,
          message: 'The backend completed without returning a review-ready result.',
        })
      }
    } catch (reason: unknown) {
      clearProcessingTimers(processingTimers)
      const error = workflowError(reason)
      setProcessingError(error)
      try {
        setCurrentReview(await getReview(review.id))
      } catch {
        setCurrentReview(review)
      }
      setView('processing')
    } finally {
      setProcessingRunning(false)
    }
  }

  async function refreshCurrentReview() {
    if (currentReview === null || requestInFlight.current) return
    requestInFlight.current = true
    setRequestBusy(true)
    setProcessingError(null)
    try {
      const refreshed = await getReview(currentReview.id)
      setCurrentReview(refreshed)
      if (
        (refreshed.status === 'ready' ||
          refreshed.status === 'approved' ||
          refreshed.status === 'rejected') &&
        refreshed.extraction !== null
      ) {
        setView('review')
        void loadGlCatalog()
      }
    } catch (reason: unknown) {
      setProcessingError(workflowError(reason))
    } finally {
      requestInFlight.current = false
      setRequestBusy(false)
    }
  }

  async function loadGlCatalog() {
    if (glLoading) return
    setGlLoading(true)
    setGlError(null)
    try {
      setGlAccounts(await listGlAccounts())
    } catch (reason: unknown) {
      setGlError(errorMessage(reason))
    } finally {
      setGlLoading(false)
    }
  }

  async function acceptCurrentReview(update: ReviewUpdateInput) {
    if (currentReview === null || requestInFlight.current) return
    requestInFlight.current = true
    setRequestBusy(true)
    setActionError(null)
    try {
      let refreshed = currentReview
      if (update.fields !== undefined || 'selectedGlAccountCode' in update) {
        refreshed = await updateReview(currentReview.id, update)
        setCurrentReview(refreshed)
      }
      if (refreshed.approvalBlockers.length > 0) {
        setActionError(
          `Corrections were saved, but approval is still blocked: ${refreshed.approvalBlockers.join(' ')}`,
        )
        return
      }
      setCurrentReview(await approveReview(refreshed.id))
    } catch (reason: unknown) {
      setActionError(errorMessage(reason))
    } finally {
      requestInFlight.current = false
      setRequestBusy(false)
    }
  }

  async function rejectCurrentReview(reason: string) {
    if (currentReview === null || requestInFlight.current) return
    requestInFlight.current = true
    setRequestBusy(true)
    setActionError(null)
    try {
      const rejected = await rejectReview(currentReview.id, reason)
      setCurrentReview(rejected)
      requestInFlight.current = false
      setRequestBusy(false)
      newReview(`Review rejected. “${rejected.originalFilename}” remains available in history.`)
    } catch (failure: unknown) {
      setActionError(errorMessage(failure))
      requestInFlight.current = false
      setRequestBusy(false)
    }
  }

  function draftCurrentCorrectionEmail(): Promise<CorrectionEmailDraft> {
    if (currentReview === null) return Promise.reject(new Error('No review is open.'))
    return draftCorrectionEmail(currentReview.id)
  }

  function showHistory() {
    if (requestInFlight.current) return
    releasePreview()
    setSelectedFile(null)
    setWelcomePhase('idle')
    setWelcomeError(null)
    setNotice(null)
    setView('history')
    void loadHistory()
  }

  async function loadHistory() {
    setHistoryLoading(true)
    setHistoryError(null)
    try {
      setHistoryItems(await listReviews())
    } catch (reason: unknown) {
      setHistoryError(errorMessage(reason))
    } finally {
      setHistoryLoading(false)
    }
  }

  async function openHistoryReview(reviewId: string) {
    if (openingHistoryId !== null) return
    setOpeningHistoryId(reviewId)
    setHistoryError(null)
    try {
      const review = await getReview(reviewId)
      setCurrentReview(review)
      setActionError(null)
      setProcessingError(null)
      if (
        (review.status === 'ready' || review.status === 'approved' || review.status === 'rejected') &&
        review.extraction !== null
      ) {
        setView('review')
        void loadGlCatalog()
      } else {
        setProcessingRunning(false)
        setProcessingStage(0)
        setView('processing')
      }
    } catch (reason: unknown) {
      setHistoryError(errorMessage(reason))
    } finally {
      setOpeningHistoryId(null)
    }
  }

  async function deleteHistoryReview(reviewId: string) {
    await deleteReview(reviewId)
    setHistoryItems((items) => items.filter((item) => item.id !== reviewId))
  }

  const headerDisabled = requestBusy || openingHistoryId !== null || signOutBusy

  return (
    <div className="min-h-screen">
      <AppHeader
        currentView={view}
        disabled={headerDisabled}
        user={session.user}
        onNewReview={() => newReview()}
        onHistory={showHistory}
        onSignOut={onSignOut}
      />

      {signOutError !== null && (
        <p
          className="mx-auto mt-4 max-w-3xl rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          role="alert"
        >
          {signOutError}
        </p>
      )}

      {view === 'welcome' && (
        <WelcomeUploadScreen
          phase={welcomePhase}
          file={selectedFile}
          previewUrl={previewUrl}
          notice={notice}
          error={welcomeError}
          onFile={selectFile}
          onAnalyze={() => void uploadAndProcess()}
          onRetry={() => void uploadAndProcess()}
        />
      )}

      {view === 'processing' && currentReview !== null && (
        <ProcessingStatus
          review={currentReview}
          running={processingRunning}
          activeStage={processingStage}
          error={processingError}
          onProcess={() => void startExistingProcess()}
          onRefresh={() => void refreshCurrentReview()}
          onNewReview={() => newReview()}
        />
      )}

      {view === 'review' && currentReview !== null && currentReview.extraction !== null && (
        <ReviewScreen
          key={`${currentReview.id}-${currentReview.updatedAt}`}
          review={currentReview}
          glAccounts={glAccounts}
          glLoading={glLoading}
          glError={glError}
          busy={requestBusy}
          actionError={actionError}
          onAccept={(update) => void acceptCurrentReview(update)}
          onReject={(reason) => void rejectCurrentReview(reason)}
          onDraftEmail={draftCurrentCorrectionEmail}
          onReloadGl={() => void loadGlCatalog()}
          onNewReview={() => newReview()}
          onHistory={showHistory}
        />
      )}

      {view === 'history' && (
        <HistoryScreen
          items={historyItems}
          loading={historyLoading}
          error={historyError}
          openingId={openingHistoryId}
          onOpen={(reviewId) => void openHistoryReview(reviewId)}
          onDelete={deleteHistoryReview}
          onRefresh={() => void loadHistory()}
          onNewReview={() => newReview()}
        />
      )}
    </div>
  )
}

function beginEstimatedProgress(
  timersRef: React.MutableRefObject<number[]>,
  setStage: (stage: number) => void,
) {
  clearProcessingTimers(timersRef)
  setStage(0)
  timersRef.current = [
    window.setTimeout(() => setStage(1), 2500),
    window.setTimeout(() => setStage(2), 6000),
    window.setTimeout(() => setStage(3), 7500),
  ]
}

function clearProcessingTimers(timersRef: React.MutableRefObject<number[]>) {
  for (const timer of timersRef.current) window.clearTimeout(timer)
  timersRef.current = []
}

function releaseObjectUrl(urlRef: React.MutableRefObject<string | null>) {
  if (urlRef.current === null) return
  URL.revokeObjectURL(urlRef.current)
  urlRef.current = null
}

function workflowError(reason: unknown): WorkflowError {
  if (reason instanceof ApiError) return { message: reason.message, status: reason.status }
  if (reason instanceof Error) return { message: reason.message, status: null }
  return { message: 'An unexpected error interrupted the review.', status: null }
}

function errorMessage(reason: unknown): string {
  return workflowError(reason).message
}

function callbackMessage(): string | null {
  const outcome = new URLSearchParams(window.location.search).get('auth')
  if (outcome === 'denied') return 'This Microsoft account is not on the Invoice Review allowlist.'
  if (outcome === 'cancelled') return 'Microsoft sign-in was cancelled. You can try again.'
  if (outcome === 'failed') return 'Microsoft sign-in could not be completed. Start a new sign-in.'
  return null
}

export default App
