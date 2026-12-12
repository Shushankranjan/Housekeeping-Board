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
    {error ? <div role="alert"><p>Could not load requests for review.</p>
      <button type="button" onClick={() => setAttempt((value) => value + 1)}>Retry review requests</button>
    </div> : items ? items.length === 0 ? <p>No guest requests for review.</p> :
      <details>
        <summary>Guest requests for review ({items.length})</summary>
        <p className="muted">Original messages awaiting staff review. These are separate from confirmed tasks and notes.</p>
        <ul className="task-list">{items.map((item) => <li key={item.id}>
          <h3>Room {item.room_number}</h3>
          <p className="muted">{item.status === 'processing' ? 'Processing not confirmed' : 'Needs review'}</p>
          <p className="task-description">{item.message}</p>
        </li>)}</ul>
      </details> : <p>Loading requests for review…</p>}
  </section>;
}
