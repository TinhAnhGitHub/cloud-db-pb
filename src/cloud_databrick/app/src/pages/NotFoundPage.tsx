import { Link } from 'react-router-dom'

export function NotFoundPage() {
  return (
    <section className="page-card">
      <h2 className="page-title">Page Not Found</h2>
      <p className="page-description">
        The requested route does not exist. Return to the chat workspace.
      </p>
      <p>
        <Link className="inline-link" to="/chat">
          Go to Chat
        </Link>
      </p>
    </section>
  )
}
