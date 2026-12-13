import Icon from './Icon';
import { useEffect, useState } from 'react';
import { getReviewRequests, type ReviewRequest } from './api';

export default function StaffReview() {
  const [attempt, setAttempt] = useState(0);
  const [items, setItems] = useState<ReviewRequest[] | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setItems(null);
    setError(false);
    getReviewRequests(controller.signal).then(
      (data) => { if (active) setItems(data); },
      () => { if (active) setError(true); },
    );
    return () => { active = false; controller.abort(); };
  }, [attempt]);

  return <section className="staff-review notice" aria-label="Guest requests for review">
    {error ? <div role="alert" className="review-error"><p>Could not load requests for review.</p>
      <button type="button" onClick={() => setAttempt((value) => value + 1)}>Retry review requests</button>
    </div> : items ? items.length === 0 ? <><p className="review-empty with-icon"><Icon name="check" />No guest requests for review.</p><p className="review-empty-mobile">Guest requests for review <span>0</span></p></> :
      <details>
        <summary><Icon name="message" />Guest requests for review ({items.length})<Icon name="chevron" /></summary>
        <div className="review-content">
        <p className="muted">Original messages awaiting staff review. These are separate from confirmed tasks and notes.</p>
        <ul className="task-list review-list">{items.map((item) => <li key={item.id}>
          <h3>Room {item.room_number}</h3>
          <p className="review-status">{item.status === 'processing' ? 'Processing not confirmed' : 'Needs review'}</p>
          <p className="task-description">{item.message}</p>
        </li>)}</ul>
        </div>
      </details> : <p className="loading-text">Loading requests for review…</p>}
  </section>;
}
